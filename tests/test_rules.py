"""Unit tests for deterministic rules (pricing, validation, conflicts)."""

import pytest

import rules
from conftest import NOW, complete_inquiry

PRICES = {"mini": 1200, "small": 1500, "medium": 2000, "large": 3000}


# ---------------- Pricing ----------------

def test_per_design_worked_example_from_design_doc():
    q = rules.calculate_quote("per_design", PRICES,
                              lines=[{"size": "small", "sides": 4, "unit_price_cents": 1500},
                                     {"size": "large", "sides": 2, "unit_price_cents": 3500}],
                              travel_fee_cents=2000, discount_cents=1000, discount_reason="repeat customer")
    assert q.subtotal_cents == 13000
    assert q.total_cents == 14000


def test_unit_price_below_starting_price_is_rejected():
    with pytest.raises(rules.QuoteError) as e:
        rules.calculate_quote("per_design", PRICES, lines=[{"size": "medium", "sides": 2, "unit_price_cents": 1500}])
    assert "below the starting price" in str(e.value)


def test_discount_requires_reason_and_cannot_exceed_total():
    with pytest.raises(rules.QuoteError, match="reason"):
        rules.calculate_quote("per_design", PRICES, lines=[{"size": "mini", "sides": 1, "unit_price_cents": 1200}],
                              discount_cents=200)
    with pytest.raises(rules.QuoteError, match="larger than"):
        rules.calculate_quote("per_design", PRICES, lines=[{"size": "mini", "sides": 1, "unit_price_cents": 1200}],
                              discount_cents=5000, discount_reason="x")


@pytest.mark.parametrize("field,value", [("travel_fee_cents", -100), ("discount_cents", -5)])
def test_negative_money_rejected(field, value):
    kwargs = {field: value}
    with pytest.raises(rules.QuoteError):
        rules.calculate_quote("per_design", PRICES, lines=[{"size": "small", "sides": 1, "unit_price_cents": 1500}],
                              **kwargs)


def test_hourly_requires_artist_rate_no_default():
    with pytest.raises(rules.QuoteError, match="no default rate"):
        rules.calculate_quote("hourly", PRICES, duration_minutes=120)


def test_hourly_real_example_math():
    # Mirrors the artist's real McKinney discussion: 2 h x $55 = $110 (synthetic test, real arithmetic)
    q = rules.calculate_quote("hourly", PRICES, hourly_rate_cents=5500, duration_minutes=120)
    assert q.total_cents == 11000


def test_hourly_partial_hour_rounds_to_nearest_cent():
    q = rules.calculate_quote("hourly", PRICES, hourly_rate_cents=5500, duration_minutes=90)
    assert q.subtotal_cents == 8250


def test_non_integer_and_bool_inputs_rejected():
    with pytest.raises(rules.QuoteError):
        rules.calculate_quote("per_design", PRICES, lines=[{"size": "small", "sides": 1.5, "unit_price_cents": 1500}])
    with pytest.raises(rules.QuoteError):
        rules.calculate_quote("per_design", PRICES, lines=[{"size": "small", "sides": True, "unit_price_cents": 1500}])


# ---------------- Validation ----------------

def test_complete_inquiry_is_valid():
    assert rules.validate_inquiry(complete_inquiry(), NOW).ok


def test_missing_fields_are_listed_not_invented():
    v = rules.validate_inquiry({"customer_name": "X", "event_type": "Party"}, NOW)
    assert set(v.missing) == {"contact", "event_date", "start_time", "location", "guests_or_designs"}


def test_service_length_is_optional():
    v = rules.validate_inquiry(complete_inquiry(end_time=None, duration_minutes=None), NOW)
    assert v.ok and not v.schedule_known and "end_time" not in v.missing
    assert "end time" not in rules.draft_followup({"customer_name": "Sam"}, v.missing + ["location"])


def test_unknown_length_still_catches_a_start_inside_a_booking():
    booking = rules.event_window("2026-12-19", "14:00", "16:00", 0, 0, "booking", 1, "b")
    for start in ("14:00", "15:00", "15:59"):
        cand = rules.event_window("2026-12-19", start, None)
        assert rules.find_conflicts(cand, [booking]), start
    assert rules.find_conflicts(rules.event_window("2026-12-19", "16:00", None), [booking]) == []


def test_hourly_quote_needs_a_duration():
    with pytest.raises(rules.QuoteError, match="needs a service duration"):
        rules.calculate_quote("hourly", PRICES, hourly_rate_cents=5500, duration_minutes=None)


def test_hourly_does_not_require_guest_count():
    v = rules.validate_inquiry(complete_inquiry(preferred_pricing_method="hourly", guests_or_designs=None), NOW)
    assert v.ok


def test_duration_can_replace_end_time():
    v = rules.validate_inquiry(complete_inquiry(end_time=None, duration_minutes=150), NOW)
    assert v.ok and v.end_time.strftime("%H:%M") == "16:30"


