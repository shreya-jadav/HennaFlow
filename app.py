"""HennaFlow — Streamlit interface.

UI only. Every check, calculation and status change is delegated to the tested
backend (workflow.py / rules.py). Customer text is always HTML-escaped.
"""

from __future__ import annotations

import html
import json
import math
import os
from datetime import date, datetime, time, timedelta

import pandas as pd
import streamlit as st

import db
import extraction
import rules
import seed_data
import workflow as wf

st.set_page_config(page_title="HennaFlow · Henna by Shreya", layout="wide",
                   initial_sidebar_state="expanded")

PAGES = ["Dashboard", "New Inquiry", "Bookings & Calendar", "Monitoring & Controls"]
CHANNELS = ["Instagram DM", "WhatsApp", "Text / iMessage", "Email", "Referral / in person", "Other"]
EVENT_TYPES = ["Birthday party", "Wedding / bridal", "Bridal shower", "Private party", "Pop-up",
               "Festival (Eid, Diwali, Karva Chauth…)", "Individual appointment", "Community / corporate event",
               "Other"]
COMPLEXITY = ["Simple", "Moderate", "Intricate"]
SIZE_BY_LABEL = {v: k for k, v in rules.SIZE_LABELS.items()}
REQUIRED_LABELS = {
    "customer_name": "Customer name", "contact": "Phone Number / Contact Information", "event_type": "Event type",
    "event_date": "Event date", "start_time": "Start time", "location": "Location", "guests_or_designs": "Guests / designs (per-design pricing)",
}
EVENT_LABELS = {
    "INQUIRY_CREATED": "Inquiry saved", "INQUIRY_EDITED": "Details edited", "STATUS_CHANGED": "Status changed",
    "VALIDATION_PASSED": "Details complete & time available", "VALIDATION_FAILED": "Information missing or invalid",
    "CONFLICT_DETECTED": "Scheduling conflict detected", "QUOTE_SAVED": "Quotation prepared",
    "QUOTE_MODIFIED": "Quotation modified", "ARTIST_APPROVED": "Artist approved quotation",
    "CUSTOMER_ACCEPTED": "Customer acceptance recorded", "BOOKING_CONFIRMED": "Booking confirmed",
    "DECLINED": "Declined", "APPROVALS_INVALIDATED": "Approvals invalidated",
    "SETTING_CHANGED": "Setting changed", "AUTOMATION_ON": "Automation turned ON",
    "AUTOMATION_OFF": "Automation turned OFF", "BLOCK_ADDED": "Time blocked", "BLOCK_REMOVED": "Block removed",
    "DEMO_SEEDED": "Demo data loaded", "DEMO_RESET": "Demo data reset", "MODEL_FAILURE": "AI extraction failed",
    "AI_EXTRACTION_OK": "AI extraction succeeded",
}

# ---------------------------------------------------------------------------
# Styling
# ---------------------------------------------------------------------------

CSS = """
<style>
@import url('https://fonts.googleapis.com/css2?family=Cormorant+Garamond:wght@500;600;700&family=Inter:wght@400;500;600&display=swap');
:root { --ivory:#FAF6EE; --paper:#FFFDF8; --sand:#D9C7B4; --line:#E7DCCB; --sage:#82947B; --sage-d:#4F6147;
        --terra:#B56C50; --terra-d:#8A4630; --henna:#573B2D; --gold:#B8975A; --gold-d:#7A5F2E; --ink:#3B2A20; --muted:#7D6B5D; }
h1, h2, h3, .hf-serif { font-family: 'Cormorant Garamond', Georgia, serif !important; color: var(--henna) !important; letter-spacing: .2px; }
.block-container { padding-top: 2.2rem; max-width: 1280px; }
#MainMenu, footer { visibility: hidden; }
section[data-testid="stSidebar"] { background: #F3ECE1; border-right: 1px solid var(--line); }
.hf-brand { display:flex; align-items:center; gap:.7rem; margin:.2rem 0 1.1rem 0; }
.hf-brand .name { font-family:'Cormorant Garamond',Georgia,serif; font-size:1.9rem; font-weight:700; color:var(--henna); line-height:1; }
.hf-brand .biz { font-family:'Inter',sans-serif; font-size:.78rem; letter-spacing:.14em; text-transform:uppercase; color:var(--gold-d); margin-top:.25rem; }
.hf-tagline { font-family:'Cormorant Garamond',Georgia,serif; font-style:italic; color:var(--muted); font-size:1.02rem; margin:-.4rem 0 1rem 0; }
.hf-divider { height:1px; background:linear-gradient(90deg, transparent, var(--gold), transparent); margin:1rem 0; opacity:.6; }
.hf-header { margin-bottom: .4rem; }
.hf-header h1 { font-size: 2.35rem; margin: 0 0 .1rem 0; padding:0; }
.hf-header p { color: var(--muted); margin: 0; font-family:'Inter',sans-serif; }
.hf-card { background: var(--paper); border: 1px solid var(--line); border-radius: 14px; padding: 1rem 1.15rem; margin-bottom: .8rem; }
.hf-card h4 { font-family:'Cormorant Garamond',Georgia,serif; color:var(--henna); font-size:1.25rem; margin:0 0 .4rem 0; }
.hf-kpi { background: var(--paper); border: 1px solid var(--line); border-radius: 14px; padding: .9rem 1rem; height: 100%; border-top: 3px solid var(--sand); }
.hf-kpi .label { font-family:'Inter',sans-serif; font-size:.74rem; letter-spacing:.08em; text-transform:uppercase; color:var(--muted); }
.hf-kpi .value { font-family:'Cormorant Garamond',Georgia,serif; font-size:2.3rem; font-weight:700; color:var(--henna); line-height:1.1; }
.hf-kpi .hint { font-size:.8rem; color:var(--muted); }
.hf-kpi.tone-gold { border-top-color: var(--gold); } .hf-kpi.tone-sage { border-top-color: var(--sage); }
.hf-kpi.tone-terra { border-top-color: var(--terra); } .hf-kpi.tone-henna { border-top-color: var(--henna); }
.hf-badge { display:inline-block; padding:.18rem .62rem; border-radius:999px; font-size:.76rem; font-weight:600; font-family:'Inter',sans-serif; white-space:nowrap; }
.st-NEW { background:#EFE6DA; color:#573B2D; } .st-INCOMPLETE { background:#F3EAD7; color:#7A5F2E; }
.st-CONFLICT { background:#F4E1D9; color:#8A4630; } .st-PENDING_ARTIST_REVIEW { background:#F6EDDA; color:#6E5426; border:1px solid #E4D3AE; }
.st-PENDING_CUSTOMER_ACCEPTANCE { background:#EAEFE6; color:#4F6147; border:1px solid #CFDAC9; }
.st-ACCEPTED { background:#DCE6D7; color:#3F5138; } .st-CONFIRMED { background:#4F6147; color:#FFFFFF; }
.st-DECLINED { background:#ECE8E4; color:#6B625B; }
.hf-tag { display:inline-block; padding:.08rem .45rem; border-radius:6px; font-size:.7rem; font-weight:600; letter-spacing:.04em; text-transform:uppercase; margin-left:.35rem; }
.tag-demo { background:#EFE6DA; color:#7D6B5D; border:1px dashed #CDBBA6; } .tag-ai { background:#EAEFE6; color:#4F6147; }
.tag-manual { background:#F3ECE1; color:#7D6B5D; } .tag-real { background:#F6EDDA; color:#6E5426; }
.hf-off { background:#F4E1D9; border:1px solid #E5C2B3; border-left:4px solid var(--terra); color:#6E3725; border-radius:10px; padding:.7rem 1rem; margin-bottom:1rem; }
.hf-blocked { background:#FBF1EC; border:1px solid #E9CDBF; border-left:4px solid var(--terra); border-radius:10px; padding:.75rem 1rem; margin:.4rem 0 .8rem 0; color:#5E3324; }
.hf-blocked b { color:#8A4630; }
.hf-ok { background:#EEF3EB; border:1px solid #D3DFCD; border-left:4px solid var(--sage); border-radius:10px; padding:.75rem 1rem; margin:.4rem 0 .8rem 0; color:#33432D; }
.hf-warn { background:#FBF5E8; border:1px solid #EADBB8; border-left:4px solid var(--gold); border-radius:10px; padding:.65rem 1rem; margin:.3rem 0 .7rem 0; color:#5C4720; font-size:.92rem; }
.hf-row { display:flex; justify-content:space-between; gap:1rem; padding:.32rem 0; border-bottom:1px dashed var(--line); font-size:.92rem; }
.hf-row:last-child { border-bottom:none; } .hf-row .k { color:var(--muted); } .hf-row .v { color:var(--ink); text-align:right; font-weight:500; }
.hf-total { display:flex; justify-content:space-between; padding:.55rem 0 .1rem 0; margin-top:.3rem; border-top:2px solid var(--henna);
            font-family:'Cormorant Garamond',Georgia,serif; font-size:1.45rem; font-weight:700; color:var(--henna); }
.hf-steps { display:flex; gap:.3rem; flex-wrap:wrap; margin:.4rem 0 1rem 0; }
.hf-step { flex:1; min-width:110px; text-align:center; font-size:.74rem; padding:.45rem .3rem; border-radius:8px; background:#F3ECE1; color:#9C8A7A; font-family:'Inter',sans-serif; }
.hf-step.done { background:#E3EADF; color:#3F5138; } .hf-step.current { background:var(--henna); color:#FFF; font-weight:600; }
.hf-step.alert { background:#F4E1D9; color:#8A4630; font-weight:600; }
.hf-check { font-size:.9rem; padding:.18rem 0; } .hf-check .yes { color:var(--sage-d); font-weight:700; } .hf-check .no { color:var(--terra-d); font-weight:700; }
.hf-day { background:var(--paper); border:1px solid var(--line); border-radius:12px; padding:.55rem .55rem .3rem .55rem; min-height:150px; }
.hf-day.today { border-color:var(--gold); box-shadow:0 0 0 1px var(--gold) inset; }
.hf-day .dname { font-family:'Inter',sans-serif; font-size:.72rem; text-transform:uppercase; letter-spacing:.08em; color:var(--muted); }
.hf-day .dnum { font-family:'Cormorant Garamond',Georgia,serif; font-size:1.5rem; font-weight:700; color:var(--henna); line-height:1; margin-bottom:.35rem; }
.hf-ev { border-radius:8px; padding:.35rem .45rem; margin-bottom:.35rem; font-size:.76rem; line-height:1.25; }
.hf-ev .t { font-weight:600; } .hf-ev .s { opacity:.85; font-size:.7rem; }
.ev-booking { background:#E3EADF; border-left:3px solid var(--sage-d); color:#2F3D2A; }
.ev-pending { background:#FBF5E8; border-left:3px dashed var(--gold); color:#5C4720; }
.ev-block { background:#EFE6DA; border-left:3px solid #A8927D; color:#4A3628; }
.hf-legend span { display:inline-block; margin-right:1rem; font-size:.8rem; color:var(--muted); }
.hf-legend i { display:inline-block; width:.8rem; height:.8rem; border-radius:3px; margin-right:.3rem; vertical-align:-1px; }
.hf-tl { border-left:2px solid var(--line); margin-left:.4rem; padding-left:1rem; }
.hf-tl .item { position:relative; padding:.25rem 0 .55rem 0; font-size:.88rem; }
.hf-tl .item:before { content:''; position:absolute; left:-1.42rem; top:.55rem; width:.6rem; height:.6rem; border-radius:50%; background:var(--sand); }
.hf-tl .item.blocked:before { background:var(--terra); } .hf-tl .item.good:before { background:var(--sage); }
.hf-tl .when { color:var(--muted); font-size:.75rem; } .hf-tl .why { color:var(--muted); font-size:.8rem; }
.hf-flag { font-size:.76rem; color:#8A4630; margin:-.55rem 0 .5rem 0; }
.hf-ai { background:#F6F8F3; border:1px solid #D9E2D3; border-left:4px solid var(--sage); border-radius:10px;
         padding:.6rem .9rem; margin:.2rem 0 .8rem 0; font-size:.86rem; color:#33432D; }
.hf-footer { margin-top:2.5rem; padding-top:.6rem; border-top:1px solid #EFE6D8; text-align:center;
             font-family:'Inter',sans-serif; font-size:.72rem; line-height:1.5; color:#A8927D; }
.hf-footer svg { vertical-align:-2px; margin-right:.25rem; }
.hf-footer b { font-weight:600; color:#9A835F; }
.hf-footer .brand { margin-top:.1rem; opacity:.85; }
div[data-testid="stExpander"] details { background: var(--paper); border-radius: 12px; border-color: var(--line); }
</style>
"""

