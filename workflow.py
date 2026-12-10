"""Booking workflow, guards, kill switch and audit logging for HennaFlow.

Every state-changing action goes through this module. Guards are enforced here
(backend), so they hold even if the UI is bypassed.
"""

from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timedelta

import rules

# ---------------------------------------------------------------------------
# Statuses and allowed transitions
# ---------------------------------------------------------------------------

NEW = "NEW"
INCOMPLETE = "INCOMPLETE"
CONFLICT = "CONFLICT"
PENDING_ARTIST_REVIEW = "PENDING_ARTIST_REVIEW"
PENDING_CUSTOMER_ACCEPTANCE = "PENDING_CUSTOMER_ACCEPTANCE"
ACCEPTED = "ACCEPTED"
CONFIRMED = "CONFIRMED"
DECLINED = "DECLINED"

STATUS_LABELS = {
    NEW: "New — not yet processed",
    INCOMPLETE: "Pending customer info",
    CONFLICT: "Scheduling conflict",
    PENDING_ARTIST_REVIEW: "Pending artist review",
    PENDING_CUSTOMER_ACCEPTANCE: "Pending customer acceptance",
    ACCEPTED: "Accepted — ready to confirm",
    CONFIRMED: "Confirmed",
    DECLINED: "Declined",
}

_REPROCESS = {INCOMPLETE, CONFLICT, PENDING_ARTIST_REVIEW}
TRANSITIONS: dict[str, set[str]] = {
    NEW: _REPROCESS | {DECLINED},
    INCOMPLETE: _REPROCESS | {DECLINED, NEW},
    CONFLICT: _REPROCESS | {DECLINED, NEW},
    PENDING_ARTIST_REVIEW: _REPROCESS | {PENDING_CUSTOMER_ACCEPTANCE, DECLINED, NEW},
    PENDING_CUSTOMER_ACCEPTANCE: {ACCEPTED, DECLINED, PENDING_ARTIST_REVIEW, NEW},
    ACCEPTED: {CONFIRMED, CONFLICT, DECLINED, PENDING_ARTIST_REVIEW, NEW},
    CONFIRMED: set(),   # terminal (cancellation is out of MVP scope)
    DECLINED: set(),    # terminal
}
TERMINAL = {CONFIRMED, DECLINED}

# Fields a person (or validated AI output) may set on an inquiry.
EDITABLE_FIELDS = (
    "channel", "customer_name", "contact", "event_type", "event_date", "event_date_as_written",
    "event_month", "event_day",
    "start_time", "end_time", "duration_minutes", "location", "guests_or_designs",
    "preferred_complexity", "inspiration_text", "image", "image_type", "special_requests",
    "preferred_pricing_method", "customer_budget_cents", "notes", "travel_minutes",
)
MAX_RAW_MESSAGE = 5000
MAX_IMAGE_BYTES = 5 * 1024 * 1024


class GuardError(Exception):
    """An action was blocked by a guard. `code` is machine-readable; str() is for people."""

    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code
        self.message = message


# ---------------------------------------------------------------------------
# Audit log
# ---------------------------------------------------------------------------

def log(conn: sqlite3.Connection, event_type: str, outcome: str = "ok", inquiry_id=None,
        actor: str = "system", detail: dict | None = None) -> None:
    conn.execute(
        "INSERT INTO audit_log(inquiry_id, event_type, actor, outcome, detail) VALUES (?,?,?,?,?)",
        (inquiry_id, event_type, actor, outcome, json.dumps(detail or {}, default=str)),
    )


def _block(conn, code: str, message: str, inquiry_id=None, actor="system", detail=None):
    log(conn, f"BLOCKED_{code}", "blocked", inquiry_id, actor, {"reason": message, **(detail or {})})
    raise GuardError(code, message)


# ---------------------------------------------------------------------------
# Settings and the kill switch
# ---------------------------------------------------------------------------

def get_settings(conn) -> dict[str, str]:
    return {r["key"]: r["value"] for r in conn.execute("SELECT key, value FROM settings")}


def automation_enabled(conn) -> bool:
    row = conn.execute("SELECT value FROM settings WHERE key='automation_enabled'").fetchone()
    return bool(row) and row["value"] == "1"


def starting_prices(conn) -> dict[str, int]:
    s = get_settings(conn)
    return {size: int(s[f"price_{size}_cents"]) for size in rules.SIZES}


def require_automation(conn, action: str, inquiry_id=None, actor="system") -> None:
    if not automation_enabled(conn):
        _block(conn, "AUTOMATION_OFF",
               f"Automation is turned off, so '{action}' was blocked. Saved inquiries are kept and "
               f"can be processed once automation is turned back on.", inquiry_id, actor)


