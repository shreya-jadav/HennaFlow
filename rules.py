"""Deterministic business rules for HennaFlow.

Pure functions only: no database, no AI, no Streamlit. Everything here is
predictable and directly unit-tested. Money is always integer cents.
"""

from __future__ import annotations

import calendar
import hashlib
import json
import re
from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo

TZ = ZoneInfo("America/Chicago")

# ---------------------------------------------------------------------------
# Field definitions
# ---------------------------------------------------------------------------

FIELD_LABELS = {
    "customer_name": "your name",
    "contact": "your phone number or contact information",
    "event_type": "the type of event or occasion",
    "event_date": "the event date (including the year)",
    "start_time": "the start time",
    "end_time": "the end time or how long you'd like henna service",
    "location": "the event location or city",
    "guests_or_designs": "the number of guests getting henna or designs requested",
}

TEXT_LIMITS = {
    "customer_name": 100,
    "contact": 150,
    "event_type": 60,
    "location": 200,
    "preferred_complexity": 60,
    "inspiration_text": 1000,
    "special_requests": 1000,
    "notes": 2000,
}

PRICING_METHODS = ("per_design", "hourly")
SIZES = ("mini", "small", "medium", "large")
SIZE_LABELS = {"mini": "Mini / strip", "small": "Small", "medium": "Medium", "large": "Large"}

MAX_EVENT_MINUTES = 12 * 60
# Sanity caps to catch typos. [ASSUMPTION] chosen as generous upper bounds.
MAX_SIDES_PER_LINE = 200
MAX_UNIT_PRICE_CENTS = 50_000      # $500 per side
MAX_HOURLY_RATE_CENTS = 50_000     # $500 per hour
MAX_TRAVEL_FEE_CENTS = 100_000     # $1,000
MAX_TRAVEL_MINUTES = 6 * 60


def now_local() -> datetime:
    return datetime.now(TZ)


def fmt_time12(value) -> str:
    """Display a stored 'HH:MM' (24-hour) time as '2:00 PM'. Storage stays 24-hour."""
    t = parse_time(value) if not isinstance(value, time) else value
    if t is None:
        return ""
    return t.strftime("%I:%M %p").lstrip("0")


def fmt_money(cents: int) -> str:
    sign = "-" if cents < 0 else ""
    cents = abs(cents)
    return f"{sign}${cents // 100:,}.{cents % 100:02d}"


# ---------------------------------------------------------------------------
# Parsing helpers
# ---------------------------------------------------------------------------

def parse_date(value) -> date | None:
    if value in (None, ""):
        return None
    if isinstance(value, date):
        return value
    return date.fromisoformat(str(value))


def parse_time(value) -> time | None:
    if value in (None, ""):
        return None
    if isinstance(value, time):
        return value
    return time.fromisoformat(str(value))


def _is_blank(value) -> bool:
    return value is None or (isinstance(value, str) and not value.strip())


# ---------------------------------------------------------------------------
# Reading dates the way customers write them (deterministic, no AI)
# ---------------------------------------------------------------------------

_MONTH_RE = (r"jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|june?|july?|aug(?:ust)?|"
             r"sep(?:t(?:ember)?)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?")
_MONTH_NUM = {m.lower(): i for i, m in enumerate(calendar.month_abbr) if m}


def valid_month_day(month, day, year=None) -> bool:
    """True if the day exists in that month (Feb 29 is allowed when the year is unknown)."""
    try:
        date(int(year) if year else 2000, int(month), int(day))
        return True
    except (TypeError, ValueError):
        return False


def month_day_label(month: int, day: int) -> str:
    return f"{calendar.month_name[int(month)]} {int(day)}"


def _year(raw: str | None) -> int | None:
    if not raw:
        return None
    raw = raw.lstrip("'")
    return 2000 + int(raw) if len(raw) == 2 else int(raw)


