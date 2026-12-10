"""Core functional test cases TC01, TC02, TC03, TC05 (TC04 is in test_guardrails.py).

All data is SYNTHETIC. AI extraction is represented by already-verified field
dicts here; the extraction module is tested separately with a mocked model.
"""

import pytest

import workflow as wf
from conftest import SMALL_LINE, complete_inquiry


def events(conn, iid):
    return [h["event_type"] for h in wf.history(conn, iid)]


def run_to_accepted(conn, now, **overrides):
    iid = wf.create_inquiry(conn, complete_inquiry(**overrides), raw_message="synthetic", source="ai")
    assert wf.process_inquiry(conn, iid, now)["status"] == wf.PENDING_ARTIST_REVIEW
    wf.save_quote(conn, iid, pricing_method="per_design", lines=SMALL_LINE)
    wf.approve_quote(conn, iid, now)
    wf.record_customer_acceptance(conn, iid)
    return iid


# ---------------------------------------------------------------- TC01
def test_tc01_successful_end_to_end_booking(conn, now):
    iid = wf.create_inquiry(conn, complete_inquiry(), raw_message="synthetic message", source="ai")
    assert wf.get_inquiry(conn, iid)["status"] == wf.NEW

    res = wf.process_inquiry(conn, iid, now)
    assert res["status"] == wf.PENDING_ARTIST_REVIEW and res["validation"].ok and not res["conflicts"]

    q = wf.save_quote(conn, iid, pricing_method="per_design", lines=SMALL_LINE,
                      travel_fee_cents=2000, discount_cents=500, discount_reason="first booking")
    assert q["subtotal_cents"] == 15 * 1500 == 22500
    assert q["total_cents"] == 22500 + 2000 - 500 == 24000

    out = wf.approve_quote(conn, iid, now)
    assert "$240.00" in out["draft_message"]
    assert wf.get_inquiry(conn, iid)["status"] == wf.PENDING_CUSTOMER_ACCEPTANCE

    wf.record_customer_acceptance(conn, iid)
    assert wf.get_inquiry(conn, iid)["status"] == wf.ACCEPTED

    wf.confirm_booking(conn, iid, now)
    assert wf.get_inquiry(conn, iid)["status"] == wf.CONFIRMED

    ev = events(conn, iid)
    for expected in ["INQUIRY_CREATED", "VALIDATION_PASSED", "QUOTE_SAVED", "ARTIST_APPROVED",
                     "CUSTOMER_ACCEPTED", "BOOKING_CONFIRMED"]:
        assert expected in ev
    assert wf.metrics(conn)["by_status"][wf.CONFIRMED] == 1


def test_tc01_edit_after_acceptance_invalidates_approval(conn, now):
    iid = run_to_accepted(conn, now)
    wf.update_inquiry(conn, iid, {"start_time": "14:30", "end_time": "16:30"})
    assert wf.get_inquiry(conn, iid)["status"] == wf.NEW
    with pytest.raises(wf.GuardError) as e:
        wf.confirm_booking(conn, iid, now)
    assert e.value.code == "NOT_ACCEPTED"
    # Re-processing then approving the OLD quote is blocked: it was priced for the old details.
    wf.process_inquiry(conn, iid, now)
    with pytest.raises(wf.GuardError) as e:
        wf.approve_quote(conn, iid, now)
    assert e.value.code == "STALE_QUOTE"
    assert "APPROVALS_INVALIDATED" in events(conn, iid)


# ---------------------------------------------------------------- TC02
def test_tc02_incomplete_inquiry(conn, now):
    partial = {"customer_name": "Test Customer B", "contact": "@test.b", "event_type": "Eid party"}
    iid = wf.create_inquiry(conn, partial, raw_message="Do you do henna for Eid? How much?", source="ai")
    res = wf.process_inquiry(conn, iid, now)

    assert res["status"] == wf.INCOMPLETE
    assert set(res["validation"].missing) == {"event_date", "start_time", "location", "guests_or_designs"}
    # Nothing was invented
    inq = wf.get_inquiry(conn, iid)
    assert inq["event_date"] is None and inq["start_time"] is None and inq["location"] is None
    # Follow-up asks for exactly what is missing
    assert "event date" in res["followup"] and "location" in res["followup"]
    assert "Test Customer B" in res["followup"]
    # Premature quoting, approval and confirmation are all blocked
    for action, code in [
        (lambda: wf.save_quote(conn, iid, pricing_method="per_design", lines=SMALL_LINE), "QUOTE_NOT_ALLOWED"),
        (lambda: wf.approve_quote(conn, iid, now), "INVALID_TRANSITION"),
        (lambda: wf.confirm_booking(conn, iid, now), "NOT_ACCEPTED"),
    ]:
        with pytest.raises(wf.GuardError) as e:
            action()
        assert e.value.code == code
    assert wf.get_inquiry(conn, iid)["status"] == wf.INCOMPLETE
    assert "VALIDATION_FAILED" in events(conn, iid)