LOGO = """
<svg width="42" height="42" viewBox="0 0 64 64" aria-hidden="true">
  <g fill="none" stroke="#B8975A" stroke-width="2">
    <circle cx="32" cy="32" r="6"/><circle cx="32" cy="32" r="28" stroke-opacity=".35"/>
    <g stroke="#573B2D" stroke-width="1.8">
      <path d="M32 26 C27 18 27 10 32 5 C37 10 37 18 32 26Z"/>
      <path d="M32 38 C27 46 27 54 32 59 C37 54 37 46 32 38Z"/>
      <path d="M26 32 C18 27 10 27 5 32 C10 37 18 37 26 32Z"/>
      <path d="M38 32 C46 27 54 27 59 32 C54 37 46 37 38 32Z"/>
    </g>
    <g stroke="#82947B" stroke-width="1.5">
      <path d="M36 28 C40 21 45 18 50 14 C47 19 43 24 36 28Z"/>
      <path d="M28 28 C24 21 19 18 14 14 C17 19 21 24 28 28Z"/>
      <path d="M36 36 C40 43 45 46 50 50 C47 45 43 40 36 36Z"/>
      <path d="M28 36 C24 43 19 46 14 50 C17 45 21 40 28 36Z"/>
    </g>
  </g>
</svg>
"""

# ---------------------------------------------------------------------------
# Small helpers (formatting only)
# ---------------------------------------------------------------------------

ss = st.session_state


def e(x) -> str:
    return html.escape("" if x is None else str(x))


def fmt_time(t: str | None) -> str:
    if not t:
        return "—"
    return rules.fmt_time12(t)


def fmt_date(d: str | None, with_year: bool = True) -> str:
    if not d:
        return "—"
    return date.fromisoformat(d).strftime("%a, %b %-d, %Y" if with_year else "%a, %b %-d")


def fmt_ts(ts: str) -> str:
    dt = datetime.fromisoformat(ts.replace("Z", "+00:00")).astimezone(rules.TZ)
    return dt.strftime("%b %-d, %-I:%M %p")


def money(cents) -> str:
    return "—" if cents is None else rules.fmt_money(int(cents))


def to_cents(dollars) -> int | None:
    if dollars is None or (isinstance(dollars, float) and math.isnan(dollars)):
        return None
    return int(round(float(dollars) * 100))


def nn(v):
    """pandas NaN → None."""
    if v is None:
        return None
    try:
        if isinstance(v, float) and math.isnan(v):
            return None
    except TypeError:
        pass
    return v


def badge(status: str) -> str:
    return f'<span class="hf-badge st-{status}">{e(wf.STATUS_LABELS[status])}</span>'


def tags(row: dict) -> str:
    out = ""
    if row.get("is_demo"):
        out += '<span class="hf-tag tag-demo">Demo · synthetic</span>'
    src = row.get("extraction_source")
    if src == "ai":
        out += '<span class="hf-tag tag-ai">AI-extracted</span>'
    elif src == "manual":
        out += '<span class="hf-tag tag-manual">Manual entry</span>'
    return out


def header(title: str, subtitle: str) -> None:
    st.markdown(f'<div class="hf-header"><h1>{e(title)}</h1><p>{e(subtitle)}</p></div>'
                '<div class="hf-divider"></div>', unsafe_allow_html=True)


def kpi(col, label: str, value, hint: str = "", tone: str = "") -> None:
    col.markdown(f'<div class="hf-kpi tone-{tone}"><div class="label">{e(label)}</div>'
                 f'<div class="value">{e(value)}</div><div class="hint">{e(hint)}</div></div>',
                 unsafe_allow_html=True)


def rows_html(pairs) -> str:
    return "".join(f'<div class="hf-row"><span class="k">{e(k)}</span><span class="v">{e(v)}</span></div>'
                   for k, v in pairs)


# Flash messages survive one rerun so the result of an action is visible.
def flash(kind: str, msg: str) -> None:
    ss.setdefault("flash", []).append((kind, msg))


def show_flash() -> None:
    for kind, msg in ss.pop("flash", []):
        if kind == "blocked":
            st.markdown(f'<div class="hf-blocked"><b>Action blocked by a safety rule.</b> {e(msg)}'
                        f'<br><span style="font-size:.8rem">This attempt was recorded in the audit log.</span></div>',
                        unsafe_allow_html=True)
        elif kind == "success":
            st.markdown(f'<div class="hf-ok">{e(msg)}</div>', unsafe_allow_html=True)
        elif kind == "warning":
            st.markdown(f'<div class="hf-warn">{e(msg)}</div>', unsafe_allow_html=True)
        else:
            st.info(msg)


def act(fn, success: str | None = None):
    """Run a backend action; show guard blocks as friendly explanations."""
    try:
        out = fn()
    except wf.GuardError as err:
        flash("blocked", err.message)
        st.rerun()
    if success:
        flash("success", success)
    return out


def gemini_config() -> tuple[str | None, str | None]:
    """API key and model from environment variables or Streamlit secrets. Never displayed or logged."""
    key, model = os.environ.get("GEMINI_API_KEY"), os.environ.get("GEMINI_MODEL")
    try:
        if key is None:          # an env var that is set (even to "") takes priority over secrets
            key = st.secrets.get("GEMINI_API_KEY")
        model = model or st.secrets.get("GEMINI_MODEL")
    except Exception:  # no secrets file
        pass
    return key or None, model or None


def open_inquiry(iid: int) -> None:
    ss["nav"] = "Bookings & Calendar"
    ss["selected_id"] = iid


# ---------------------------------------------------------------------------
# Database connection (fresh connection per run; seeded once per process)
# ---------------------------------------------------------------------------

@st.cache_resource
def _bootstrap() -> bool:
    c = db.connect()
    seed_data.ensure_seeded(c)
    c.close()
    return True


st.markdown(CSS, unsafe_allow_html=True)
_bootstrap()
conn = db.connect()
db.init_db(conn)
settings = wf.get_settings(conn)
BUSINESS = settings.get("business_name") or "Henna by Shreya"

# ---------------------------------------------------------------------------
# Shared details form (used by New Inquiry and Edit details)
# ---------------------------------------------------------------------------

EVENT_KEYWORDS = [("shower", "Bridal shower"), ("wedding", "Wedding / bridal"), ("bridal", "Wedding / bridal"),
                  ("mehndi", "Wedding / bridal"), ("birthday", "Birthday party"), ("pop", "Pop-up"),
                  ("eid", "Festival (Eid, Diwali, Karva Chauth…)"), ("diwali", "Festival (Eid, Diwali, Karva Chauth…)"),
                  ("karva", "Festival (Eid, Diwali, Karva Chauth…)"), ("festival", "Festival (Eid, Diwali, Karva Chauth…)"),
                  ("appointment", "Individual appointment"), ("corporate", "Community / corporate event"),
                  ("community", "Community / corporate event"), ("party", "Private party")]


def match_event_type(value: str | None) -> str | None:
    """Map free text (e.g. from AI) onto a dropdown option; otherwise keep it as 'Other'."""
    if not value or value in EVENT_TYPES:
        return value
    low = value.lower()
    return next((opt for word, opt in EVENT_KEYWORDS if word in low), None)