def parse_date_text(text: str | None) -> tuple[int, int, int | None] | None:
    """Read a date as customers write it: 'Dec. 21st', '21st of December', 'december 21',
    '12/21', '12/21/2026', '21 Dec 2026', 'December 21, 2026'…

    Returns (month, day, year-or-None). The year is ONLY returned when it is written —
    it is never assumed. Numeric dates use the US month/day order unless the first
    number is over 12. Returns None when no valid calendar date is written
    (e.g. 'next Saturday', 'Feb 30').
    """
    if not text:
        return None
    s = text.lower().replace("’", "'")
    s = re.sub(r"(\d)(st|nd|rd|th)\b", r"\1", s)
    s = re.sub(r"[,.]", " ", s)
    s = re.sub(r"\bof\b", " ", s)
    s = re.sub(r"\s+", " ", s)
    found: list[tuple[int, int, int, int | None]] = []   # (position, month, day, year)
    for m in re.finditer(rf"\b({_MONTH_RE})\s+(\d{{1,2}})(?:\s+(\d{{4}}|'\d{{2}}))?(?!\d)", s):
        found.append((m.start(), _MONTH_NUM[m.group(1)[:3]], int(m.group(2)), _year(m.group(3))))
    for m in re.finditer(rf"(?<![\d/])(\d{{1,2}})\s+({_MONTH_RE})\b(?:\s+(\d{{4}}|'\d{{2}}))?(?!\d)", s):
        found.append((m.start(), _MONTH_NUM[m.group(2)[:3]], int(m.group(1)), _year(m.group(3))))
    for m in re.finditer(r"(?<![\d/])(\d{1,2})/(\d{1,2})(?:/(\d{4}|\d{2}))?(?![\d/])", s):
        a, b = int(m.group(1)), int(m.group(2))
        month, day = (b, a) if a > 12 >= b else (a, b)
        found.append((m.start(), month, day, _year(m.group(3))))
    for _, month, day, year in sorted(found):
        if valid_month_day(month, day, year):
            return month, day, year
    return None


# ---------------------------------------------------------------------------
# Validation
# ---------------------------------------------------------------------------

@dataclass
class ValidationResult:
    missing: list[str] = field(default_factory=list)      # must be asked from the customer
    errors: list[tuple[str, str]] = field(default_factory=list)
    to_confirm: list[str] = field(default_factory=list)   # known in part; the artist confirms (e.g. year)
    end_time: time | None = None          # effective end (from end_time or duration)
    duration_minutes: int | None = None

    @property
    def ok(self) -> bool:
        return not self.missing and not self.errors and not self.to_confirm

    @property
    def schedule_known(self) -> bool:
        """Service length is optional; without it only the start time can be checked for conflicts."""
        return self.end_time is not None


def validate_inquiry(data: dict, now: datetime | None = None) -> ValidationResult:
    """Check required fields and value sanity. Never fills in missing values."""
    now = now or now_local()
    res = ValidationResult()
    method = data.get("preferred_pricing_method") or "per_design"

    if method not in PRICING_METHODS:
        res.errors.append(("preferred_pricing_method", "Pricing method must be per-design or hourly."))

    required = ["customer_name", "contact", "event_type", "event_date", "start_time", "location"]
    if method == "per_design":
        required.append("guests_or_designs")
    month, day = data.get("event_month"), data.get("event_day")
    has_month_day = not _is_blank(month) and not _is_blank(day)
    for f in required:
        if _is_blank(data.get(f)):
            if f == "event_date" and has_month_day:
                res.to_confirm.append("event_date")   # month/day known; artist selects the year
            else:
                res.missing.append(f)
    if has_month_day and _is_blank(data.get("event_date")) and not valid_month_day(month, day):
        res.errors.append(("event_date", "That month and day do not exist."))

    # Service length (end time OR duration) is optional; it is validated only when given.
    has_end = not _is_blank(data.get("end_time"))
    has_duration = not _is_blank(data.get("duration_minutes"))

    for f, limit in TEXT_LIMITS.items():
        v = data.get(f)
        if isinstance(v, str) and len(v) > limit:
            res.errors.append((f, f"Too long (max {limit} characters)."))

    # Date
    event_date = None
    try:
        event_date = parse_date(data.get("event_date"))
    except ValueError:
        res.errors.append(("event_date", "Not a valid date (use YYYY-MM-DD)."))

    # Times
    start = end = None
    try:
        start = parse_time(data.get("start_time"))
    except ValueError:
        res.errors.append(("start_time", "Not a valid time (use HH:MM)."))
    if has_end:
        try:
            end = parse_time(data.get("end_time"))
        except ValueError:
            res.errors.append(("end_time", "Not a valid time (use HH:MM)."))
    elif has_duration:
        try:
            dur = int(data.get("duration_minutes"))
            if dur <= 0:
                raise ValueError
            if start is not None:
                end_dt = datetime.combine(date(2000, 1, 1), start) + timedelta(minutes=dur)
                if end_dt.date() != date(2000, 1, 1):
                    res.errors.append(("end_time", "Overnight events are not supported in this prototype."))
                else:
                    end = end_dt.time()
        except (TypeError, ValueError):
            res.errors.append(("duration_minutes", "Duration must be a positive whole number of minutes."))

    if start and end:
        minutes = (datetime.combine(date(2000, 1, 1), end) - datetime.combine(date(2000, 1, 1), start)).seconds // 60
        if end <= start:
            res.errors.append(("end_time", "End time must be after start time (no overnight events)."))
        elif minutes > MAX_EVENT_MINUTES:
            res.errors.append(("end_time", "Events longer than 12 hours are not supported."))
        else:
            res.end_time = end
            res.duration_minutes = minutes

    if event_date and start:
        start_dt = datetime.combine(event_date, start, tzinfo=TZ)
        if start_dt < now:
            res.errors.append(("event_date", "The event date and time are in the past."))

    # Guests / designs
    g = data.get("guests_or_designs")
    if not _is_blank(g):
        try:
            if int(g) < 1 or int(g) != float(g):
                raise ValueError
        except (TypeError, ValueError):
            res.errors.append(("guests_or_designs", "Must be a whole number of at least 1."))

    # Budget (reference only)
    b = data.get("customer_budget_cents")
    if not _is_blank(b):
        try:
            if int(b) < 0:
                raise ValueError
        except (TypeError, ValueError):
            res.errors.append(("customer_budget_cents", "Budget cannot be negative."))

    t = data.get("travel_minutes")
    if not _is_blank(t):
        try:
            if not 0 <= int(t) <= MAX_TRAVEL_MINUTES:
                raise ValueError
        except (TypeError, ValueError):
            res.errors.append(("travel_minutes", f"Travel time must be 0–{MAX_TRAVEL_MINUTES} minutes."))

    return res


