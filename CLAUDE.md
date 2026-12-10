# CLAUDE.md — HennaFlow

Graduate RPA final project (UT Dallas, "The Teardown"), due **Sun 2026-12-13 11:59 PM**.
HennaFlow = human-in-the-loop inquiry-to-booking automation for an independent henna artist.
Source of truth: professor's assignment screenshots > `DESIGN.md` (approved design) > `PROJECT_REQUIREMENTS.md`.

## Hard constraints
- **$0 budget.** Gemini API free tier only. Never enable billing, buy credits or add paid services.
- **Synthetic data only** in demos, tests and the deployed app. Never put real customer data in seed data.
- **Never fabricate** business facts, rates, metrics, test results or costs. Unknown = "I do not know".
- **Part 3 (Rule/Model/Human): do not write it.** Coach and question only; the student writes classifications and defenses.
- Ask before: installing new dependencies, deleting files, git push, deploying, touching files outside this folder.
- Explain commands in beginner-friendly language before running them. The user is new to Claude Code.

## Architecture (keep it this small)
- `app.py` — Streamlit UI only. No business logic.
- `rules.py` — pure functions: validation, pricing, conflict detection. No DB, no AI.
- `workflow.py` — status transitions, guards, kill switch, audit logging. **All guards live here**, not in the UI.
- `db.py` — SQLite schema, connections, transactions, seed/reset.
- `extraction.py` — one Gemini call per inquiry, JSON schema + pydantic validation, manual fallback.
- `seed_data.py` — synthetic demo data, flagged `is_demo`.
- `tests/` — pytest; AI is always mocked in tests.

## Business rules (confirmed by the artist)
- Per-side pricing (side = palm OR back of one hand; hands only): Mini/strip $12+, Small $15+, Medium $20+, Large $30+. These are starting prices, stored as editable settings. The unit price may not go below the starting price; any lower price goes through the discount field with a required reason.
- Hourly pricing: no default rate. The artist enters the rate per quote.
- Travel fee and discount: artist-entered, case by case, ≥ 0. Discount needs a reason. The customer budget is display-only.
- No deposits, no cancellation policy, no minimum charge.
- Conflict window = event ± artist-entered travel time ± prep buffer setting (default 0). Only CONFIRMED bookings and manual blocks block; pending quotes warn.
- Times: America/Chicago. Same-day events only, ≤ 12 h. Service length is optional, but confirmation requires an end time or duration (`SCHEDULE_UNKNOWN` guard); hourly quotes require a duration.
- Statuses: NEW, INCOMPLETE, CONFLICT, PENDING_ARTIST_REVIEW, PENDING_CUSTOMER_ACCEPTANCE, ACCEPTED, CONFIRMED, DECLINED (transition table in `workflow.py`).
- Approval/acceptance are bound to a quote fingerprint. Any change invalidates them.
- Final confirmation re-checks everything inside one `BEGIN IMMEDIATE` transaction.

## Safety rules for code
- The AI output schema has **no price, rate, fee, discount or status fields**. AI output only pre-fills a form.
- The kill switch (`settings.automation_enabled`) is checked inside workflow functions, not just in the UI.
- Every blocked action, model failure and settings change goes to `audit_log`.
- Secrets live only in `.streamlit/secrets.toml` (gitignored) or Streamlit Cloud secrets. Never log or print keys.
- Money is in integer cents.

## Commands
- Activate the environment: `source .venv/bin/activate`
- Tests: `.venv/bin/python -m pytest -q`
- Run the app: `.venv/bin/streamlit run app.py`
- Check the Gemini key (1 list + 1 synthetic extraction; never prints the key): `.venv/bin/python check_gemini.py`

## Working style
Build incrementally, run tests after every change, and never mark a test as passed unless it was actually run. At the end of each phase, summarize: done, files, tests, problems, assumptions, limitations, next steps.
