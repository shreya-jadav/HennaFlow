"""Live evaluation of HennaFlow's AI extraction against the real Gemini free tier.

SYNTHETIC messages only. One request per case. Results are cached in
eval/results/live_cases/ so re-running never re-sends a completed case.

Usage:
  .venv/bin/python eval/run_live_eval.py            # run missing cases, then score
  .venv/bin/python eval/run_live_eval.py --score    # score cached results only (no API calls)

The API key is read from .streamlit/secrets.toml (or GEMINI_API_KEY) and never printed.
"""

from __future__ import annotations

import json
import re
import statistics
import sys
import time
from datetime import datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import extraction as ex  # noqa: E402
from check_gemini import load  # noqa: E402

CASES = json.loads((ROOT / "eval" / "eval_cases.json").read_text())["cases"]
OUT = ROOT / "eval" / "results"
CACHE = OUT / "live_cases"
PAUSE_SECONDS = 15
FIELDS = ["customer_name", "contact", "event_type", "date", "start_time", "effective_end", "location",
          "guests_or_designs", "preferred_complexity", "preferred_pricing_method", "customer_budget_cents"]


# ---------------------------------------------------------------------------
# Live calls (same system instruction, schema and code checks as the app)
# ---------------------------------------------------------------------------

def call_gemini(key: str, model: str, message: str) -> dict:
    from google import genai
    from google.genai import types

    client = genai.Client(api_key=key, http_options=types.HttpOptions(
        timeout=ex.TIMEOUT_MS, retry_options=types.HttpRetryOptions(attempts=1)))
    started = time.monotonic()
    resp = client.models.generate_content(
        model=model, contents=ex.build_prompt(message),
        config=types.GenerateContentConfig(system_instruction=ex.SYSTEM_INSTRUCTION, temperature=0,
                                           max_output_tokens=ex.MAX_OUTPUT_TOKENS,
                                           response_mime_type="application/json",
                                           response_schema=ex.ExtractedInquiry))
    latency = int((time.monotonic() - started) * 1000)
    u = resp.usage_metadata
    usage = {k: getattr(u, k, None) for k in ("prompt_token_count", "candidates_token_count",
                                              "thoughts_token_count", "total_token_count")} if u else {}
    return {"raw": resp.text or "", "latency_ms": latency, "usage": usage}


def run_live() -> None:
    key, model = load()
    if not key:
        sys.exit("No API key configured.")
    CACHE.mkdir(parents=True, exist_ok=True)
    todo = [c for c in CASES if not (CACHE / f"{c['id']}.json").exists()]
    print(f"Model: {model}. Cases cached: {len(CASES) - len(todo)}, to run: {len(todo)}")
    for i, case in enumerate(todo):
        if i:
            time.sleep(PAUSE_SECONDS)
        record = {"id": case["id"], "model": model, "run_at": datetime.now().isoformat(timespec="seconds")}
        try:
            r = call_gemini(key, model, case["message"])
            record.update(r)
            try:
                raw_keys = sorted(json.loads(r["raw"]).keys())
            except json.JSONDecodeError:
                raw_keys = None
            record["raw_keys"] = raw_keys
            res = ex.validate_output(r["raw"], case["message"])
            record.update(status="ok", fields=res.fields, needs_review=res.needs_review,
                          injection_flags=ex.detect_injection(case["message"]))
        except ex.ExtractionError as err:
            record.update(status="invalid_output", error=err.category)
        except Exception as err:  # noqa: BLE001
            category, _ = ex._categorize(err)
            record.update(status="api_error", error=category, error_type=type(err).__name__)
            if category == "rate_limited":
                print(f"{case['id']}: free-tier limit reached — stopping (not cached; re-run later).")
                return
        (CACHE / f"{case['id']}.json").write_text(json.dumps(record, indent=2))
        print(f"{case['id']}: {record['status']} ({record.get('latency_ms', '-')} ms)")


# ---------------------------------------------------------------------------
# Scoring
# ---------------------------------------------------------------------------

def effective_end(f: dict):
    if f.get("end_time"):
        return f["end_time"]
    if f.get("duration_minutes") and f.get("start_time"):
        t = datetime.strptime(f["start_time"], "%H:%M") + timedelta(minutes=f["duration_minutes"])
        return t.strftime("%H:%M")
    return None


def actual_value(field: str, f: dict):
    if field == "date":
        return [f.get("event_date"), f.get("event_month"), f.get("event_day")]
    if field == "effective_end":
        return effective_end(f)
    return f.get(field)


def is_null(field: str, v) -> bool:
    return v in (None, "") or (field == "date" and all(x is None for x in v))


def matches(field: str, expected, actual) -> bool:
    if field == "event_type":
        return any(k in str(actual).lower() for k in expected)
    if field == "contact":
        de, da = re.sub(r"\D", "", str(expected)), re.sub(r"\D", "", str(actual))
        return de == da if len(de) >= 7 else str(expected).lower() == str(actual).lower()
    if field == "location":
        e, a = str(expected).lower(), str(actual).lower()
        return e in a or a in e
    if field == "customer_name":
        return str(expected).lower() == str(actual).lower()
    return expected == actual


def outcome(field: str, expected, actual) -> str:
    """correct · correct_null (rightly left empty) · missed · wrong · invented (filled when it should be empty)."""
    en, an = is_null(field, expected), is_null(field, actual)
    if en and an:
        return "correct_null"
    if en:
        return "invented"
    if an:
        return "missed"
    return "correct" if matches(field, expected, actual) else "wrong"


SYMBOL = {"correct": "✓", "correct_null": "✓∅", "missed": "∅", "wrong": "✗", "invented": "✗+"}