# ---------------------------------------------------------------------------
# Pricing
# ---------------------------------------------------------------------------

class QuoteError(ValueError):
    """Raised when quote inputs break a pricing rule. .problems lists reasons."""

    def __init__(self, problems: list[str]):
        super().__init__("; ".join(problems))
        self.problems = problems


@dataclass
class Quote:
    pricing_method: str
    lines: list[dict]
    hourly_rate_cents: int | None
    duration_minutes: int | None
    subtotal_cents: int
    travel_fee_cents: int
    discount_cents: int
    discount_reason: str
    total_cents: int

    def as_dict(self) -> dict:
        return {
            "pricing_method": self.pricing_method,
            "lines": self.lines,
            "hourly_rate_cents": self.hourly_rate_cents,
            "duration_minutes": self.duration_minutes,
            "subtotal_cents": self.subtotal_cents,
            "travel_fee_cents": self.travel_fee_cents,
            "discount_cents": self.discount_cents,
            "discount_reason": self.discount_reason,
            "total_cents": self.total_cents,
        }


def _as_int(value, name: str, problems: list[str]) -> int | None:
    if isinstance(value, bool):
        problems.append(f"{name} must be a number.")
        return None
    try:
        f = float(value)
    except (TypeError, ValueError):
        problems.append(f"{name} must be a number.")
        return None
    if f != int(f):
        problems.append(f"{name} must be a whole number.")
        return None
    return int(f)


