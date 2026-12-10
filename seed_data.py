"""SYNTHETIC demonstration data. Not real customers, bookings or business history.

Records are created through the real workflow functions, so they obey every rule.
Dates are relative to today so the demo never goes stale.
"""

from __future__ import annotations

from datetime import datetime, timedelta

import db
import rules
import workflow as wf


def _d(now: datetime, days: int) -> str:
    return (now.date() + timedelta(days=days)).isoformat()


def seed(conn, now: datetime | None = None) -> None:
    now = now or rules.now_local()
    starting = wf.starting_prices(conn)

    # 1. Confirmed booking (per-design pricing)
    a = wf.create_inquiry(conn, {
        "customer_name": "Maya Demo", "contact": "(469) 555-0100 (synthetic)", "event_type": "Birthday party",
        "event_date": _d(now, 14), "start_time": "14:00", "end_time": "16:00", "location": "Plano, TX",
        "guests_or_designs": 10, "preferred_complexity": "simple", "travel_minutes": 30,
    }, raw_message="[SYNTHETIC] Hi! Birthday party in Plano, about 10 girls, simple designs, 2-4pm.",
        source="manual", is_demo=True, actor="system")
    wf.process_inquiry(conn, a, now)
    wf.save_quote(conn, a, pricing_method="per_design",
                  lines=[{"size": "small", "sides": 10, "unit_price_cents": starting["small"]}],
                  travel_fee_cents=0, actor="system")
    wf.approve_quote(conn, a, now, actor="system")
    wf.record_customer_acceptance(conn, a, actor="system")
    wf.confirm_booking(conn, a, now, actor="system")

    # 2. Pending customer acceptance
    b = wf.create_inquiry(conn, {
        "customer_name": "Riya Placeholder", "contact": "(469) 555-0101 (synthetic)", "event_type": "Bridal shower",
        "event_date": _d(now, 10), "start_time": "11:00", "end_time": "13:00", "location": "Allen, TX",
        "guests_or_designs": 6, "preferred_complexity": "moderate", "travel_minutes": 20,
    }, raw_message="[SYNTHETIC] Bridal shower in Allen, 6 guests, 11am-1pm, moderate designs please.",
        source="manual", is_demo=True, actor="system")
    wf.process_inquiry(conn, b, now)
    wf.save_quote(conn, b, pricing_method="per_design",
                  lines=[{"size": "medium", "sides": 6, "unit_price_cents": starting["medium"]}],
                  travel_fee_cents=1000, actor="system")
    wf.approve_quote(conn, b, now, actor="system")

    # 3. Pending artist review (customer asked for hourly)
    c = wf.create_inquiry(conn, {
        "customer_name": "Jordan Sample", "contact": "(469) 555-0102 (synthetic)", "event_type": "Pop-up",
        "event_date": _d(now, 21), "start_time": "18:00", "end_time": "20:00", "location": "Frisco, TX",
        "preferred_pricing_method": "hourly", "preferred_complexity": "simple", "travel_minutes": 45,
    }, raw_message="[SYNTHETIC] Pop-up at our cafe in Frisco 6-8pm. Could you quote hourly?",
        source="manual", is_demo=True, actor="system")
    wf.process_inquiry(conn, c, now)

    # 4. Incomplete inquiry
    d = wf.create_inquiry(conn, {
        "customer_name": "Aisha Example", "contact": "(469) 555-0103 (synthetic)", "event_type": "Eid party",
    }, raw_message="[SYNTHETIC] Hi! Do you do henna for Eid parties? How much?",
        source="manual", is_demo=True, actor="system")
    wf.process_inquiry(conn, d, now)

    # 5. Manual availability block
    wf.add_block(conn, _d(now, 3), "09:00", "12:00", "Class (demo)", is_demo=True, actor="system", now=now)
    wf.log(conn, "DEMO_SEEDED", "ok", actor="system", detail={"note": "synthetic demonstration data"})


def ensure_seeded(conn) -> None:
    """Seed a brand-new, empty database (e.g. after a Streamlit Cloud restart)."""
    db.init_db(conn)
    empty = conn.execute("SELECT (SELECT COUNT(*) FROM inquiries) + (SELECT COUNT(*) FROM audit_log)").fetchone()[0]
    if empty == 0:
        seed(conn)


def reset_demo(conn, reason: str) -> None:
    if not (reason or "").strip():
        raise wf.GuardError("REASON_REQUIRED", "A reason is required to reset demo data.")
    db.wipe_all(conn)
    wf.log(conn, "DEMO_RESET", "ok", actor="artist", detail={"reason": reason.strip()})
    seed(conn)