def _int_range(lo, hi):
    def check(v):
        try:
            n = int(v)
        except (TypeError, ValueError):
            return f"must be a whole number between {lo} and {hi}"
        return None if lo <= n <= hi else f"must be between {lo} and {hi}"
    return check


SETTING_VALIDATORS = {
    "automation_enabled": lambda v: None if str(v) in ("0", "1") else "must be 0 or 1",
    "price_mini_cents": _int_range(1, rules.MAX_UNIT_PRICE_CENTS),
    "price_small_cents": _int_range(1, rules.MAX_UNIT_PRICE_CENTS),
    "price_medium_cents": _int_range(1, rules.MAX_UNIT_PRICE_CENTS),
    "price_large_cents": _int_range(1, rules.MAX_UNIT_PRICE_CENTS),
    "prep_buffer_minutes": _int_range(0, 240),
    "daily_ai_limit": _int_range(0, 1000),
    "session_ai_limit": _int_range(0, 100),
    "business_name": lambda v: None if len(str(v)) <= 80 else "must be at most 80 characters",
}


def set_setting(conn, key: str, value, reason: str, actor: str = "artist") -> None:
    """Change a setting. Validated, requires a reason, logged old → new."""
    if key not in SETTING_VALIDATORS:
        _block(conn, "UNKNOWN_SETTING", f"'{key}' is not a configurable setting.", actor=actor)
    if not (reason or "").strip():
        _block(conn, "REASON_REQUIRED", f"A reason is required to change '{key}'.", actor=actor,
               detail={"key": key})
    problem = SETTING_VALIDATORS[key](value)
    if problem:
        _block(conn, "INVALID_SETTING", f"'{key}' {problem}.", actor=actor,
               detail={"key": key, "attempted": str(value)})
    value = str(int(value)) if key != "business_name" else str(value).strip()
    old = get_settings(conn).get(key)
    if old == value:
        return
    conn.execute("UPDATE settings SET value=? WHERE key=?", (value, key))
    event = "SETTING_CHANGED"
    if key == "automation_enabled":
        event = "AUTOMATION_ON" if value == "1" else "AUTOMATION_OFF"
    log(conn, event, "ok", actor=actor, detail={"key": key, "old": old, "new": value, "reason": reason.strip()})


def set_automation(conn, enabled: bool, reason: str, actor: str = "artist") -> None:
    set_setting(conn, "automation_enabled", "1" if enabled else "0", reason, actor)


# ---------------------------------------------------------------------------
# Inquiry records
# ---------------------------------------------------------------------------

def _clean(data: dict) -> dict:
    out = {}
    for k in EDITABLE_FIELDS:
        if k in data:
            v = data[k]
            if isinstance(v, str):
                v = v.strip() or None
            out[k] = v
    if out.get("preferred_pricing_method") is None and "preferred_pricing_method" in out:
        out["preferred_pricing_method"] = "per_design"
    if out.get("travel_minutes") is None and "travel_minutes" in out:
        out["travel_minutes"] = 0
    img = out.get("image")
    if img is not None and len(img) > MAX_IMAGE_BYTES:
        raise GuardError("IMAGE_TOO_LARGE", "Reference image must be 5 MB or smaller.")
    return out


def get_inquiry(conn, inquiry_id: int) -> dict:
    row = conn.execute("SELECT * FROM inquiries WHERE id=?", (inquiry_id,)).fetchone()
    if not row:
        raise GuardError("NOT_FOUND", f"Inquiry #{inquiry_id} does not exist.")
    return dict(row)


def create_inquiry(conn, data: dict, raw_message: str = "", source: str = "manual",
                   is_demo: bool = False, actor: str = "artist") -> int:
    """Save a new inquiry. Always allowed (even with automation off) so nothing is lost."""
    if raw_message and len(raw_message) > MAX_RAW_MESSAGE:
        raise GuardError("MESSAGE_TOO_LONG", f"Customer message must be at most {MAX_RAW_MESSAGE} characters.")
    if source not in ("ai", "manual"):
        raise GuardError("BAD_SOURCE", "Source must be 'ai' or 'manual'.")
    fields = _clean(data)
    fields.setdefault("preferred_pricing_method", "per_design")
    fields.setdefault("travel_minutes", 0)
    cols = ["status", "raw_message", "extraction_source", "is_demo", *fields.keys()]
    vals = [NEW, raw_message or None, source, int(is_demo), *fields.values()]
    cur = conn.execute(f"INSERT INTO inquiries({','.join(cols)}) VALUES ({','.join('?' * len(cols))})", vals)
    iid = cur.lastrowid
    log(conn, "INQUIRY_CREATED", "ok", iid, actor,
        {"source": source, "automation_enabled": automation_enabled(conn)})
    return iid