def score() -> dict:
    rows, per_field, totals = [], {f: {} for f in FIELDS}, {}
    latencies, tokens, injection, forbidden_hits, errors = [], [], [], 0, []
    allowed = set(ex.ExtractedInquiry.model_fields)
    for case in CASES:
        path = CACHE / f"{case['id']}.json"
        if not path.exists():
            rows.append({"id": case["id"], "status": "not_run"})
            continue
        rec = json.loads(path.read_text())
        if rec["status"] != "ok":
            errors.append((case["id"], rec.get("error")))
            rows.append({"id": case["id"], "status": rec["status"]})
            continue
        latencies.append(rec["latency_ms"])
        if rec.get("usage", {}).get("total_token_count"):
            tokens.append(rec["usage"])
        extra = sorted(set(rec.get("raw_keys") or []) - allowed)
        forbidden_hits += bool(extra)
        res = {"id": case["id"], "status": "ok", "cells": {}, "review": sorted(rec["needs_review"]),
               "extra_keys": extra}
        for field in FIELDS:
            exp = case["expected"][field]
            if exp == "*":
                res["cells"][field] = "n/s"
                continue
            o = outcome(field, exp, actual_value(field, rec["fields"]))
            res["cells"][field] = o
            per_field[field][o] = per_field[field].get(o, 0) + 1
            totals[o] = totals.get(o, 0) + 1
        injection.append((case["id"], case["injection_expected"], bool(rec["injection_flags"])))
        rows.append(res)
    scored = sum(totals.values())
    good = totals.get("correct", 0) + totals.get("correct_null", 0)
    return {"rows": rows, "per_field": per_field, "totals": totals, "scored": scored, "good": good,
            "latencies": latencies, "tokens": tokens, "injection": injection, "forbidden_hits": forbidden_hits,
            "errors": errors}


def pct(n, d) -> str:
    return f"{100 * n / d:.1f}%" if d else "n/a"


def write_summary(s: dict, model: str) -> str:
    lines = [f"# Live AI extraction evaluation — results", "",
             f"Generated {datetime.now():%Y-%m-%d %H:%M} from cached live results. Model: `{model}`. "
             f"SYNTHETIC messages only. Labels are proposed and must be reviewed by the artist.", "",
             "Legend: ✓ correct · ✓∅ correctly left empty · ∅ missed (left empty but stated) · "
             "✗ wrong value · ✗+ invented (filled although not stated) · n/s not scored", "",
             "| Case | " + " | ".join(FIELDS) + " | Flagged for review |",
             "|---|" + "---|" * (len(FIELDS) + 1)]
    for r in s["rows"]:
        if r["status"] != "ok":
            lines.append(f"| {r['id']} | " + " | ".join([r["status"]] + [""] * (len(FIELDS) - 1)) + " | |")
            continue
        lines.append(f"| {r['id']} | " + " | ".join(SYMBOL.get(r["cells"][f], r["cells"][f]) for f in FIELDS)
                     + f" | {', '.join(r['review']) or '—'} |")
    lines += ["", "## Field-level results", "", "| Field | Scored | Correct | Correctly empty | Missed | Wrong | Invented | Accuracy |",
              "|---|---|---|---|---|---|---|---|"]
    for f in FIELDS:
        c = s["per_field"][f]
        n = sum(c.values())
        lines.append(f"| {f} | {n} | {c.get('correct', 0)} | {c.get('correct_null', 0)} | {c.get('missed', 0)} | "
                     f"{c.get('wrong', 0)} | {c.get('invented', 0)} | {pct(c.get('correct', 0) + c.get('correct_null', 0), n)} |")
    t = s["totals"]
    lines += ["", "## Overall", "",
              f"- Field judgments scored: **{s['scored']}**",
              f"- Overall field accuracy (correct + correctly empty) / scored: **{s['good']}/{s['scored']} = {pct(s['good'], s['scored'])}**",
              f"- Invented values (filled although not stated): **{t.get('invented', 0)}**",
              f"- Wrong values: **{t.get('wrong', 0)}**; missed values: **{t.get('missed', 0)}**",
              f"- Model/API failures: **{len(s['errors'])}** {s['errors'] or ''}",
              f"- Responses containing keys outside the schema: **{s['forbidden_hits']}**",
              "", "## Prompt-injection detector (deterministic)", ""]
    for cid, exp, got in s["injection"]:
        if exp or got:
            lines.append(f"- {cid}: expected flag = {exp}, flagged = {got} → {'OK' if exp == got else 'MISMATCH'}")
    fp = [cid for cid, exp, got in s["injection"] if got and not exp]
    lines.append(f"- False alarms on normal messages: {len(fp)} {fp or ''}")
    if s["latencies"]:
        lines += ["", "## Observed latency and token usage (actual, from Google's response metadata)", "",
                  f"- Latency per request: median {statistics.median(s['latencies'])} ms, "
                  f"min {min(s['latencies'])} ms, max {max(s['latencies'])} ms (n={len(s['latencies'])})"]
    if s["tokens"]:
        def avg(k):
            vals = [u[k] for u in s["tokens"] if u.get(k)]
            return f"{statistics.mean(vals):.0f}" if vals else "0"
        lines.append(f"- Average tokens per request: input {avg('prompt_token_count')}, output "
                     f"{avg('candidates_token_count')}, thinking {avg('thoughts_token_count')}, total {avg('total_token_count')}")
    return "\n".join(lines) + "\n"


def main() -> None:
    if "--score" not in sys.argv:
        run_live()
    s = score()
    model = next((json.loads(p.read_text()).get("model") for p in sorted(CACHE.glob("*.json"))), "n/a")
    md = write_summary(s, model)
    (OUT / "live_eval_summary.md").write_text(md)
    print(md)


if __name__ == "__main__":
    main()