def details_form(p: str, d: dict, review: dict | None = None) -> dict:
    """Render the inquiry fields with prefix `p`, prefilled from `d`. Returns field dict.
    Fields left empty stay None — nothing is filled in automatically. `review` maps
    field names to a note shown under that field (e.g. AI uncertainty)."""
    review = review or {}

    def k(n):
        return f"{p}_{n}"

    def flag(col, *fields):
        for f in fields:
            if f in review:
                col.markdown(f'<div class="hf-flag">⚠ {e(review[f])}</div>', unsafe_allow_html=True)

    st.markdown("##### Customer")
    c1, c2 = st.columns(2)
    name = c1.text_input("Customer name *", value=d.get("customer_name") or "", key=k("name"), max_chars=100)
    flag(c1, "customer_name")
    contact = c2.text_input("Phone Number / Contact Information *", value=d.get("contact") or "",
                            key=k("contact"), max_chars=150, placeholder="e.g. (469) 555-0123")
    flag(c2, "contact")

    st.markdown("##### Event")
    c1, c2 = st.columns(2)
    et_val = d.get("event_type")
    et_match = match_event_type(et_val)
    et_idx = EVENT_TYPES.index(et_match) if et_match in EVENT_TYPES else (EVENT_TYPES.index("Other") if et_val else None)
    et = c1.selectbox("Event type *", EVENT_TYPES, index=et_idx, placeholder="Choose…", key=k("etype"))
    if et == "Other":
        et = c1.text_input("Describe the event", value=et_val if et_val and not et_match else "",
                           key=k("etype_other"), max_chars=60) or None
    flag(c1, "event_type")
    location = c2.text_input("Location or city *", value=d.get("location") or "", key=k("loc"), max_chars=200)
    flag(c2, "location")

    c1, c2, c3 = st.columns(3)
    known_m, known_d = d.get("event_month"), d.get("event_day")
    month_day_only = not d.get("event_date") and bool(known_m) and bool(known_d)
    if month_day_only:
        # The customer gave a month and day but no year: keep them, and let the artist choose the year.
        this_year = rules.now_local().year
        years = [this_year, this_year + 1, this_year + 2]
        year = c1.selectbox(f"Event date * — {rules.month_day_label(known_m, known_d)}, year?", years, index=None,
                            placeholder="Select the year", key=k("year"),
                            help="The customer did not write a year, so HennaFlow does not assume one.")
        other = c1.date_input("…or pick a different date", value=None, format="MM/DD/YYYY", key=k("date"))
        ev_date = other
        if not other and year:
            if rules.valid_month_day(known_m, known_d, year):
                ev_date = date(year, int(known_m), int(known_d))
            else:
                c1.markdown(f'<div class="hf-flag">⚠ {e(rules.month_day_label(known_m, known_d))} does not exist '
                            f'in {year}.</div>', unsafe_allow_html=True)
        if not ev_date:
            flag(c1, "event_date")
    else:
        ev_date = c1.date_input("Event date *", value=rules.parse_date(d.get("event_date")), format="MM/DD/YYYY",
                                key=k("date"))
        if "event_date" in review:
            flag(c1, "event_date")
        elif d.get("event_date_as_written") and not d.get("event_date"):
            c1.caption(f"Customer wrote: “{d['event_date_as_written']}” — please confirm the exact date.")
    start = c2.time_input("Start time *", value=rules.parse_time(d.get("start_time")), step=900, key=k("start"),
                          format="12h")
    flag(c2, "start_time")
    length_modes = ["End time", "Duration", "Not specified"]
    default_mode = 0 if d.get("end_time") else (1 if d.get("duration_minutes") else 2)
    mode = c3.radio("Service length (optional)", length_modes, index=default_mode, horizontal=True, key=k("mode"),
                    help="Optional. Without it, only the start time can be checked against your calendar, and an "
                         "end time or duration is needed before final confirmation.")
    end, duration = None, None
    if mode == "End time":
        end = c3.time_input("End time", value=rules.parse_time(d.get("end_time")), step=900, key=k("end"), format="12h",
                            label_visibility="collapsed")
    elif mode == "Duration":
        hrs = (d.get("duration_minutes") or 0) / 60 or None
        h = c3.number_input("Duration (hours)", min_value=0.5, max_value=12.0, step=0.5, value=hrs, key=k("dur"),
                            label_visibility="collapsed", placeholder="Hours, e.g. 2")
        duration = int(round(h * 60)) if h else None
    flag(c3, "end_time", "duration_minutes")

    st.markdown("##### Henna design")
    c1, c2 = st.columns(2)
    method_label = c1.radio("Pricing method", ["Per side / design (default)", "Hourly"],
                            index=1 if d.get("preferred_pricing_method") == "hourly" else 0, horizontal=True,
                            key=k("method"))
    method = "hourly" if method_label == "Hourly" else "per_design"
    guests = c2.number_input("Guests getting henna / designs requested" + (" *" if method == "per_design" else ""),
                             min_value=1, max_value=500, step=1, value=d.get("guests_or_designs"), key=k("guests"),
                             placeholder="e.g. 15")
    flag(c2, "guests_or_designs")
    c1, c2 = st.columns(2)
    cx_val = (d.get("preferred_complexity") or "").capitalize()
    complexity = c1.selectbox("Customer's preferred style", COMPLEXITY,
                              index=COMPLEXITY.index(cx_val) if cx_val in COMPLEXITY else None,
                              placeholder="Not specified", key=k("cx"),
                              help="What the customer asked for. You choose the actual size and price per line when quoting.")
    budget = c2.number_input("Customer's budget ($, reference only)", min_value=0.0, step=5.0,
                             value=(d["customer_budget_cents"] / 100) if d.get("customer_budget_cents") is not None else None,
                             key=k("budget"), placeholder="Optional",
                             help="Shown next to the quote for reference. It never changes the price.")
    flag(c1, "preferred_complexity")
    flag(c2, "customer_budget_cents")
    inspiration = st.text_area("Design inspiration / reference description", value=d.get("inspiration_text") or "",
                               key=k("insp"), max_chars=1000, height=80)
    upload = st.file_uploader("Reference picture (optional, JPG/PNG, max 5 MB)", type=["png", "jpg", "jpeg"],
                              key=k("img"))
    special = st.text_area("Special requests", value=d.get("special_requests") or "", key=k("special"),
                           max_chars=1000, height=70)

    st.markdown("##### Logistics (your estimate)")
    c1, c2, c3 = st.columns([1, 1, 2])
    tm = d.get("travel_minutes") or 0
    t_unit = c2.selectbox("Unit", ["minutes", "hours"], index=1 if tm and tm % 60 == 0 and tm >= 60 else 0,
                          key=k("tunit"))
    t_val = c1.number_input("Travel time (one way)", min_value=0.0, max_value=360.0, step=5.0 if t_unit == "minutes" else 0.25,
                            value=float(tm / 60 if t_unit == "hours" else tm), key=k("travel"),
                            help="Used to reserve travel time before and after the event when checking conflicts.")
    travel = int(round(t_val * 60)) if t_unit == "hours" else int(round(t_val))
    c3.caption(f"Reserved before and after the event: **{travel} min** travel"
               f" + **{settings['prep_buffer_minutes']} min** prep buffer (setting).")
    notes = st.text_area("Additional notes", value=d.get("notes") or "", key=k("notes"), max_chars=2000, height=70)

    data = {
        "customer_name": name, "contact": contact, "event_type": et, "location": location,
        "event_date": ev_date.isoformat() if ev_date else None,
        # Keep a known month/day until a full date is chosen; then the full date is the source of truth.
        "event_month": None if ev_date else (int(known_m) if month_day_only else None),
        "event_day": None if ev_date else (int(known_d) if month_day_only else None),
        "start_time": start.strftime("%H:%M") if start else None,
        "guests_or_designs": int(guests) if guests else None,
        "preferred_complexity": complexity.lower() if complexity else None,
        "preferred_pricing_method": method,
        "customer_budget_cents": to_cents(budget),
        "inspiration_text": inspiration, "special_requests": special, "notes": notes,
        "travel_minutes": travel,
    }
    # End time and duration are alternatives. When an end time is given, the backend derives the
    # duration itself; when a duration is given, the end time is cleared so it gets re-derived.
    # "Not specified" clears both so nothing is assumed.
    if mode == "End time":
        data["end_time"] = end.strftime("%H:%M") if end else None
    else:
        data["end_time"] = None
        data["duration_minutes"] = duration
    if upload is not None:
        data["image"] = upload.getvalue()
        data["image_type"] = upload.type
    return data


SCHEDULE_WARNING = ("<b>Service length not specified.</b> HennaFlow can only check that the start time is free, so "
                    "full availability cannot be verified yet. Add an estimated end time or duration before final "
                    "confirmation{extra}.")


def schedule_warning(extra: str = "") -> None:
    st.markdown(f'<div class="hf-warn">{SCHEDULE_WARNING.format(extra=extra)}</div>', unsafe_allow_html=True)