def update_inquiry(conn, inquiry_id: int, data: dict, actor: str = "artist") -> bool:
    """Edit details. Any real change sends the inquiry back to NEW, which invalidates
    earlier approvals (they are bound to a fingerprint of the old details)."""
    inq = get_inquiry(conn, inquiry_id)
    if inq["status"] in TERMINAL:
        _block(conn, "EDIT_LOCKED", f"Inquiry #{inquiry_id} is {inq['status']} and can no longer be edited.",
               inquiry_id, actor)
    fields = _clean(data)
    changed = {k: v for k, v in fields.items() if inq.get(k) != v}
    if not changed:
        return False
    sets = ", ".join(f"{k}=?" for k in changed)
    conn.execute(f"UPDATE inquiries SET {sets}, updated_at=datetime('now') WHERE id=?",
                 [*changed.values(), inquiry_id])
    log(conn, "INQUIRY_EDITED", "ok", inquiry_id, actor,
        {"fields": sorted(k for k in changed if k != "image")})
    if inq["status"] in (PENDING_CUSTOMER_ACCEPTANCE, ACCEPTED):
        log(conn, "APPROVALS_INVALIDATED", "ok", inquiry_id, "system",
            {"reason": "Event details changed after approval; new review and acceptance required."})
    if inq["status"] != NEW:
        _transition(conn, inquiry_id, NEW, actor="system", note="details edited; re-processing required")
    return True


def _transition(conn, inquiry_id: int, to: str, actor="system", note: str = "") -> None:
    cur_status = get_inquiry(conn, inquiry_id)["status"]
    if to not in TRANSITIONS[cur_status]:
        _block(conn, "INVALID_TRANSITION",
               f"Cannot move inquiry #{inquiry_id} from {STATUS_LABELS[cur_status]} to {STATUS_LABELS[to]}.",
               inquiry_id, actor, {"from": cur_status, "to": to})
    # Compare-and-set: only update if nobody changed the status in between.
    cur = conn.execute("UPDATE inquiries SET status=?, updated_at=datetime('now') WHERE id=? AND status=?",
                       (to, inquiry_id, cur_status))
    if cur.rowcount != 1:
        _block(conn, "CONCURRENT_CHANGE", "This inquiry was changed by another action. Please reload.",
               inquiry_id, actor)
    log(conn, "STATUS_CHANGED", "ok", inquiry_id, actor, {"from": cur_status, "to": to, "note": note})


# ---------------------------------------------------------------------------
# Availability
# ---------------------------------------------------------------------------

def _prep(conn) -> int:
    return int(get_settings(conn)["prep_buffer_minutes"])


def _inquiry_windows(conn, statuses, exclude_id=None, ref_type="booking") -> list[rules.Window]:
    prep = _prep(conn)
    q = f"SELECT * FROM inquiries WHERE status IN ({','.join('?' * len(statuses))})"
    out = []
    for r in conn.execute(q, list(statuses)):
        if r["id"] == exclude_id or not (r["event_date"] and r["start_time"]):
            continue
        end_label = rules.fmt_time12(r["end_time"]) if r["end_time"] else "length not specified"
        label = (f"#{r['id']} {r['customer_name'] or ''} {r['event_date']} "
                 f"{rules.fmt_time12(r['start_time'])}–{end_label}").strip()
        out.append(rules.event_window(r["event_date"], r["start_time"], r["end_time"],
                                      r["travel_minutes"], prep, ref_type, r["id"], label))
    return out


def _block_windows(conn) -> list[rules.Window]:
    return [rules.block_window(r["block_date"], r["start_time"], r["end_time"], r["id"],
                               f"{r['label']} {r['block_date']} {rules.fmt_time12(r['start_time'])}–"
                               f"{rules.fmt_time12(r['end_time'])}")
            for r in conn.execute("SELECT * FROM availability_blocks")]


def check_availability(conn, inq: dict) -> tuple[list[rules.Conflict], list[rules.Conflict]]:
    """Return (blocking conflicts, warnings). Blocking = confirmed bookings + manual blocks."""
    cand = rules.event_window(inq["event_date"], inq["start_time"], inq["end_time"],
                              inq.get("travel_minutes") or 0, _prep(conn))
    blocking = rules.find_conflicts(cand, _inquiry_windows(conn, [CONFIRMED], inq.get("id")) + _block_windows(conn))
    warnings = rules.find_conflicts(cand, _inquiry_windows(
        conn, [PENDING_CUSTOMER_ACCEPTANCE, ACCEPTED], inq.get("id"), ref_type="pending"))
    return blocking, warnings