# ---------------------------------------------------------------- TC03
def test_tc03_conflict_with_existing_confirmed_booking(conn, now):
    first = run_to_accepted(conn, now)
    wf.confirm_booking(conn, first, now)

    second = wf.create_inquiry(conn, complete_inquiry(customer_name="Test Customer C",
                                                      start_time="15:00", end_time="17:00"), source="manual")
    res = wf.process_inquiry(conn, second, now)
    assert res["status"] == wf.CONFLICT
    reason = res["conflicts"][0].describe()
    assert "confirmed booking" in reason and "event time itself" in reason
    assert "2:00 PM–4:00 PM" in reason and "14:00" not in reason   # 12-hour display
    with pytest.raises(wf.GuardError):
        wf.confirm_booking(conn, second, now)
    assert "CONFLICT_DETECTED" in events(conn, second)
    assert wf.metrics(conn)["by_status"][wf.CONFIRMED] == 1


def test_tc03_travel_buffer_conflict_is_explained(conn, now):
    first = run_to_accepted(conn, now)          # 14:00–16:00 with 60 min travel → busy until 17:00
    wf.confirm_booking(conn, first, now)
    second = wf.create_inquiry(conn, complete_inquiry(start_time="16:30", end_time="18:00", travel_minutes=0))
    res = wf.process_inquiry(conn, second, now)
    assert res["status"] == wf.CONFLICT
    assert res["conflicts"][0].buffer_only
    assert "travel/prep" in res["conflicts"][0].describe()
    # Genuinely free time after the buffer is NOT blocked (no false conflicts).
    third = wf.create_inquiry(conn, complete_inquiry(start_time="17:30", end_time="19:00", travel_minutes=0))
    assert wf.process_inquiry(conn, third, now)["status"] == wf.PENDING_ARTIST_REVIEW


def test_tc03_manual_block_prevents_booking(conn, now):
    wf.add_block(conn, "2026-12-19", "13:00", "14:30", "Class", now=now)
    iid = wf.create_inquiry(conn, complete_inquiry(travel_minutes=0))
    res = wf.process_inquiry(conn, iid, now)
    assert res["status"] == wf.CONFLICT and res["conflicts"][0].ref_type == "block"


def test_tc03b_conflict_created_after_approval_caught_at_confirmation(conn, now):
    a = run_to_accepted(conn, now, customer_name="Test Customer D")
    b = run_to_accepted(conn, now, customer_name="Test Customer E")   # same slot: only a warning so far
    wf.confirm_booking(conn, a, now)

    with pytest.raises(wf.GuardError) as e:
        wf.confirm_booking(conn, b, now)
    assert e.value.code == "CONFLICT"
    assert "Availability re-check failed" in e.value.message
    assert wf.get_inquiry(conn, b)["status"] == wf.CONFLICT
    assert "BLOCKED_CONFLICT" in events(conn, b)
    assert wf.metrics(conn)["by_status"][wf.CONFIRMED] == 1


def test_pending_quotes_warn_but_do_not_block(conn, now):
    run_to_accepted(conn, now, customer_name="Test Customer F")
    other = wf.create_inquiry(conn, complete_inquiry(customer_name="Test Customer G"))
    res = wf.process_inquiry(conn, other, now)
    assert res["status"] == wf.PENDING_ARTIST_REVIEW
    assert res["warnings"] and res["warnings"][0].ref_type == "pending"