@pytest.mark.parametrize("overrides,field", [
    ({"end_time": "13:00"}, "end_time"),                       # end before start
    ({"start_time": "06:00", "end_time": "19:00"}, "end_time"),  # > 12 h
    ({"event_date": "2026-12-01"}, "event_date"),               # past
    ({"event_date": "2026-02-30"}, "event_date"),               # not a real date
    ({"guests_or_designs": 0}, "guests_or_designs"),
    ({"end_time": None, "duration_minutes": 600, "start_time": "20:00"}, "end_time"),  # overnight
])
def test_invalid_values_rejected(overrides, field):
    v = rules.validate_inquiry(complete_inquiry(**overrides), NOW)
    assert field in [f for f, _ in v.errors]


# ---------------- Reading customer-written dates ----------------

@pytest.mark.parametrize("text,expected", [
    ("December 21", (12, 21, None)), ("december 21", (12, 21, None)), ("DEC 21", (12, 21, None)),
    ("Dec 21", (12, 21, None)), ("Dec. 21st", (12, 21, None)), ("21st December", (12, 21, None)),
    ("21st of December", (12, 21, None)), ("December 21st", (12, 21, None)), ("12/21", (12, 21, None)),
    ("12/21/2026", (12, 21, 2026)), ("12/21/26", (12, 21, 2026)), ("December 21, 2026", (12, 21, 2026)),
    ("21 Dec 2026", (12, 21, 2026)), ("Dec 21 '26", (12, 21, 2026)), ("21/12", (12, 21, None)),
    ("Sept 3rd", (9, 3, None)), ("party on may 2 from 2-4pm", (5, 2, None)),
    ("Feb 29", (2, 29, None)),                              # allowed when no year is given
    ("Hi! Birthday party in McKinney on December 19 from 2-4 PM", (12, 19, None)),
])
def test_parse_date_text_formats(text, expected):
    assert rules.parse_date_text(text) == expected


@pytest.mark.parametrize("text", ["next Saturday", "this weekend", "Feb 30", "2/29/2027", "13/13", "2-4 PM",
                                  "call (469) 555-0199", ""])
def test_parse_date_text_rejects_non_dates(text):
    assert rules.parse_date_text(text) is None


def test_month_day_without_year_needs_artist_confirmation_not_customer():
    data = complete_inquiry(event_date=None, event_month=12, event_day=21)
    v = rules.validate_inquiry(data, NOW)
    assert v.to_confirm == ["event_date"] and "event_date" not in v.missing and not v.ok


def test_impossible_month_day_is_an_error():
    v = rules.validate_inquiry(complete_inquiry(event_date=None, event_month=2, event_day=30), NOW)
    assert "event_date" in [f for f, _ in v.errors]


# ---------------- Conflicts ----------------

def _w(start, end, travel=0, date="2026-12-19", ref="booking"):
    return rules.event_window(date, start, end, travel, 0, ref, 1, "x")


def test_touching_events_do_not_conflict():
    assert rules.find_conflicts(_w("14:00", "16:00"), [_w("16:00", "18:00")]) == []


def test_core_overlap_detected():
    c = rules.find_conflicts(_w("14:00", "16:00"), [_w("15:00", "17:00")])
    assert len(c) == 1 and not c[0].buffer_only


def test_buffer_only_overlap_detected_and_labeled():
    c = rules.find_conflicts(_w("14:00", "16:00", travel=60), [_w("16:30", "18:00")])
    assert len(c) == 1 and c[0].buffer_only


def test_dst_fall_back_day_uses_real_elapsed_time():
    # Nov 1, 2026: clocks fall back at 2:00 AM in Chicago, so 00:30–03:30 is 4 real hours.
    w = _w("00:30", "03:30", date="2026-11-01")
    assert (w.core_end - w.core_start).total_seconds() == 4 * 3600


# ---------------- Fingerprint & templates ----------------

def test_fingerprint_changes_when_details_change():
    q = {"pricing_method": "per_design", "lines": [], "total_cents": 100}
    assert rules.fingerprint(complete_inquiry(), q) != rules.fingerprint(complete_inquiry(start_time="15:00"), q)


@pytest.mark.parametrize("stored,shown", [("00:00", "12:00 AM"), ("09:30", "9:30 AM"), ("12:00", "12:00 PM"),
                                          ("13:05", "1:05 PM"), ("23:45", "11:45 PM")])
def test_12_hour_display_of_24_hour_storage(stored, shown):
    assert rules.fmt_time12(stored) == shown


def test_quote_message_uses_12_hour_times():
    q = rules.calculate_quote("hourly", PRICES, hourly_rate_cents=5500, duration_minutes=120).as_dict()
    msg = rules.draft_quote_message(complete_inquiry(), q)
    assert "from 2:00 PM to 4:00 PM" in msg and "14:00" not in msg


def test_followup_asks_for_phone_or_contact_with_exact_wording():
    msg = rules.draft_followup({"customer_name": "Sam"}, ["contact", "event_date"])
    assert "Please provide your phone number or contact information." in msg
    assert "event date" in msg
    only = rules.draft_followup({"customer_name": "Sam"}, ["contact"])
    assert "Please provide your phone number or contact information." in only
    assert "could you please share" not in only


def test_followup_lists_exactly_missing_fields():
    msg = rules.draft_followup({"customer_name": "Sam"}, ["event_date", "location"])
    assert "event date" in msg and "location" in msg and "start time" not in msg