def readiness_panel(data: dict) -> rules.ValidationResult:
    v = rules.validate_inquiry(data, rules.now_local())
    method = data.get("preferred_pricing_method") or "per_design"
    checks = []
    for f, label in REQUIRED_LABELS.items():
        if f == "guests_or_designs" and method != "per_design":
            continue
        if f in v.to_confirm:
            md = rules.month_day_label(data["event_month"], data["event_day"])
            checks.append(f'<div class="hf-check"><span style="color:#7A5F2E;font-weight:700">◐</span>&nbsp; '
                          f'{e(label)} — <i>{e(md)}, select the year</i></div>')
            continue
        ok = f not in v.missing
        checks.append(f'<div class="hf-check"><span class="{"yes" if ok else "no"}">{"✓" if ok else "○"}</span>'
                      f'&nbsp; {e(label)}{"" if ok else " — <i>missing</i>"}</div>')
    if v.schedule_known:
        checks.append('<div class="hf-check"><span class="yes">✓</span>&nbsp; Service length '
                      '<span style="color:#7D6B5D">(optional)</span></div>')
    else:
        checks.append('<div class="hf-check"><span style="color:#B9A794;font-weight:700">–</span>&nbsp; Service '
                      'length <span style="color:#7D6B5D">— not specified (optional)</span></div>')
    st.markdown('<div class="hf-card"><h4>Readiness check</h4>' + "".join(checks) + "</div>",
                unsafe_allow_html=True)
    if v.errors:
        st.markdown('<div class="hf-blocked"><b>Please fix:</b><br>' +
                    "<br>".join(f"• {e(REQUIRED_LABELS.get(f, f.replace('_', ' ').capitalize()))}: {e(m)}"
                                for f, m in v.errors) + "</div>", unsafe_allow_html=True)
    return v


# ---------------------------------------------------------------------------
# Quote display & builder
# ---------------------------------------------------------------------------

def quote_html(q: dict, title: str = "Quotation", budget_cents=None) -> str:
    pairs = []
    if q["pricing_method"] == "per_design":
        for l in q["lines"]:
            pairs.append((f"{l['sides']} side(s) · {rules.SIZE_LABELS[l['size']]} @ {money(l['unit_price_cents'])}",
                          money(l["line_total_cents"])))
    else:
        pairs.append((f"{q['duration_minutes'] / 60:g} hour(s) @ {money(q['hourly_rate_cents'])}/hr",
                      money(q["subtotal_cents"])))
    pairs.append(("Subtotal", money(q["subtotal_cents"])))
    pairs.append(("Travel fee", money(q["travel_fee_cents"]) if q["travel_fee_cents"] else "Waived / none"))
    if q["discount_cents"]:
        pairs.append((f"Discount — {q['discount_reason']}", "−" + money(q["discount_cents"])))
    body = rows_html(pairs) + f'<div class="hf-total"><span>Total</span><span>{money(q["total_cents"])}</span></div>'
    extra = ""
    if budget_cents is not None:
        extra = (f'<div style="font-size:.8rem;color:#7D6B5D;margin-top:.35rem">Customer budget (reference only): '
                 f'{money(budget_cents)}</div>')
    return f'<div class="hf-card"><h4>{e(title)}</h4>{body}{extra}</div>'


def quote_builder(inq: dict, prev: dict | None) -> None:
    iid = inq["id"]
    ver = ss.get(f"qver{iid}", 0)
    p = f"q{iid}_{ver}"
    prices = wf.starting_prices(conn)
    st.markdown("##### " + ("Modify quotation" if prev else "Prepare quotation"))
    st.caption("You choose sizes, rates, travel and any discount. HennaFlow only does the arithmetic "
               "and checks the rules.")
    default_method = (prev or {}).get("pricing_method") or inq.get("preferred_pricing_method") or "per_design"
    method_label = st.radio("Pricing method", ["Per side / design", "Hourly"],
                            index=1 if default_method == "hourly" else 0, horizontal=True, key=f"{p}_m")
    method = "hourly" if method_label == "Hourly" else "per_design"
    lines, rate_cents = None, None
    if method == "per_design":
        st.caption("Starting prices per side: " + " · ".join(
            f"{rules.SIZE_LABELS[s]} {money(prices[s])}+" for s in rules.SIZES)
            + ". Leave unit price blank to use the starting price.")
        if prev and prev["pricing_method"] == "per_design":
            rows = [{"Size": rules.SIZE_LABELS[l["size"]], "Sides": l["sides"],
                     "Unit price ($)": l["unit_price_cents"] / 100} for l in prev["lines"]]
        else:
            rows = [{"Size": None, "Sides": inq.get("guests_or_designs"), "Unit price ($)": None}]
        edited = st.data_editor(
            pd.DataFrame(rows, columns=["Size", "Sides", "Unit price ($)"]), num_rows="dynamic", key=f"{p}_lines",
            width="stretch", hide_index=True,
            column_config={
                "Size": st.column_config.SelectboxColumn(options=list(rules.SIZE_LABELS.values()), required=False),
                "Sides": st.column_config.NumberColumn(min_value=1, step=1, help="Palm or back of one hand = 1 side"),
                "Unit price ($)": st.column_config.NumberColumn(min_value=0.0, step=1.0, format="$%.2f"),
            })
        lines = []
        for r in edited.to_dict("records"):
            size_label, sides, unit = nn(r.get("Size")), nn(r.get("Sides")), nn(r.get("Unit price ($)"))
            if size_label is None and sides is None and unit is None:
                continue
            size = SIZE_BY_LABEL.get(size_label)
            if unit is None and size:
                unit_c = prices[size]
            else:
                unit_c = to_cents(unit)
            lines.append({"size": size, "sides": sides, "unit_price_cents": unit_c})
    else:
        v = rules.validate_inquiry(inq)
        hrs = (v.duration_minutes or inq.get("duration_minutes") or 0) / 60
        c1, c2 = st.columns(2)
        prev_rate = (prev or {}).get("hourly_rate_cents")
        rate = c1.number_input("Hourly rate ($) — no default", min_value=0.0, step=5.0,
                               value=prev_rate / 100 if prev_rate else None, key=f"{p}_rate", placeholder="e.g. 55")
        c2.markdown(f"<div style='padding-top:1.9rem'>Service time: <b>{hrs:g} hour(s)</b> (from event times)</div>",
                    unsafe_allow_html=True)
        rate_cents = to_cents(rate)

    c1, c2 = st.columns(2)
    travel = c1.number_input("Travel fee ($, optional)", min_value=0.0, step=5.0,
                             value=((prev or {}).get("travel_fee_cents") or 0) / 100, key=f"{p}_travel",
                             help=f"Your call, case by case. Estimated travel: {inq.get('travel_minutes') or 0} min each way.")
    discount = c2.number_input("Discount ($, optional)", min_value=0.0, step=5.0,
                               value=((prev or {}).get("discount_cents") or 0) / 100, key=f"{p}_disc")
    reason = st.text_input("Discount reason (required if discount > $0)",
                           value=(prev or {}).get("discount_reason") or "", key=f"{p}_dreason", max_chars=200)
    change_reason = ""
    if prev:
        change_reason = st.text_input("Reason for changing the quotation *", key=f"{p}_creason", max_chars=200,
                                      help="Required. Changing an approved quote resets approval and acceptance.")

    # Live preview using the same pure pricing function the backend uses.
    preview_ok = False
    try:
        duration = rules.validate_inquiry(inq).duration_minutes or inq.get("duration_minutes")
        q = rules.calculate_quote(method, prices, lines=lines, hourly_rate_cents=rate_cents,
                                  duration_minutes=duration, travel_fee_cents=to_cents(travel) or 0,
                                  discount_cents=to_cents(discount) or 0, discount_reason=reason)
        st.markdown(quote_html(q.as_dict(), "Preview", inq.get("customer_budget_cents")), unsafe_allow_html=True)
        preview_ok = True
    except rules.QuoteError as err:
        st.markdown('<div class="hf-warn"><b>Before saving:</b><br>' +
                    "<br>".join(f"• {e(x)}" for x in err.problems) + "</div>", unsafe_allow_html=True)

    label = f"Save quotation (version {(prev['version'] + 1) if prev else 1})"
    if st.button(label, type="primary" if preview_ok else "secondary", key=f"{p}_save"):
        act(lambda: wf.save_quote(conn, iid, pricing_method=method, lines=lines, hourly_rate_cents=rate_cents,
                                  travel_fee_cents=to_cents(travel) or 0, discount_cents=to_cents(discount) or 0,
                                  discount_reason=reason, change_reason=change_reason),
            "Quotation saved. Review it, then approve when you're happy.")
        ss[f"qver{iid}"] = ver + 1
        st.rerun()


# ---------------------------------------------------------------------------
# Sidebar
# ---------------------------------------------------------------------------

if "goto" in ss:
    ss["nav"] = ss.pop("goto")
ss.setdefault("nav", PAGES[0])

with st.sidebar:
    st.markdown(f'<div class="hf-brand">{LOGO}<div><div class="name">HennaFlow</div>'
                f'<div class="biz">{e(BUSINESS)}</div></div></div>'
                '<div class="hf-tagline">From inquiry to artistry, effortlessly.</div>', unsafe_allow_html=True)
    st.radio("Navigate", PAGES, key="nav", label_visibility="collapsed")
    st.markdown('<div class="hf-divider"></div>', unsafe_allow_html=True)
    on = wf.automation_enabled(conn)
    st.markdown(f'<div class="hf-card" style="padding:.7rem .9rem"><div style="font-size:.72rem;letter-spacing:.08em;'
                f'text-transform:uppercase;color:#7D6B5D">Automation</div><div style="font-weight:600;color:'
                f'{"#4F6147" if on else "#8A4630"}">{"● Running" if on else "● Stopped (kill switch)"}</div></div>',
                unsafe_allow_html=True)

SHIELD = ('<svg width="12" height="12" viewBox="0 0 24 24" aria-hidden="true" fill="none" stroke="#B8975A" '
          'stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M12 3l7 3v5c0 4.6-3 8.4-7 10'
          '-4-1.6-7-5.4-7-10V6l7-3z"/><path d="M9 12l2 2 4-4"/></svg>')

if not wf.automation_enabled(conn):
    st.markdown('<div class="hf-off"><b>Automation is turned OFF.</b> AI extraction, processing, quoting, approvals '
                'and confirmations are blocked. New inquiries can still be saved and nothing is lost. '
                'Turn it back on in Monitoring &amp; Controls.</div>', unsafe_allow_html=True)

show_flash()
page = ss["nav"]

# ---------------------------------------------------------------------------
# Page: Dashboard
# ---------------------------------------------------------------------------