def calculate_quote(
    pricing_method: str,
    starting_prices_cents: dict[str, int],
    lines: list[dict] | None = None,
    hourly_rate_cents=None,
    duration_minutes=None,
    travel_fee_cents=0,
    discount_cents=0,
    discount_reason: str = "",
) -> Quote:
    """Compute a preliminary quote from artist-chosen inputs and approved settings.

    Rules: unit price >= size starting price; no negatives; a discount needs a
    reason and cannot exceed subtotal + travel; total >= 0.
    """
    problems: list[str] = []
    clean_lines: list[dict] = []
    rate = None
    minutes = None

    if pricing_method == "per_design":
        if not lines:
            problems.append("Add at least one design line (sides × size).")
        for i, line in enumerate(lines or [], start=1):
            size = line.get("size")
            if size in (None, ""):
                problems.append(f"Line {i}: choose a size.")
                continue
            if size not in SIZES:
                problems.append(f"Line {i}: unknown size '{size}'.")
                continue
            sides = _as_int(line.get("sides"), f"Line {i} sides", problems)
            unit = _as_int(line.get("unit_price_cents"), f"Line {i} unit price", problems)
            if sides is None or unit is None:
                continue
            floor = starting_prices_cents[size]
            if not 1 <= sides <= MAX_SIDES_PER_LINE:
                problems.append(f"Line {i}: sides must be between 1 and {MAX_SIDES_PER_LINE}.")
            if unit < floor:
                problems.append(
                    f"Line {i}: {SIZE_LABELS[size]} unit price {fmt_money(unit)} is below the starting "
                    f"price {fmt_money(floor)}. Use the discount field (with a reason) instead."
                )
            if unit > MAX_UNIT_PRICE_CENTS:
                problems.append(f"Line {i}: unit price above the {fmt_money(MAX_UNIT_PRICE_CENTS)} sanity limit.")
            clean_lines.append({"size": size, "sides": sides, "unit_price_cents": unit,
                                "line_total_cents": sides * unit})
        subtotal = sum(l["line_total_cents"] for l in clean_lines)
    elif pricing_method == "hourly":
        rate = _as_int(hourly_rate_cents, "Hourly rate", problems) if hourly_rate_cents not in (None, "") else None
        minutes = _as_int(duration_minutes, "Duration", problems) if duration_minutes not in (None, "") else None
        if rate is None and not any("Hourly rate" in p for p in problems):
            problems.append("Enter an hourly rate (there is no default rate).")
        elif rate is not None and not 0 < rate <= MAX_HOURLY_RATE_CENTS:
            problems.append(f"Hourly rate must be above $0 and at most {fmt_money(MAX_HOURLY_RATE_CENTS)}.")
        if minutes is None and not any("Duration" in p for p in problems):
            problems.append("Hourly pricing needs a service duration — add an end time or duration to the "
                            "event details first.")
        elif minutes is not None and not 0 < minutes <= MAX_EVENT_MINUTES:
            problems.append("Duration must be between 1 minute and 12 hours.")
        subtotal = (rate * minutes + 30) // 60 if rate and minutes and not problems else 0
    else:
        problems.append("Pricing method must be 'per_design' or 'hourly'.")
        subtotal = 0

    travel = _as_int(travel_fee_cents or 0, "Travel fee", problems)
    discount = _as_int(discount_cents or 0, "Discount", problems)
    reason = (discount_reason or "").strip()
    if travel is not None and not 0 <= travel <= MAX_TRAVEL_FEE_CENTS:
        problems.append(f"Travel fee must be between $0 and {fmt_money(MAX_TRAVEL_FEE_CENTS)}.")
    if discount is not None:
        if discount < 0:
            problems.append("Discount cannot be negative.")
        if discount > 0 and not reason:
            problems.append("A discount requires a written reason.")
        if travel is not None and discount > subtotal + travel:
            problems.append("Discount cannot be larger than the subtotal plus travel fee.")

    if problems:
        raise QuoteError(problems)

    total = subtotal + travel - discount
    return Quote(pricing_method, clean_lines, rate, minutes, subtotal, travel, discount,
                 reason if discount else "", total)


# ---------------------------------------------------------------------------
# Availability / conflicts
# ---------------------------------------------------------------------------

@dataclass
class Window:
    """An occupied time range. core = the event itself; busy = core plus buffers."""
    ref_type: str            # 'booking' | 'block' | 'pending' | 'candidate'
    ref_id: int | None
    label: str
    core_start: datetime     # UTC
    core_end: datetime
    busy_start: datetime
    busy_end: datetime


def _to_utc(d: date, t: time) -> datetime:
    # zoneinfo applies the correct CST/CDT offset for that specific date.
    return datetime.combine(d, t, tzinfo=TZ).astimezone(timezone.utc)


def event_window(event_date, start_time, end_time, travel_minutes=0, prep_minutes=0,
                 ref_type="candidate", ref_id=None, label="") -> Window:
    d, s, e = parse_date(event_date), parse_time(start_time), parse_time(end_time)
    # Unknown service length: treat the event as a single moment at its start time
    # (a partial check — only the start, plus travel/prep before and after, can be verified).
    core_start = _to_utc(d, s)
    core_end = _to_utc(d, e) if e else core_start + timedelta(minutes=1)
    pad = timedelta(minutes=int(travel_minutes or 0) + int(prep_minutes or 0))
    return Window(ref_type, ref_id, label, core_start, core_end, core_start - pad, core_end + pad)


def block_window(block_date, start_time, end_time, ref_id=None, label="") -> Window:
    return event_window(block_date, start_time, end_time, 0, 0, "block", ref_id, label)