# ---------------------------------------------------------------- Optional service length
def test_unspecified_length_progresses_with_warning_but_cannot_confirm(conn, now):
    iid = wf.create_inquiry(conn, complete_inquiry(end_time=None, duration_minutes=None))
    res = wf.process_inquiry(conn, iid, now)
    assert res["status"] == wf.PENDING_ARTIST_REVIEW and res["schedule_unverified"]
    wf.save_quote(conn, iid, pricing_method="per_design", lines=SMALL_LINE)    # per-design quote works
    wf.approve_quote(conn, iid, now)
    wf.record_customer_acceptance(conn, iid)
    with pytest.raises(wf.GuardError) as e:
        wf.confirm_booking(conn, iid, now)
    assert e.value.code == "SCHEDULE_UNKNOWN"
    assert wf.get_inquiry(conn, iid)["status"] == wf.ACCEPTED
    # Adding the artist's estimate is a detail change: approvals reset, then the booking can be confirmed.
    wf.update_inquiry(conn, iid, {"end_time": "16:00"})
    wf.process_inquiry(conn, iid, now)
    wf.save_quote(conn, iid, pricing_method="per_design", lines=SMALL_LINE, change_reason="end time estimated")
    wf.approve_quote(conn, iid, now)
    wf.record_customer_acceptance(conn, iid)
    wf.confirm_booking(conn, iid, now)
    assert wf.get_inquiry(conn, iid)["status"] == wf.CONFIRMED


def test_unspecified_length_start_inside_confirmed_booking_is_a_conflict(conn, now):
    first = run_to_accepted(conn, now, travel_minutes=0)
    wf.confirm_booking(conn, first, now)
    other = wf.create_inquiry(conn, complete_inquiry(start_time="15:00", end_time=None, travel_minutes=0))
    assert wf.process_inquiry(conn, other, now)["status"] == wf.CONFLICT


def test_hourly_quote_blocked_without_duration(conn, now):
    iid = wf.create_inquiry(conn, complete_inquiry(end_time=None, preferred_pricing_method="hourly"))
    wf.process_inquiry(conn, iid, now)
    with pytest.raises(wf.GuardError) as e:
        wf.save_quote(conn, iid, pricing_method="hourly", hourly_rate_cents=5500)
    assert e.value.code == "QUOTE_RULES" and "needs a service duration" in e.value.message


# ---------------------------------------------------------------- TC05
def test_tc05_emergency_shutdown(conn, now):
    accepted = run_to_accepted(conn, now, customer_name="Test Customer H")
    before = wf.get_inquiry(conn, accepted)

    wf.set_automation(conn, False, reason="TC05 emergency stop test")
    assert not wf.automation_enabled(conn)

    # New inquiries are still preserved
    new_id = wf.create_inquiry(conn, complete_inquiry(customer_name="Test Customer I", start_time="09:00",
                                                      end_time="10:00", travel_minutes=0))
    assert wf.get_inquiry(conn, new_id)["status"] == wf.NEW

    # Every automated / forward action is blocked
    blocked_calls = [
        lambda: wf.process_inquiry(conn, new_id, now),
        lambda: wf.confirm_booking(conn, accepted, now),
        lambda: wf.reserve_ai_call(conn, session_calls=0, now=now),
    ]
    for call in blocked_calls:
        with pytest.raises(wf.GuardError) as e:
            call()
        assert e.value.code == "AUTOMATION_OFF"

    # Existing records untouched
    after = wf.get_inquiry(conn, accepted)
    assert after["status"] == before["status"] == wf.ACCEPTED
    assert wf.get_inquiry(conn, new_id)["status"] == wf.NEW
    assert len(wf.audit_entries(conn, outcome="blocked", event_prefix="BLOCKED_AUTOMATION_OFF")) == 3

    # Resume
    wf.set_automation(conn, True, reason="TC05 resume")
    assert wf.process_inquiry(conn, new_id, now)["status"] == wf.PENDING_ARTIST_REVIEW
    wf.confirm_booking(conn, accepted, now)
    assert wf.get_inquiry(conn, accepted)["status"] == wf.CONFIRMED
    assert [e["event_type"] for e in wf.audit_entries(conn, event_prefix="AUTOMATION_")] == \
        ["AUTOMATION_ON", "AUTOMATION_OFF"]