def page_dashboard() -> None:
    header("Dashboard", "Your inquiries and bookings at a glance — every number is counted from the database.")
    m = wf.metrics(conn)
    s = m["by_status"]
    c = st.columns(4)
    kpi(c[0], "Total inquiries", m["total"], "All records", "henna")
    kpi(c[1], "Needs customer info", s[wf.INCOMPLETE], "Follow-up message ready", "gold")
    kpi(c[2], "Needs your review", s[wf.NEW] + s[wf.PENDING_ARTIST_REVIEW], "New or awaiting a quote/approval", "gold")
    kpi(c[3], "Awaiting customer", s[wf.PENDING_CUSTOMER_ACCEPTANCE], "Quote sent, no answer yet", "sage")
    st.write("")
    c = st.columns(4)
    kpi(c[0], "Ready to confirm", s[wf.ACCEPTED], "Customer accepted", "sage")
    kpi(c[1], "Confirmed bookings", s[wf.CONFIRMED], "Passed all final checks", "sage")
    kpi(c[2], "Open conflicts", s[wf.CONFLICT], f"{m['conflicts_detected']} conflict checks blocked so far", "terra")
    kpi(c[3], "Blocked actions", m["blocked_actions"], "Stopped by safety rules (all time)", "terra")

    demo, mine = m["demo_rows"], m["total"] - m["demo_rows"]
    st.markdown(f'<div style="margin:.9rem 0 .2rem 0;font-size:.85rem;color:#7D6B5D">Data source: '
                f'<span class="hf-tag tag-demo">{demo} synthetic demo</span>'
                f'<span class="hf-tag tag-real">{mine} entered by you</span></div>', unsafe_allow_html=True)
    st.write("")

    left, right = st.columns([3, 2], gap="large")
    with left:
        st.markdown("### Upcoming appointments")
        today = rules.now_local().date().isoformat()
        ups = wf.upcoming_bookings(conn, today)
        if not ups:
            st.markdown('<div class="hf-card">No confirmed bookings coming up.</div>', unsafe_allow_html=True)
        for b in ups:
            st.markdown(
                f'<div class="hf-card"><div style="display:flex;justify-content:space-between;gap:1rem;flex-wrap:wrap">'
                f'<div><div class="hf-serif" style="font-size:1.25rem;font-weight:700">{e(fmt_date(b["event_date"]))}</div>'
                f'<div>{e(fmt_time(b["start_time"]))} – {e(fmt_time(b["end_time"]))} · {e(b["location"])}</div>'
                f'<div style="color:#7D6B5D;font-size:.85rem">{e(b["customer_name"])} · {e(b["event_type"])}'
                f' · travel {e(b["travel_minutes"])} min each way</div></div>'
                f'<div style="text-align:right">{badge(b["status"])}<div class="hf-serif" style="font-size:1.4rem;'
                f'font-weight:700;margin-top:.3rem">{e(money(b["total_cents"]))}</div>{tags(b)}</div></div></div>',
                unsafe_allow_html=True)
    with right:
        st.markdown("### Needs attention")
        order = [wf.ACCEPTED, wf.CONFLICT, wf.NEW, wf.PENDING_ARTIST_REVIEW, wf.INCOMPLETE]
        items = [r for stt in order for r in wf.list_inquiries(conn, stt)]
        if not items:
            st.markdown('<div class="hf-card">All caught up.</div>', unsafe_allow_html=True)
        for r in items[:8]:
            c1, c2 = st.columns([4, 1])
            c1.markdown(f'<div style="padding:.35rem 0"><b>#{r["id"]} {e(r["customer_name"] or "Unnamed")}</b> '
                        f'{badge(r["status"])}<br><span style="font-size:.82rem;color:#7D6B5D">'
                        f'{e(r["event_type"] or "Event type unknown")} · {e(fmt_date(r["event_date"], False))}</span></div>',
                        unsafe_allow_html=True)
            c2.button("Open", key=f"dash_open_{r['id']}", on_click=open_inquiry, args=(r["id"],))


# ---------------------------------------------------------------------------
# Page: New Inquiry
# ---------------------------------------------------------------------------

def page_new_inquiry() -> None:
    header("New inquiry", "Paste a customer's message, complete the details, and HennaFlow checks what's missing "
                          "and whether you're free.")
    ver = ss.setdefault("form_ver", 0)
    p = f"ni{ver}"
    fill = ss.setdefault("ni_fill", 0)
    prefill, review = ss.get("ni_prefill", {}), ss.get("ni_review", {})
    api_key, model = gemini_config()
    left, right = st.columns([3, 2], gap="large")
    with left:
        st.markdown("#### 1 · Customer message")
        c1, _ = st.columns([1, 1])
        channel = c1.selectbox("Received via", CHANNELS, index=None, placeholder="Choose channel…", key=f"{p}_channel")
        raw = st.text_area("Paste the message exactly as received", key=f"{p}_raw", height=140,
                           max_chars=wf.MAX_RAW_MESSAGE,
                           placeholder="e.g. Hi! I'm looking for a henna artist for a birthday party…")
        c1, c2 = st.columns([1, 2])
        used = ss.get("ai_calls", 0)
        limit = int(settings["session_ai_limit"])
        clicked = c1.button("Extract with AI", disabled=not api_key, key=f"{p}_ai", width="stretch")
        if api_key:
            c2.markdown(f'<div style="font-size:.82rem;color:#7D6B5D;padding-top:.35rem">Google Gemini (free tier) '
                        f'suggests values from the message — one request per click, nothing is saved until you '
                        f'review it. Requests left this session: <b>{max(limit - used, 0)}</b>.</div>',
                        unsafe_allow_html=True)
        else:
            c2.markdown('<div style="font-size:.82rem;color:#7D6B5D;padding-top:.35rem">AI extraction is '
                        '<b>not configured</b> on this copy of HennaFlow (no API key). Enter the details below '
                        'manually — nothing is filled in automatically.</div>', unsafe_allow_html=True)
        if clicked:
            try:
                res = extraction.extract(conn, raw, session_calls=used, api_key=api_key, model=model)
            except wf.GuardError as err:
                flash("blocked", err.message)
                st.rerun()
            except extraction.ExtractionError as err:
                if err.category != "not_configured":
                    ss["ai_calls"] = used + 1
                flash("warning", f"{err.message} Please enter the details manually — nothing was filled in. "
                                 f"(Recorded in the monitoring log.)")
                st.rerun()
            ss["ai_calls"] = used + 1
            ss["ni_prefill"], ss["ni_review"] = res.fields, res.needs_review
            ss["ni_injection"], ss["ni_source"] = bool(res.injection_flags), "ai"
            ss["ni_fill"] = fill + 1
            flash("success", f"AI suggested {len(res.filled)} field(s). Review and edit everything below before "
                             f"saving{f' — {len(res.needs_review)} need your attention' if res.needs_review else ''}.")
            st.rerun()

        st.markdown("#### 2 · Details")
        if ss.get("ni_source") == "ai":
            st.markdown('<div class="hf-ai"><b>AI-suggested values.</b> These came from Google Gemini and are only '
                        'suggestions: check every field against the message and correct anything wrong. Fields marked '
                        '⚠ need your attention. Prices, availability and approvals are never decided by the AI.</div>',
                        unsafe_allow_html=True)
            if ss.get("ni_injection"):
                st.markdown('<div class="hf-warn"><b>Unusual instructions detected in this message</b> (for example '
                            'about prices, approval or status). They were treated as plain customer text and had no '
                            'effect. Your pricing rules and approval steps still apply.</div>', unsafe_allow_html=True)
        data = details_form(f"{p}_{fill}", prefill, review)
        data["channel"] = channel
        if prefill.get("event_date_as_written"):
            data["event_date_as_written"] = prefill["event_date_as_written"]
    with right:
        st.markdown("#### 3 · Check & save")
        v = readiness_panel(data)
        if v.to_confirm:
            st.markdown('<div class="hf-warn">Select the event <b>year</b> in the date field. No need to ask the '
                        'customer — the month and day are already known.</div>', unsafe_allow_html=True)
        if v.missing:
            st.markdown("**Draft follow-up message** (copy and send it yourself):")
            st.code(rules.draft_followup(data, v.missing, BUSINESS), language=None, wrap_lines=True)
        elif v.ok:
            st.markdown('<div class="hf-ok">All required details are present. Saving will check your calendar.</div>',
                        unsafe_allow_html=True)
        if not v.missing and not v.errors and not v.schedule_known and data.get("start_time"):
            schedule_warning(" — ideally before approving the quote, since changing details later resets approval")
        st.caption("Saving always works, even with missing details or automation off — the inquiry is kept and "
                   "marked for follow-up.")
        if st.button("Save inquiry & check availability", type="primary", width="stretch", key=f"{p}_save"):
            if not (raw or "").strip() and not any(data.get(f) for f in ("customer_name", "contact", "event_type")):
                flash("warning", "Paste the customer's message or enter at least a name, contact or event type.")
                st.rerun()
            source = ss.get("ni_source", "manual")
            iid = act(lambda: wf.create_inquiry(conn, data, raw_message=raw, source=source))
            if wf.automation_enabled(conn):
                res = act(lambda: wf.process_inquiry(conn, iid))
                msg = {wf.INCOMPLETE: f"Inquiry #{iid} saved. Some details are missing — the follow-up draft is ready.",
                       wf.CONFLICT: f"Inquiry #{iid} saved, but the requested time conflicts with your calendar.",
                       wf.PENDING_ARTIST_REVIEW: f"Inquiry #{iid} saved. Details are complete and you're free — "
                                                 f"prepare the quotation."}[res["status"]]
                if res["status"] == wf.PENDING_ARTIST_REVIEW and res.get("schedule_unverified"):
                    msg += " Service length is not specified, so only the start time was checked."
                flash("success" if res["status"] == wf.PENDING_ARTIST_REVIEW else "warning", msg)
            else:
                flash("warning", f"Inquiry #{iid} saved as New. Automation is off, so it will be checked once "
                                 f"automation is turned back on.")
            ss["form_ver"] = ver + 1
            for key in ("ni_prefill", "ni_review", "ni_injection", "ni_source", "ni_fill"):
                ss.pop(key, None)
            ss["selected_id"] = iid
            ss["goto"] = "Bookings & Calendar"
            st.rerun()