def add_block(conn, block_date: str, start_time: str, end_time: str, label: str,
              is_demo: bool = False, actor: str = "artist", now: datetime | None = None) -> int:
    """Manually block time (class, work, personal). Allowed even with automation off."""
    label = (label or "").strip()
    try:
        d, s, e = rules.parse_date(block_date), rules.parse_time(start_time), rules.parse_time(end_time)
    except ValueError:
        raise GuardError("INVALID_BLOCK", "Use a valid date (YYYY-MM-DD) and times (HH:MM).")
    if not (d and s and e):
        raise GuardError("INVALID_BLOCK", "Date, start time and end time are required.")
    if e <= s:
        raise GuardError("INVALID_BLOCK", "End time must be after start time (same day).")
    if not label or len(label) > 60:
        raise GuardError("INVALID_BLOCK", "Give the block a short label (1–60 characters).")
    if datetime.combine(d, e, tzinfo=rules.TZ) < (now or rules.now_local()):
        raise GuardError("INVALID_BLOCK", "That time is already in the past.")
    cur = conn.execute("INSERT INTO availability_blocks(block_date,start_time,end_time,label,is_demo) "
                       "VALUES (?,?,?,?,?)", (d.isoformat(), s.strftime("%H:%M"), e.strftime("%H:%M"),
                                              label, int(is_demo)))
    log(conn, "BLOCK_ADDED", "ok", actor=actor, detail={"block_id": cur.lastrowid, "date": d.isoformat(),
                                                         "start": s.strftime("%H:%M"), "end": e.strftime("%H:%M"),
                                                         "label": label})
    return cur.lastrowid


def remove_block(conn, block_id: int, actor: str = "artist") -> None:
    row = conn.execute("SELECT * FROM availability_blocks WHERE id=?", (block_id,)).fetchone()
    if not row:
        raise GuardError("NOT_FOUND", f"Block #{block_id} does not exist.")
    conn.execute("DELETE FROM availability_blocks WHERE id=?", (block_id,))
    log(conn, "BLOCK_REMOVED", "ok", actor=actor, detail=dict(row))


# ---------------------------------------------------------------------------
# Processing: validate → availability → artist review
# ---------------------------------------------------------------------------

def process_inquiry(conn, inquiry_id: int, now: datetime | None = None, actor: str = "system") -> dict:
    """Validate and check availability. Never fills in missing information."""
    require_automation(conn, "process inquiry", inquiry_id, actor)
    inq = get_inquiry(conn, inquiry_id)
    if inq["status"] not in (NEW, INCOMPLETE, CONFLICT, PENDING_ARTIST_REVIEW):
        _block(conn, "INVALID_TRANSITION",
               f"Inquiry #{inquiry_id} is '{STATUS_LABELS[inq['status']]}'. Edit its details to re-process it.",
               inquiry_id, actor)

    v = rules.validate_inquiry(inq, now)
    result = {"validation": v, "conflicts": [], "warnings": [], "followup": None}
    if not v.ok:
        if v.missing:
            result["followup"] = rules.draft_followup(inq, v.missing, get_settings(conn)["business_name"])
        log(conn, "VALIDATION_FAILED", "ok", inquiry_id, actor,
            {"missing": v.missing, "to_confirm": v.to_confirm, "errors": [f"{f}: {m}" for f, m in v.errors]})
        if inq["status"] != INCOMPLETE:
            _transition(conn, inquiry_id, INCOMPLETE, actor, "missing or invalid information")
        result["status"] = INCOMPLETE
        return result

    # Store the effective end time if the customer gave a duration instead.
    if v.schedule_known:
        end_str = v.end_time.strftime("%H:%M")
        if inq["end_time"] != end_str or inq["duration_minutes"] != v.duration_minutes:
            conn.execute("UPDATE inquiries SET end_time=?, duration_minutes=? WHERE id=?",
                         (end_str, v.duration_minutes, inquiry_id))
            inq["end_time"], inq["duration_minutes"] = end_str, v.duration_minutes
    result["schedule_unverified"] = not v.schedule_known

    blocking, warnings = check_availability(conn, inq)
    result["warnings"] = warnings
    if blocking:
        result["conflicts"] = blocking
        log(conn, "CONFLICT_DETECTED", "blocked", inquiry_id, actor,
            {"conflicts": [c.describe() for c in blocking]})
        if inq["status"] != CONFLICT:
            _transition(conn, inquiry_id, CONFLICT, actor, "scheduling conflict")
        result["status"] = CONFLICT
        return result

    log(conn, "VALIDATION_PASSED", "ok", inquiry_id, actor,
        {"warnings": [w.describe() for w in warnings], "schedule_unverified": result["schedule_unverified"]})
    if inq["status"] != PENDING_ARTIST_REVIEW:
        _transition(conn, inquiry_id, PENDING_ARTIST_REVIEW, actor, "complete and available")
    result["status"] = PENDING_ARTIST_REVIEW
    return result


# ---------------------------------------------------------------------------
# Quotes
# ---------------------------------------------------------------------------