@dataclass
class Conflict:
    ref_type: str
    ref_id: int | None
    label: str
    buffer_only: bool        # True if only the travel/prep buffer overlaps

    def describe(self) -> str:
        what = "manual availability block" if self.ref_type == "block" else (
            "confirmed booking" if self.ref_type == "booking" else "pending quote")
        why = ("only once travel/prep time is included" if self.buffer_only
               else "with the event time itself")
        return f"Overlaps {what} '{self.label}' {why}."


def _overlaps(a_start, a_end, b_start, b_end) -> bool:
    # Touching end-to-start is allowed.
    return a_start < b_end and b_start < a_end


def find_conflicts(candidate: Window, others: list[Window]) -> list[Conflict]:
    """Compare a candidate's busy window against each other window's busy window.

    [ASSUMPTION] Conservative: travel is counted for both bookings (the artist
    returns home between events).
    """
    found = []
    for o in others:
        if _overlaps(candidate.busy_start, candidate.busy_end, o.busy_start, o.busy_end):
            core = _overlaps(candidate.core_start, candidate.core_end, o.core_start, o.core_end)
            found.append(Conflict(o.ref_type, o.ref_id, o.label, buffer_only=not core))
    return found


# ---------------------------------------------------------------------------
# Fingerprint (binds approvals to exact details + quote)
# ---------------------------------------------------------------------------

FINGERPRINT_FIELDS = ("customer_name", "contact", "event_type", "event_date", "start_time",
                      "end_time", "duration_minutes", "location", "guests_or_designs",
                      "travel_minutes")


def fingerprint(inquiry: dict, quote: dict) -> str:
    payload = {
        "inquiry": {k: (str(inquiry.get(k)) if inquiry.get(k) not in (None, "") else None)
                    for k in FINGERPRINT_FIELDS},
        "quote": {k: quote.get(k) for k in ("pricing_method", "lines", "hourly_rate_cents",
                                            "duration_minutes", "subtotal_cents", "travel_fee_cents",
                                            "discount_cents", "discount_reason", "total_cents")},
    }
    return hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()


# ---------------------------------------------------------------------------
# Message templates (no AI)
# ---------------------------------------------------------------------------

def draft_followup(data: dict, missing: list[str], business_name: str = "") -> str:
    name = (data.get("customer_name") or "").strip() or "there"
    event = (data.get("event_type") or "").strip() or "your event"
    others = [f for f in missing if f != "contact"]
    parts = []
    if others:
        items = "\n".join(f"• {FIELD_LABELS.get(f, f)}" for f in others)
        parts.append(f"To check my availability and prepare a quote, could you please share:\n{items}")
    if "contact" in missing:
        parts.append("Please provide your phone number or contact information.")
    sign = f"\n\n— {business_name}" if business_name else ""
    return (f"Hi {name}! Thank you for reaching out about henna for {event}. "
            + "\n\n".join(parts) + f"\n\nThank you!{sign}")


def draft_quote_message(data: dict, quote: dict, business_name: str = "") -> str:
    name = (data.get("customer_name") or "").strip() or "there"
    lines = []
    if quote["pricing_method"] == "per_design":
        for l in quote["lines"]:
            lines.append(f"• {l['sides']} side(s), {SIZE_LABELS[l['size']]} @ {fmt_money(l['unit_price_cents'])}"
                         f" = {fmt_money(l['line_total_cents'])}")
    else:
        hrs = quote["duration_minutes"] / 60
        lines.append(f"• {hrs:g} hour(s) @ {fmt_money(quote['hourly_rate_cents'])}/hr"
                     f" = {fmt_money(quote['subtotal_cents'])}")
    if quote["travel_fee_cents"]:
        lines.append(f"• Travel: {fmt_money(quote['travel_fee_cents'])}")
    if quote["discount_cents"]:
        lines.append(f"• Discount: -{fmt_money(quote['discount_cents'])}")
    start, end = fmt_time12(data.get("start_time")), fmt_time12(data.get("end_time"))
    sign = f"\n\n— {business_name}" if business_name else ""
    return (f"Hi {name}! Here is my quote for your {data.get('event_type') or 'event'} on "
            f"{data.get('event_date')} from {start} to {end} at {data.get('location')}:\n"
            + "\n".join(lines)
            + f"\nTotal: {fmt_money(quote['total_cents'])}\n\n"
              f"Please reply to confirm these details and the quote, and I'll reserve the time for you.{sign}")