# ---------------------------------------------------------------------------
# Page: Bookings & Calendar
# ---------------------------------------------------------------------------

def stepper(inq: dict, has_quote: bool) -> str:
    steps = ["Received", "Details complete", "Quote prepared", "Artist approved", "Customer accepted", "Confirmed"]
    status = inq["status"]
    pos = {wf.NEW: 0, wf.INCOMPLETE: 1, wf.CONFLICT: 1, wf.PENDING_ARTIST_REVIEW: 2 if has_quote else 2,
           wf.PENDING_CUSTOMER_ACCEPTANCE: 4, wf.ACCEPTED: 5, wf.CONFIRMED: 6, wf.DECLINED: -1}[status]
    if status == wf.PENDING_ARTIST_REVIEW and has_quote:
        pos = 3
    out = []
    for i, s in enumerate(steps):
        cls = "done" if i < pos else ("current" if i == pos else "")
        if status in (wf.INCOMPLETE, wf.CONFLICT) and i == 1:
            cls, s = "alert", ("Info missing" if status == wf.INCOMPLETE else "Time conflict")
        out.append(f'<div class="hf-step {cls}">{e(s)}</div>')
    if status == wf.DECLINED:
        out = ['<div class="hf-step alert">Declined</div>']
    return '<div class="hf-steps">' + "".join(out) + "</div>"


def conflict_box(conflicts, title: str, warn: bool = False) -> None:
    if not conflicts:
        return
    cls = "hf-warn" if warn else "hf-blocked"
    st.markdown(f'<div class="{cls}"><b>{e(title)}</b><br>' + "<br>".join(f"• {e(c.describe())}" for c in conflicts)
                + "</div>", unsafe_allow_html=True)


def decline_ui(iid: int, by_customer_option: bool = True) -> None:
    with st.expander("Decline this request"):
        by = "artist"
        if by_customer_option:
            by = st.radio("Declined by", ["artist", "customer"], horizontal=True, key=f"decl_by_{iid}",
                          format_func=lambda x: "Me (artist)" if x == "artist" else "Customer")
        reason = st.text_input("Reason *", key=f"decl_reason_{iid}", max_chars=200)
        if st.button("Decline", key=f"decl_btn_{iid}"):
            act(lambda: wf.decline(conn, iid, reason, by), f"Inquiry #{iid} declined.")
            st.rerun()


def inquiry_detail(iid: int) -> None:
    inq = wf.get_inquiry(conn, iid)
    status = inq["status"]
    quote = wf.latest_quote(conn, iid)

    st.markdown(f'<div style="display:flex;align-items:center;gap:.6rem;flex-wrap:wrap;margin-top:.6rem">'
                f'<span class="hf-serif" style="font-size:1.7rem;font-weight:700">#{iid} · '
                f'{e(inq["customer_name"] or "Unnamed customer")}</span>{badge(status)}{tags(inq)}</div>',
                unsafe_allow_html=True)
    st.markdown(stepper(inq, quote is not None), unsafe_allow_html=True)

    left, right = st.columns([2, 3], gap="large")
    with left:
        end = inq["end_time"] or (f"{inq['duration_minutes']} min" if inq["duration_minutes"] else None)
        pairs = [("Phone Number / Contact Information", inq["contact"] or "—"), ("Channel", inq["channel"] or "—"),
                 ("Event", inq["event_type"] or "—"),
                 ("Date", fmt_date(inq["event_date"]) if inq["event_date"] else (
                     f"{rules.month_day_label(inq['event_month'], inq['event_day'])} (year to confirm)"
                     if inq["event_month"] and inq["event_day"] else "—")),
                 ("Time", f"{fmt_time(inq['start_time'])} – "
                          f"{fmt_time(inq['end_time']) if inq['end_time'] else (end or 'length not specified')}"),
                 ("Location", inq["location"] or "—"), ("Guests / designs", inq["guests_or_designs"] or "—"),
                 ("Preferred style", (inq["preferred_complexity"] or "—").capitalize()),
                 ("Pricing preference", "Hourly" if inq["preferred_pricing_method"] == "hourly" else "Per side / design"),
                 ("Customer budget", money(inq["customer_budget_cents"]) + " (reference only)"
                  if inq["customer_budget_cents"] is not None else "—"),
                 ("Travel (one way)", f"{inq['travel_minutes']} min"),
                 ("Prep buffer", f"{settings['prep_buffer_minutes']} min")]
        st.markdown('<div class="hf-card"><h4>Event details</h4>' + rows_html(pairs) + "</div>", unsafe_allow_html=True)
        for label, key in (("Design inspiration", "inspiration_text"), ("Special requests", "special_requests"),
                           ("Notes", "notes")):
            if inq[key]:
                st.markdown(f'<div class="hf-card"><h4>{label}</h4>{e(inq[key])}</div>', unsafe_allow_html=True)
        if inq["image"]:
            st.image(inq["image"], caption="Reference picture", width="stretch")
        if inq["raw_message"]:
            with st.expander("Original customer message (untrusted input — stored as-is)"):
                st.text(inq["raw_message"])
        if status not in wf.TERMINAL:
            with st.expander("Edit details"):
                st.caption("Saving changes re-checks everything. If the quote was already approved or accepted, "
                           "those approvals are cancelled and must be redone.")
                ev = ss.get(f"edver{iid}", 0)
                data = details_form(f"ed{iid}_{ev}", inq)
                if st.button("Save changes & re-check", key=f"ed_save_{iid}_{ev}", type="primary"):
                    changed = act(lambda: wf.update_inquiry(conn, iid, data))
                    ss[f"edver{iid}"] = ev + 1
                    if changed and wf.automation_enabled(conn):
                        act(lambda: wf.process_inquiry(conn, iid))
                        flash("success", "Changes saved and re-checked.")
                    elif changed:
                        flash("warning", "Changes saved. Automation is off, so re-checking waits until it's back on.")
                    else:
                        flash("info", "No changes to save.")
                    st.rerun()

    with right:
        if status == wf.NEW:
            st.markdown('<div class="hf-card"><h4>Not yet checked</h4>This inquiry was saved but not processed '
                        '(for example, while automation was off).</div>', unsafe_allow_html=True)
            if st.button("Check details & availability", type="primary", key=f"proc_{iid}"):
                act(lambda: wf.process_inquiry(conn, iid), "Checked.")
                st.rerun()
            decline_ui(iid)

        elif status == wf.INCOMPLETE:
            v = rules.validate_inquiry(inq)
            if v.to_confirm:
                st.markdown('<div class="hf-warn"><b>Waiting on you.</b> Select the year for '
                            f'{e(rules.month_day_label(inq["event_month"], inq["event_day"]))} in '
                            '<b>Edit details</b> — the customer does not need to be asked.</div>',
                            unsafe_allow_html=True)
            if v.missing or v.errors:
                st.markdown('<div class="hf-warn"><b>Waiting on the customer.</b> Missing: ' +
                            e(", ".join(REQUIRED_LABELS.get(f, f) for f in v.missing) or "—") +
                            ("<br>" + "<br>".join(f"• {e(m)}" for _, m in v.errors) if v.errors else "") + "</div>",
                            unsafe_allow_html=True)
            if v.missing:
                st.markdown("**Draft follow-up message** — copy and send it yourself:")
                st.code(rules.draft_followup(inq, v.missing, BUSINESS), language=None, wrap_lines=True)
            st.caption("When the customer replies, use **Edit details** to add the information — it is re-checked "
                       "automatically.")
            if st.button("Re-check now", key=f"recheck_{iid}"):
                act(lambda: wf.process_inquiry(conn, iid))
                st.rerun()
            decline_ui(iid)

        elif status == wf.CONFLICT:
            blocking, warnings = wf.check_availability(conn, inq) if inq["end_time"] else ([], [])
            if blocking:
                conflict_box(blocking, "This time is not available:")
            else:
                st.markdown('<div class="hf-ok">The earlier conflict no longer applies. Re-check to continue.</div>',
                            unsafe_allow_html=True)
            st.caption("Options: agree a different time with the customer and use Edit details, or decline.")
            if st.button("Re-check availability", key=f"recheck_c_{iid}"):
                act(lambda: wf.process_inquiry(conn, iid))
                st.rerun()
            decline_ui(iid)

        elif status == wf.PENDING_ARTIST_REVIEW:
            _, warnings = wf.check_availability(conn, inq)
            conflict_box(warnings, "Heads-up: overlaps a quote that is approved but not yet confirmed.", warn=True)
            if not inq["end_time"]:
                schedule_warning(" — add it now in <b>Edit details</b>: changing details after approval resets the "
                                 "approval and the customer's acceptance")
            if quote:
                st.markdown(quote_html(quote, f"Quotation · version {quote['version']}",
                                       inq["customer_budget_cents"]), unsafe_allow_html=True)
                st.markdown("**Your decision**")
                if st.button("Approve quotation", type="primary", key=f"approve_{iid}"):
                    act(lambda: wf.approve_quote(conn, iid),
                        "Quotation approved. Send the draft message to the customer, then record their answer.")
                    st.rerun()
                with st.expander("Modify quotation"):
                    quote_builder(inq, quote)
            else:
                quote_builder(inq, None)
            decline_ui(iid)

        elif status in (wf.PENDING_CUSTOMER_ACCEPTANCE, wf.ACCEPTED):
            _, warnings = wf.check_availability(conn, inq)
            conflict_box(warnings, "Heads-up: overlaps another approved quote that is not yet confirmed.", warn=True)
            if not inq["end_time"]:
                schedule_warning(". Confirmation will be blocked until then; adding it in <b>Edit details</b> resets "
                                 "the approval and the customer's acceptance, which must then be redone")
            st.markdown(quote_html(quote, f"Approved quotation · version {quote['version']}",
                                   inq["customer_budget_cents"]), unsafe_allow_html=True)
            if status == wf.PENDING_CUSTOMER_ACCEPTANCE:
                st.markdown("**Draft quote message** — copy and send it yourself:")
                st.code(rules.draft_quote_message(inq, quote, BUSINESS), language=None, wrap_lines=True)
                st.markdown("**Customer's answer** (simulated — you record what they told you)")
                if st.button("Customer accepted this quotation", type="primary", key=f"accept_{iid}"):
                    act(lambda: wf.record_customer_acceptance(conn, iid),
                        "Acceptance recorded. Final confirmation will re-check everything.")
                    st.rerun()
            else:
                st.markdown('<div class="hf-card"><h4>Ready for final confirmation</h4>'
                            'Confirming re-checks, in one step: automation is on · artist approval and customer '
                            'acceptance match these exact details and price · required details are complete · '
                            'your calendar is still free (including travel and prep).</div>', unsafe_allow_html=True)
                if st.button("Confirm booking", type="primary", key=f"confirm_{iid}"):
                    act(lambda: wf.confirm_booking(conn, iid), f"Booking #{iid} confirmed and added to your calendar.")
                    st.rerun()
            with st.expander("Modify quotation (resets approval and acceptance)"):
                quote_builder(inq, quote)
            decline_ui(iid)

        elif status == wf.CONFIRMED:
            st.markdown('<div class="hf-ok"><b>Confirmed booking.</b> It now blocks this time (plus travel and prep) '
                        'on your calendar.</div>', unsafe_allow_html=True)
            if quote:
                st.markdown(quote_html(quote, f"Final quotation · version {quote['version']}"), unsafe_allow_html=True)

        elif status == wf.DECLINED:
            reason = next((json.loads(h["detail"]) for h in reversed(wf.history(conn, iid))
                           if h["event_type"] == "DECLINED"), {})
            st.markdown(f'<div class="hf-card"><h4>Declined</h4>By: {e(reason.get("by", "—"))}<br>'
                        f'Reason: {e(reason.get("reason", "—"))}</div>', unsafe_allow_html=True)

        hist = wf.quote_history(conn, iid)
        if len(hist) > 1:
            with st.expander(f"Quotation history ({len(hist)} versions)"):
                st.dataframe(pd.DataFrame([{
                    "Version": q["version"], "Method": "Hourly" if q["pricing_method"] == "hourly" else "Per side",
                    "Subtotal": money(q["subtotal_cents"]), "Travel": money(q["travel_fee_cents"]),
                    "Discount": money(q["discount_cents"]), "Total": money(q["total_cents"]),
                    "Change reason": q["change_reason"] or "—"} for q in hist]), hide_index=True, width="stretch")

        with st.expander("Status history & audit trail", expanded=False):
            items = []
            for h in wf.history(conn, iid):
                d = json.loads(h["detail"] or "{}")
                why = d.get("reason") or d.get("note") or d.get("change_reason") or ""
                if h["event_type"] == "STATUS_CHANGED":
                    why = f"{wf.STATUS_LABELS.get(d.get('from'), d.get('from'))} → {wf.STATUS_LABELS.get(d.get('to'), d.get('to'))}" \
                          + (f" ({d.get('note')})" if d.get("note") else "")
                if h["event_type"] == "VALIDATION_FAILED" and d.get("missing"):
                    why = "Missing: " + ", ".join(REQUIRED_LABELS.get(f, f) for f in d["missing"])
                if h["event_type"] == "CONFLICT_DETECTED":
                    why = " ".join(d.get("conflicts", []))
                cls = "blocked" if h["outcome"] == "blocked" else ("good" if h["event_type"] in
                                                                   ("BOOKING_CONFIRMED", "ARTIST_APPROVED",
                                                                    "CUSTOMER_ACCEPTED", "VALIDATION_PASSED") else "")
                label = EVENT_LABELS.get(h["event_type"], h["event_type"].replace("BLOCKED_", "Blocked: ")
                                         .replace("_", " ").capitalize())
                items.append(f'<div class="item {cls}"><div class="when">{e(fmt_ts(h["ts"]))} · {e(h["actor"])}</div>'
                             f'<div>{e(label)}</div><div class="why">{e(why)}</div></div>')
            st.markdown('<div class="hf-tl">' + "".join(items) + "</div>", unsafe_allow_html=True)