def latest_quote(conn, inquiry_id: int) -> dict | None:
    row = conn.execute("SELECT * FROM quotes WHERE inquiry_id=? ORDER BY version DESC LIMIT 1",
                       (inquiry_id,)).fetchone()
    if not row:
        return None
    q = dict(row)
    q["lines"] = json.loads(q["lines"])
    return q


def quote_history(conn, inquiry_id: int) -> list[dict]:
    rows = conn.execute("SELECT * FROM quotes WHERE inquiry_id=? ORDER BY version", (inquiry_id,)).fetchall()
    return [{**dict(r), "lines": json.loads(r["lines"])} for r in rows]


def save_quote(conn, inquiry_id: int, *, pricing_method: str, lines=None, hourly_rate_cents=None,
               travel_fee_cents=0, discount_cents=0, discount_reason: str = "",
               change_reason: str = "", actor: str = "artist") -> dict:
    """Calculate and store a new quote version from artist-chosen inputs."""
    require_automation(conn, "calculate quotation", inquiry_id, actor)
    inq = get_inquiry(conn, inquiry_id)
    if inq["status"] not in (PENDING_ARTIST_REVIEW, PENDING_CUSTOMER_ACCEPTANCE, ACCEPTED):
        _block(conn, "QUOTE_NOT_ALLOWED",
               f"A quote can only be prepared after the inquiry is complete and available "
               f"(current status: {STATUS_LABELS[inq['status']]}).", inquiry_id, actor)
    prev = latest_quote(conn, inquiry_id)
    if prev and not (change_reason or "").strip():
        _block(conn, "REASON_REQUIRED", "A reason is required when modifying an existing quotation.",
               inquiry_id, actor)

    duration = rules.validate_inquiry(inq).duration_minutes or inq["duration_minutes"]
    try:
        quote = rules.calculate_quote(pricing_method, starting_prices(conn), lines=lines,
                                      hourly_rate_cents=hourly_rate_cents, duration_minutes=duration,
                                      travel_fee_cents=travel_fee_cents, discount_cents=discount_cents,
                                      discount_reason=discount_reason)
    except rules.QuoteError as e:
        log(conn, "BLOCKED_QUOTE_RULES", "blocked", inquiry_id, actor, {"problems": e.problems})
        raise GuardError("QUOTE_RULES", " ".join(e.problems)) from e

    qd = quote.as_dict()
    fp = rules.fingerprint(inq, qd)
    version = (prev["version"] + 1) if prev else 1
    conn.execute(
        "INSERT INTO quotes(inquiry_id, version, pricing_method, lines, hourly_rate_cents, duration_minutes,"
        " subtotal_cents, travel_fee_cents, discount_cents, discount_reason, total_cents, fingerprint,"
        " change_reason) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
        (inquiry_id, version, qd["pricing_method"], json.dumps(qd["lines"]), qd["hourly_rate_cents"],
         qd["duration_minutes"], qd["subtotal_cents"], qd["travel_fee_cents"], qd["discount_cents"],
         qd["discount_reason"], qd["total_cents"], fp, (change_reason or "").strip() or None))
    detail = {"version": version, "total_cents": qd["total_cents"], "method": pricing_method,
              "travel_fee_cents": qd["travel_fee_cents"], "discount_cents": qd["discount_cents"],
              "discount_reason": qd["discount_reason"], "change_reason": (change_reason or "").strip()}
    if prev:
        detail["previous_total_cents"] = prev["total_cents"]
        detail["previous_travel_fee_cents"] = prev["travel_fee_cents"]
    log(conn, "QUOTE_SAVED" if not prev else "QUOTE_MODIFIED", "ok", inquiry_id, actor, detail)
    if inq["status"] in (PENDING_CUSTOMER_ACCEPTANCE, ACCEPTED):
        log(conn, "APPROVALS_INVALIDATED", "ok", inquiry_id, "system",
            {"reason": "Quotation changed after approval; new review and acceptance required."})
        _transition(conn, inquiry_id, PENDING_ARTIST_REVIEW, "system", "quotation modified")
    return {**qd, "version": version, "fingerprint": fp}


def _current_fp(inq: dict, quote: dict) -> str:
    return rules.fingerprint(inq, quote)


def _has_record(conn, inquiry_id, kind, version, fp) -> bool:
    return conn.execute("SELECT 1 FROM approvals WHERE inquiry_id=? AND type=? AND quote_version=? "
                        "AND fingerprint=?", (inquiry_id, kind, version, fp)).fetchone() is not None


# ---------------------------------------------------------------------------
# Human decisions: approve / decline / record acceptance / confirm
# ---------------------------------------------------------------------------