def bookings_tab() -> None:
    c1, c2 = st.columns([1, 2])
    status = c1.selectbox("Status", [None, *wf.STATUS_LABELS], index=0,
                          format_func=lambda s: "All statuses" if s is None else wf.STATUS_LABELS[s], key="flt_status")
    search = c2.text_input("Search name, phone/contact, location or event", key="flt_search", max_chars=100)
    rows = wf.list_inquiries(conn, status, search)
    if not rows:
        st.markdown('<div class="hf-card">No inquiries match these filters.</div>', unsafe_allow_html=True)
    else:
        table = pd.DataFrame([{
            "#": r["id"], "Status": wf.STATUS_LABELS[r["status"]], "Customer": r["customer_name"] or "—",
            "Event": r["event_type"] or "—", "Date": fmt_date(r["event_date"], False),
            "Time": f"{fmt_time(r['start_time'])}–{fmt_time(r['end_time'])}" if r["start_time"] else "—",
            "Location": r["location"] or "—", "Source": "AI" if r["extraction_source"] == "ai" else "Manual",
            "Data": "Demo" if r["is_demo"] else "Yours"} for r in rows])
        st.dataframe(table, hide_index=True, width="stretch", height=min(38 * (len(rows) + 1) + 4, 330))

    ids = [r["id"] for r in rows]
    sel = ss.get("selected_id")
    if sel is not None and sel not in ids:
        try:
            wf.get_inquiry(conn, sel)
            ids = [sel, *ids]
        except wf.GuardError:
            sel = None
    if not ids:
        return
    names = {r["id"]: r for r in wf.list_inquiries(conn)}
    idx = ids.index(sel) if sel in ids else 0
    choice = st.selectbox("Open inquiry", ids, index=idx, key=f"open_sel_{sel}",
                          format_func=lambda i: f"#{i} · {names[i]['customer_name'] or 'Unnamed'} · "
                                                f"{wf.STATUS_LABELS[names[i]['status']]}")
    ss["selected_id"] = choice
    st.markdown('<div class="hf-divider"></div>', unsafe_allow_html=True)
    inquiry_detail(choice)


def calendar_tab() -> None:
    today = rules.now_local().date()
    offset = ss.setdefault("cal_week", 0)
    monday = today - timedelta(days=today.weekday()) + timedelta(weeks=offset)
    sunday = monday + timedelta(days=6)
    c1, c2, c3, c4 = st.columns([1, 1, 1, 3])
    if c1.button("← Previous", key="cal_prev"):
        ss["cal_week"] = offset - 1
        st.rerun()
    if c2.button("This week", key="cal_now"):
        ss["cal_week"] = 0
        st.rerun()
    if c3.button("Next →", key="cal_next"):
        ss["cal_week"] = offset + 1
        st.rerun()
    c4.markdown(f'<div class="hf-serif" style="font-size:1.35rem;font-weight:700;text-align:right">'
                f'{monday.strftime("%b %-d")} – {sunday.strftime("%b %-d, %Y")}</div>', unsafe_allow_html=True)
    st.markdown('<div class="hf-legend"><span><i style="background:#E3EADF;border-left:3px solid #4F6147"></i>'
                'Confirmed (blocks time)</span><span><i style="background:#FBF5E8;border-left:3px dashed #B8975A"></i>'
                'Approved/accepted, not confirmed (warning only)</span><span><i style="background:#EFE6DA;'
                'border-left:3px solid #A8927D"></i>Your blocked time</span></div>', unsafe_allow_html=True)
    items = wf.calendar_items(conn, monday.isoformat(), sunday.isoformat())
    cols = st.columns(7, gap="small")
    for i in range(7):
        d = monday + timedelta(days=i)
        evs = [x for x in items if x["date"] == d.isoformat()]
        body = ""
        for x in evs:
            sub = ""
            if x["kind"] != "block":
                sub = (f'<div class="s">Busy {e(fmt_time(x["busy_start"]))}–{e(fmt_time(x["busy_end"]))} '
                       f'(travel {x["travel"]} + prep {x["prep"]} min)</div>')
            demo = " · demo" if x["is_demo"] else ""
            body += (f'<div class="hf-ev ev-{x["kind"]}"><div class="t">{e(fmt_time(x["start"]))}–{e(fmt_time(x["end"]))}'
                     f'</div><div>{e(x["title"])}{demo}</div>{sub}</div>')
        free = '<div style="font-size:.75rem;color:#B9A794">Free</div>'
        today_cls = "today" if d == today else ""
        cols[i].markdown(f'<div class="hf-day {today_cls}"><div class="dname">{d.strftime("%a")}</div>'
                         f'<div class="dnum">{d.day}</div>{body or free}</div>', unsafe_allow_html=True)

    st.write("")
    left, right = st.columns(2, gap="large")
    with left:
        st.markdown("#### Block unavailable time")
        st.caption("Classes, work, personal commitments — blocked time prevents conflicting confirmations.")
        with st.form("block_form", clear_on_submit=True):
            c1, c2, c3 = st.columns(3)
            bd = c1.date_input("Date", value=today, min_value=today, format="MM/DD/YYYY")
            bs = c2.time_input("From", value=time(9, 0), step=900, format="12h")
            be = c3.time_input("To", value=time(12, 0), step=900, format="12h")
            c1, c2 = st.columns(2)
            kind = c1.selectbox("Type", ["Class", "Work", "Personal", "Other"])
            note = c2.text_input("Note (optional)", max_chars=40)
            if st.form_submit_button("Block this time", type="primary"):
                label = f"{kind}{' — ' + note if note.strip() else ''}"
                act(lambda: wf.add_block(conn, bd.isoformat(), bs.strftime("%H:%M"), be.strftime("%H:%M"), label),
                    f"Blocked {fmt_date(bd.isoformat())}, {fmt_time(bs.strftime('%H:%M'))}–{fmt_time(be.strftime('%H:%M'))}.")
                st.rerun()
    with right:
        st.markdown("#### Upcoming blocked time")
        blocks = wf.list_blocks(conn, today.isoformat())
        if not blocks:
            st.caption("No blocked time.")
        for b in blocks:
            c1, c2 = st.columns([4, 1])
            demo = '<span class="hf-tag tag-demo">Demo</span>' if b["is_demo"] else ""
            c1.markdown(f'<div style="padding:.3rem 0">{e(fmt_date(b["block_date"], False))} · '
                        f'{e(fmt_time(b["start_time"]))}–{e(fmt_time(b["end_time"]))} · <b>{e(b["label"])}</b>{demo}</div>',
                        unsafe_allow_html=True)
            if c2.button("Remove", key=f"rm_block_{b['id']}"):
                act(lambda bid=b["id"]: wf.remove_block(conn, bid), "Block removed.")
                st.rerun()