def approve_quote(conn, inquiry_id: int, now: datetime | None = None, actor: str = "artist") -> dict:
    """Artist approves the latest quote version (simulated role; no real authentication)."""
    require_automation(conn, "approve quotation", inquiry_id, actor)
    inq = get_inquiry(conn, inquiry_id)
    if inq["status"] != PENDING_ARTIST_REVIEW:
        _block(conn, "INVALID_TRANSITION",
               f"Only inquiries pending artist review can be approved (current: {STATUS_LABELS[inq['status']]}).",
               inquiry_id, actor)
    quote = latest_quote(conn, inquiry_id)
    if not quote:
        _block(conn, "NO_QUOTE", "Prepare a quotation before approving.", inquiry_id, actor)
    fp = _current_fp(inq, quote)
    if fp != quote["fingerprint"]:
        _block(conn, "STALE_QUOTE", "Event details changed since this quotation was prepared. "
               "Save a new quotation version before approving.", inquiry_id, actor)
    v = rules.validate_inquiry(inq, now)
    if not v.ok:
        _block(conn, "INCOMPLETE_INFO", "Required information is missing or invalid.", inquiry_id, actor,
               {"missing": v.missing})
    blocking, warnings = check_availability(conn, inq)
    if blocking:
        _transition(conn, inquiry_id, CONFLICT, "system", "conflict found at approval")
        _block(conn, "CONFLICT", " ".join(c.describe() for c in blocking), inquiry_id, actor)
    conn.execute("INSERT INTO approvals(inquiry_id, quote_version, fingerprint, type) VALUES (?,?,?,?)",
                 (inquiry_id, quote["version"], fp, "artist_approval"))
    log(conn, "ARTIST_APPROVED", "ok", inquiry_id, actor,
        {"version": quote["version"], "total_cents": quote["total_cents"], "simulated_role": True})
    _transition(conn, inquiry_id, PENDING_CUSTOMER_ACCEPTANCE, actor, "artist approved quotation")
    return {"draft_message": rules.draft_quote_message(inq, quote, get_settings(conn)["business_name"]),
            "warnings": warnings}


def record_customer_acceptance(conn, inquiry_id: int, actor: str = "artist") -> None:
    """Artist records that the customer accepted (simulated; no messaging integration)."""
    require_automation(conn, "record customer acceptance", inquiry_id, actor)
    inq = get_inquiry(conn, inquiry_id)
    if inq["status"] != PENDING_CUSTOMER_ACCEPTANCE:
        _block(conn, "INVALID_TRANSITION",
               f"Acceptance can only be recorded after artist approval (current: {STATUS_LABELS[inq['status']]}).",
               inquiry_id, actor)
    quote = latest_quote(conn, inquiry_id)
    fp = _current_fp(inq, quote)
    if fp != quote["fingerprint"] or not _has_record(conn, inquiry_id, "artist_approval", quote["version"], fp):
        _block(conn, "APPROVAL_MISSING", "The current quotation has no valid artist approval.", inquiry_id, actor)
    conn.execute("INSERT INTO approvals(inquiry_id, quote_version, fingerprint, type) VALUES (?,?,?,?)",
                 (inquiry_id, quote["version"], fp, "customer_acceptance"))
    log(conn, "CUSTOMER_ACCEPTED", "ok", inquiry_id, actor, {"version": quote["version"], "simulated": True})
    _transition(conn, inquiry_id, ACCEPTED, actor, "customer acceptance recorded")


def decline(conn, inquiry_id: int, reason: str, by: str = "artist") -> None:
    """Decline (by artist or customer). Allowed with automation off: it creates no booking."""
    if not (reason or "").strip():
        _block(conn, "REASON_REQUIRED", "A reason is required to decline.", inquiry_id, "artist")
    if by not in ("artist", "customer"):
        raise GuardError("BAD_ACTOR", "Declined by must be 'artist' or 'customer'.")
    _transition(conn, inquiry_id, DECLINED, "artist", f"declined by {by}")
    log(conn, "DECLINED", "ok", inquiry_id, "artist", {"by": by, "reason": reason.strip()})