def page_bookings() -> None:
    header("Bookings & calendar", "Review inquiries, prepare quotes, record decisions and manage your availability.")
    t1, t2 = st.tabs(["Inquiries & bookings", "Calendar & availability"])
    with t1:
        bookings_tab()
    with t2:
        calendar_tab()


# ---------------------------------------------------------------------------
# Page: Monitoring & Controls
# ---------------------------------------------------------------------------

def page_controls() -> None:
    header("Monitoring & controls", "The emergency off switch, safety records and your business settings.")
    on = wf.automation_enabled(conn)
    st.markdown(
        f'<div class="hf-card" style="border-left:5px solid {"#4F6147" if on else "#B56C50"}">'
        f'<h4>Emergency off switch — automation is {"ON" if on else "OFF"}</h4>'
        f'<b>When OFF:</b> AI extraction, processing, quoting, approvals, acceptance and confirmations are blocked '
        f'inside the backend (not just hidden). Every attempt is logged. <b>Still works:</b> saving new inquiries, '
        f'editing details, declining and blocking time — so nothing is lost. Takes effect on the very next action.</div>',
        unsafe_allow_html=True)
    c1, c2 = st.columns([3, 1])
    reason = c1.text_input("Reason (required, recorded in the audit log)", key="ks_reason", max_chars=200)
    c2.write("")
    c2.write("")
    if on:
        if c2.button("Turn automation OFF", type="primary", width="stretch", key="ks_off"):
            act(lambda: wf.set_automation(conn, False, reason), "Automation turned OFF.")
            st.rerun()
    else:
        if c2.button("Turn automation ON", type="primary", width="stretch", key="ks_on"):
            act(lambda: wf.set_automation(conn, True, reason), "Automation turned back ON.")
            st.rerun()

    m = wf.metrics(conn)
    st.write("")
    c = st.columns(5)
    kpi(c[0], "Blocked actions", m["blocked_actions"], "Stopped by safety rules", "terra")
    kpi(c[1], "Validation failures", m["validation_failures"], "Missing/invalid info found", "gold")
    kpi(c[2], "Conflicts caught", m["conflicts_detected"], "At check or confirmation", "terra")
    kpi(c[3], "AI failures", m["model_failures"], "Fell back to manual entry", "gold")
    key_ok, model_name = gemini_config()
    kpi(c[4], "AI calls today", f"{wf.ai_usage_today(conn)}/{settings['daily_ai_limit']}",
        f"Gemini {'configured · ' + (model_name or extraction.DEFAULT_MODEL) if key_ok else 'not configured'}", "sage")

    st.write("")
    st.markdown("### Audit log")
    filters = {"Everything": (None, None), "Blocked actions": ("blocked", None),
               "Validation failures": (None, "VALIDATION_FAILED"), "AI extractions": (None, "AI_EXTRACTION"),
               "AI failures": (None, "MODEL_FAILURE"),
               "Settings & automation": (None, "SETTING_CHANGED"), "Kill switch": (None, "AUTOMATION_"),
               "Status changes": (None, "STATUS_CHANGED")}
    choice = st.segmented_control("Show", list(filters), default="Everything", key="audit_filter") or "Everything"
    outcome, prefix = filters[choice]
    entries = wf.audit_entries(conn, outcome, prefix, limit=300)
    if not entries:
        st.caption("Nothing recorded for this filter yet.")
    else:
        def explain(h):
            d = json.loads(h["detail"] or "{}")
            if h["event_type"] == "STATUS_CHANGED":
                return f"{d.get('from')} → {d.get('to')}" + (f" ({d['note']})" if d.get("note") else "")
            if "old" in d:
                return f"{d.get('key')}: {d.get('old')} → {d.get('new')} · reason: {d.get('reason')}"
            if d.get("missing"):
                return "Missing: " + ", ".join(d["missing"])
            if d.get("conflicts"):
                return " ".join(d["conflicts"])
            if d.get("problems"):
                return " ".join(d["problems"])
            if h["event_type"] == "MODEL_FAILURE":
                return f"Fell back to manual entry · cause: {d.get('category')} · model: {d.get('model')}"
            if h["event_type"] == "AI_EXTRACTION_OK":
                txt = f"Filled {len(d.get('fields_filled', []))} field(s)"
                if d.get("needs_review"):
                    txt += " · flagged for review: " + ", ".join(d["needs_review"])
                if d.get("injection_suspected"):
                    txt += " · instruction-like text detected (ignored)"
                return txt + f" · {d.get('latency_ms')} ms"
            return d.get("reason") or d.get("note") or ""
        st.dataframe(pd.DataFrame([{
            "When": fmt_ts(h["ts"]), "Event": EVENT_LABELS.get(h["event_type"], h["event_type"]),
            "Inquiry": f"#{h['inquiry_id']}" if h["inquiry_id"] else "—", "By": h["actor"],
            "Outcome": h["outcome"], "Explanation": explain(h)} for h in entries]),
            hide_index=True, width="stretch", height=360,
            column_config={"Explanation": st.column_config.TextColumn(width="large")})

    st.write("")
    left, right = st.columns([3, 2], gap="large")
    with left:
        st.markdown("### Settings")
        st.caption("Only you can change these here. The AI has no access to settings. Every change needs a reason "
                   "and is logged with the old and new value.")
        with st.form("settings_form"):
            st.markdown("**Starting price per side** (the minimum for each size)")
            c = st.columns(4)
            new = {}
            for col, size in zip(c, rules.SIZES):
                new[f"price_{size}_cents"] = to_cents(col.number_input(
                    rules.SIZE_LABELS[size] + " ($)", min_value=0.0, step=1.0,
                    value=int(settings[f"price_{size}_cents"]) / 100))
            c = st.columns(3)
            new["prep_buffer_minutes"] = c[0].number_input("Prep buffer (min)", min_value=0, max_value=240, step=5,
                                                           value=int(settings["prep_buffer_minutes"]),
                                                           help="Added before and after every booking, on top of travel.")
            new["daily_ai_limit"] = c[1].number_input("AI calls per day (whole app)", min_value=0, max_value=1000,
                                                      value=int(settings["daily_ai_limit"]))
            new["session_ai_limit"] = c[2].number_input("AI calls per visitor session", min_value=0, max_value=100,
                                                        value=int(settings["session_ai_limit"]))
            new["business_name"] = st.text_input("Business name (used to sign messages)",
                                                 value=settings["business_name"], max_chars=80)
            reason_s = st.text_input("Reason for this change *", max_chars=200)
            if st.form_submit_button("Save settings", type="primary"):
                changed = {k: v for k, v in new.items() if str(v if k == "business_name" else int(v)) != settings[k]}
                if not changed:
                    flash("info", "No settings were changed.")
                else:
                    for k, v in changed.items():
                        act(lambda k=k, v=v: wf.set_setting(conn, k, v, reason_s))
                    flash("success", f"Saved {len(changed)} setting(s): " + ", ".join(changed))
                st.rerun()
    with right:
        st.markdown("### Demonstration data")
        st.caption("Resets the app to its synthetic demo state — useful before a class demonstration.")
        with st.expander("Reset demonstration data"):
            st.markdown('<div class="hf-warn">This permanently deletes <b>every</b> inquiry, booking, block, '
                        'audit entry and setting change, then reloads the synthetic demo records. '
                        'It cannot be undone.</div>', unsafe_allow_html=True)
            ok1 = st.checkbox("I understand that all current records will be deleted.", key="rs_ack")
            typed = st.text_input('Type RESET to confirm', key="rs_typed", max_chars=10)
            why = st.text_input("Reason *", key="rs_reason", max_chars=200)
            ready = ok1 and typed.strip() == "RESET" and bool(why.strip())
            if st.button("Reset demo data", disabled=not ready, key="rs_btn"):
                act(lambda: seed_data.reset_demo(conn, why), "Demo data reset to the synthetic starting state.")
                for k in ("selected_id", "rs_ack", "rs_typed", "rs_reason"):
                    ss.pop(k, None)
                st.rerun()


# ---------------------------------------------------------------------------
# Router
# ---------------------------------------------------------------------------

{"Dashboard": page_dashboard, "New Inquiry": page_new_inquiry, "Bookings & Calendar": page_bookings,
 "Monitoring & Controls": page_controls}[page]()
st.markdown(f'<div class="hf-footer" role="note">{SHIELD}<b>Academic Demonstration Mode</b> — Private artist '
            'workspace prototype. This demo uses synthetic customer data and simulated approvals for academic '
            f'evaluation.<div class="brand">HennaFlow · {e(BUSINESS)}</div></div>', unsafe_allow_html=True)