def confirm_booking(conn, inquiry_id: int, now: datetime | None = None, actor: str = "artist") -> None:
    """Final confirmation. All re-checks and the status change happen in ONE
    exclusive transaction, so two confirmations cannot interleave."""
    blocked: tuple[str, str] | None = None
    conn.execute("BEGIN IMMEDIATE")
    try:
        if not automation_enabled(conn):
            blocked = ("AUTOMATION_OFF", "Automation is turned off, so booking confirmation was blocked. "
                                         "The inquiry and its approvals are kept.")
        else:
            inq = get_inquiry(conn, inquiry_id)
            quote = latest_quote(conn, inquiry_id)
            if inq["status"] == CONFIRMED:
                blocked = ("ALREADY_CONFIRMED", f"Inquiry #{inquiry_id} is already confirmed.")
            elif inq["status"] != ACCEPTED:
                blocked = ("NOT_ACCEPTED", "A booking can only be confirmed after artist approval and customer "
                           f"acceptance (current: {STATUS_LABELS[inq['status']]}).")
            elif not quote:
                blocked = ("NO_QUOTE", "There is no quotation for this inquiry.")
            else:
                fp = _current_fp(inq, quote)
                if not (fp == quote["fingerprint"]
                        and _has_record(conn, inquiry_id, "artist_approval", quote["version"], fp)
                        and _has_record(conn, inquiry_id, "customer_acceptance", quote["version"], fp)):
                    blocked = ("APPROVAL_MISSING", "The current details and quotation do not have both a "
                               "valid artist approval and customer acceptance.")
                elif not (v := rules.validate_inquiry(inq, now)).ok:
                    blocked = ("INCOMPLETE_INFO", "Required information is missing or invalid "
                               "(or the event is now in the past).")
                elif not v.schedule_known:
                    blocked = ("SCHEDULE_UNKNOWN", "Add an estimated end time or duration before confirming, so "
                               "HennaFlow can make sure this booking does not overlap another one.")
                else:
                    conflicts, _ = check_availability(conn, inq)
                    if conflicts:
                        blocked = ("CONFLICT", "Availability re-check failed: "
                                   + " ".join(c.describe() for c in conflicts))
        if blocked:
            conn.execute("ROLLBACK")
        else:
            conn.execute("UPDATE inquiries SET status=?, updated_at=datetime('now') WHERE id=? AND status=?",
                         (CONFIRMED, inquiry_id, ACCEPTED))
            log(conn, "STATUS_CHANGED", "ok", inquiry_id, actor, {"from": ACCEPTED, "to": CONFIRMED,
                                                                   "note": "all final checks passed"})
            log(conn, "BOOKING_CONFIRMED", "ok", inquiry_id, actor,
                {"version": quote["version"], "total_cents": quote["total_cents"]})
            conn.execute("COMMIT")
            return
    except Exception:
        if conn.in_transaction:
            conn.execute("ROLLBACK")
        raise

    code, message = blocked
    if code == "CONFLICT":
        _transition(conn, inquiry_id, CONFLICT, "system", "conflict found at final re-check")
    _block(conn, code, message, inquiry_id, actor)


# ---------------------------------------------------------------------------
# Free-API quota protection
# ---------------------------------------------------------------------------

def reserve_ai_call(conn, session_calls: int, now: datetime | None = None) -> None:
    """Check the kill switch and both quotas, then count one extraction call."""
    require_automation(conn, "AI extraction", actor="ai")
    s = get_settings(conn)
    if session_calls >= int(s["session_ai_limit"]):
        _block(conn, "QUOTA_SESSION", "This session has used its AI extraction limit. Please use manual entry.",
               actor="ai")
    day = (now or rules.now_local()).date().isoformat()
    conn.execute("BEGIN IMMEDIATE")
    try:
        row = conn.execute("SELECT calls FROM api_usage WHERE day=?", (day,)).fetchone()
        used = row["calls"] if row else 0
        if used >= int(s["daily_ai_limit"]):
            conn.execute("ROLLBACK")
            _block(conn, "QUOTA_DAILY", "The app-wide daily AI extraction limit has been reached. "
                   "Please use manual entry.", actor="ai", detail={"used": used})
        conn.execute("INSERT INTO api_usage(day, calls) VALUES (?, 1) "
                     "ON CONFLICT(day) DO UPDATE SET calls = calls + 1", (day,))
        conn.execute("COMMIT")
    except GuardError:
        raise
    except Exception:
        if conn.in_transaction:
            conn.execute("ROLLBACK")
        raise


# ---------------------------------------------------------------------------
# Read models for the UI
# ---------------------------------------------------------------------------

def list_inquiries(conn, status: str | None = None, search: str = "") -> list[dict]:
    q = "SELECT id, status, customer_name, event_type, event_date, start_time, end_time, location, " \
        "extraction_source, is_demo, updated_at FROM inquiries WHERE 1=1"
    args: list = []
    if status:
        q += " AND status=?"
        args.append(status)
    if search:
        q += " AND (customer_name LIKE ? OR location LIKE ? OR event_type LIKE ? OR contact LIKE ?)"
        args += [f"%{search}%"] * 4
    return [dict(r) for r in conn.execute(q + " ORDER BY id DESC", args)]


def history(conn, inquiry_id: int) -> list[dict]:
    return [dict(r) for r in conn.execute("SELECT * FROM audit_log WHERE inquiry_id=? ORDER BY id",
                                          (inquiry_id,))]


def audit_entries(conn, outcome: str | None = None, event_prefix: str | None = None, limit: int = 500):
    q, args = "SELECT * FROM audit_log WHERE 1=1", []
    if outcome:
        q += " AND outcome=?"
        args.append(outcome)
    if event_prefix:
        q += " AND event_type LIKE ?"
        args.append(f"{event_prefix}%")
    return [dict(r) for r in conn.execute(q + " ORDER BY id DESC LIMIT ?", [*args, limit])]


def ai_usage_today(conn, now: datetime | None = None) -> int:
    day = (now or rules.now_local()).date().isoformat()
    row = conn.execute("SELECT calls FROM api_usage WHERE day=?", (day,)).fetchone()
    return row["calls"] if row else 0


def upcoming_bookings(conn, from_date: str, limit: int = 8) -> list[dict]:
    rows = conn.execute(
        "SELECT i.*, (SELECT total_cents FROM quotes q WHERE q.inquiry_id=i.id ORDER BY version DESC LIMIT 1)"
        " AS total_cents FROM inquiries i WHERE status=? AND event_date >= ? "
        "ORDER BY event_date, start_time LIMIT ?", (CONFIRMED, from_date, limit))
    return [dict(r) for r in rows]


def calendar_items(conn, start_date: str, end_date: str) -> list[dict]:
    """Confirmed bookings, pending (approved/accepted) quotes and manual blocks in a
    date range, with their busy windows (event ± travel ± prep) for display."""
    prep = _prep(conn)
    items = []
    rows = conn.execute(
        "SELECT * FROM inquiries WHERE status IN (?,?,?) AND event_date BETWEEN ? AND ? "
        "AND start_time IS NOT NULL AND end_time IS NOT NULL",
        (CONFIRMED, PENDING_CUSTOMER_ACCEPTANCE, ACCEPTED, start_date, end_date))
    for r in rows:
        d = rules.parse_date(r["event_date"])
        s = datetime.combine(d, rules.parse_time(r["start_time"]))
        e = datetime.combine(d, rules.parse_time(r["end_time"]))
        pad = int(r["travel_minutes"] or 0) + prep
        items.append({
            "kind": "booking" if r["status"] == CONFIRMED else "pending",
            "id": r["id"], "date": r["event_date"], "start": r["start_time"], "end": r["end_time"],
            "busy_start": (s - timedelta(minutes=pad)).strftime("%H:%M"),
            "busy_end": (e + timedelta(minutes=pad)).strftime("%H:%M"),
            "travel": int(r["travel_minutes"] or 0), "prep": prep,
            "title": f"{r['customer_name'] or 'Unnamed'} · {r['event_type'] or 'Event'}",
            "location": r["location"], "status": r["status"], "is_demo": bool(r["is_demo"]),
        })
    for b in conn.execute("SELECT * FROM availability_blocks WHERE block_date BETWEEN ? AND ?",
                          (start_date, end_date)):
        items.append({"kind": "block", "id": b["id"], "date": b["block_date"], "start": b["start_time"],
                      "end": b["end_time"], "busy_start": b["start_time"], "busy_end": b["end_time"],
                      "travel": 0, "prep": 0, "title": b["label"], "location": None, "status": None,
                      "is_demo": bool(b["is_demo"])})
    return sorted(items, key=lambda i: (i["date"], i["busy_start"]))


def list_blocks(conn, from_date: str) -> list[dict]:
    return [dict(r) for r in conn.execute(
        "SELECT * FROM availability_blocks WHERE block_date >= ? ORDER BY block_date, start_time", (from_date,))]


def metrics(conn) -> dict:
    counts = {s: 0 for s in STATUS_LABELS}
    for r in conn.execute("SELECT status, COUNT(*) n FROM inquiries GROUP BY status"):
        counts[r["status"]] = r["n"]
    one = lambda sql: conn.execute(sql).fetchone()[0]
    return {
        "total": sum(counts.values()),
        "by_status": counts,
        "blocked_actions": one("SELECT COUNT(*) FROM audit_log WHERE outcome='blocked'"),
        "conflicts_detected": one("SELECT COUNT(*) FROM audit_log WHERE event_type IN "
                                  "('CONFLICT_DETECTED','BLOCKED_CONFLICT')"),
        "validation_failures": one("SELECT COUNT(*) FROM audit_log WHERE event_type='VALIDATION_FAILED'"),
        "model_failures": one("SELECT COUNT(*) FROM audit_log WHERE event_type='MODEL_FAILURE'"),
        "ai_extractions": one("SELECT COUNT(*) FROM audit_log WHERE event_type='AI_EXTRACTION_OK'"),
        "demo_rows": one("SELECT COUNT(*) FROM inquiries WHERE is_demo=1"),
        "automation_enabled": automation_enabled(conn),
    }
