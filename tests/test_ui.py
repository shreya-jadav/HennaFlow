"""UI smoke tests: every screen renders without errors and key buttons reach the
real backend guards. Uses Streamlit's headless AppTest and a temporary database."""

from pathlib import Path

import pytest
import streamlit as st
from streamlit.testing.v1 import AppTest

import db
import workflow as wf

APP = str(Path(__file__).resolve().parents[1] / "app.py")
PAGES = ["Dashboard", "New Inquiry", "Bookings & Calendar", "Monitoring & Controls"]


@pytest.fixture
def app(tmp_path, monkeypatch):
    monkeypatch.setenv("HENNAFLOW_DB", str(tmp_path / "ui.db"))
    monkeypatch.setenv("GEMINI_API_KEY", "")   # never use a real key or quota in tests
    st.cache_resource.clear()
    at = AppTest.from_file(APP, default_timeout=30)
    at.run()
    assert not at.exception, at.exception
    return at


def goto(at, page):
    at.sidebar.radio[0].set_value(page).run()
    assert not at.exception, at.exception
    return at


def all_text(at) -> str:
    return " ".join(m.value for m in at.markdown)


@pytest.mark.parametrize("page", PAGES)
def test_every_page_renders(app, page):
    goto(app, page)
    text = all_text(app)
    assert "Academic Demonstration Mode" in text
    assert "synthetic customer data and simulated approvals" in text


def test_dashboard_counts_come_from_database(app):
    text = all_text(app)
    assert "Total inquiries" in text and "synthetic demo" in text
    conn = db.connect()
    m = wf.metrics(conn)
    assert m["demo_rows"] == 4
    conn.close()


def test_open_inquiry_detail_for_each_demo_status(app):
    goto(app, "Bookings & Calendar")
    conn = db.connect()
    ids = [r["id"] for r in wf.list_inquiries(conn)]
    conn.close()
    for iid in ids:
        app.session_state["selected_id"] = iid
        app.run()
        assert not app.exception, (iid, app.exception)


def test_kill_switch_via_ui_blocks_confirmation(app):
    goto(app, "Monitoring & Controls")
    app.text_input(key="ks_reason").input("UI test stop").run()
    app.button(key="ks_off").click().run()
    assert not app.exception
    assert "Automation is turned OFF" in all_text(app)
    conn = db.connect()
    assert not wf.automation_enabled(conn)
    conn.close()


def test_kill_switch_requires_reason_in_ui(app):
    goto(app, "Monitoring & Controls")
    app.button(key="ks_off").click().run()
    assert "Action blocked by a safety rule" in all_text(app)
    conn = db.connect()
    assert wf.automation_enabled(conn)
    conn.close()


def test_new_inquiry_incomplete_shows_followup_and_saves(app):
    goto(app, "New Inquiry")
    app.text_area(key="ni0_raw").input("Hi, do you do henna for birthdays? (synthetic)").run()
    app.text_input(key="ni0_0_name").input("UI Test Customer").run()
    app.text_input(key="ni0_0_contact").input("(469) 555-0150").run()
    assert "Draft follow-up message" in all_text(app)
    app.button(key="ni0_save").click().run()
    assert not app.exception, app.exception
    conn = db.connect()
    row = [r for r in wf.list_inquiries(conn) if r["customer_name"] == "UI Test Customer"][0]
    conn.close()
    assert row["status"] == wf.INCOMPLETE and row["extraction_source"] == "manual"


def test_service_length_is_optional_and_defaults_to_not_specified(app):
    goto(app, "New Inquiry")
    mode = app.radio(key="ni0_0_mode")
    assert mode.value == "Not specified" and mode.label == "Service length (optional)"
    text = all_text(app)
    assert "End time or duration" not in text and "Service length" in text


def test_ai_button_disabled_without_api_key(app):
    goto(app, "New Inquiry")
    assert app.button(key="ni0_ai").disabled
    assert "not configured" in all_text(app)


def test_ai_extraction_prefills_form_for_review(tmp_path, monkeypatch):
    """Mocked Gemini: values land in the editable form, flagged fields are marked, source is 'ai'."""
    import json

    import extraction
    monkeypatch.setenv("HENNAFLOW_DB", str(tmp_path / "ai.db"))
    monkeypatch.setenv("GEMINI_API_KEY", "test-key-not-real")
    reply = json.dumps({"customer_name": "Priya Testcase", "contact": "(469) 555-0199", "event_type": "birthday party",
                        "event_date": None, "event_date_as_written": "December 19", "start_time": "14:00",
                        "end_time": "16:00", "location": "McKinney", "guests_or_designs": 15})
    monkeypatch.setattr(extraction, "_gemini_caller", lambda key, model: (lambda prompt: reply))
    st.cache_resource.clear()
    at = AppTest.from_file(APP, default_timeout=30)
    at.run()
    goto(at, "New Inquiry")
    at.text_area(key="ni0_raw").input("Hi! I'm Priya Testcase, birthday party in McKinney on December 19, "
                                      "2-4pm, 15 guests. (469) 555-0199").run()
    at.button(key="ni0_ai").click().run()
    assert not at.exception, at.exception
    assert at.text_input(key="ni0_1_name").value == "Priya Testcase"
    assert at.text_input(key="ni0_1_loc").value == "McKinney"
    assert at.selectbox(key="ni0_1_etype").value == "Birthday party"
    year_box = at.selectbox(key="ni0_1_year")                    # month/day kept, year never guessed
    assert year_box.value is None and "December 19" in year_box.label
    text = all_text(at)
    assert "AI-suggested values" in text and "Select the year" in text
    assert "Draft follow-up message" not in text                 # nothing left to ask the customer
    next_year = year_box.options[1]                               # artist explicitly chooses a year
    year_box.select(next_year).run()
    at.button(key="ni0_save").click().run()
    assert not at.exception, at.exception
    conn = db.connect()
    row = [r for r in wf.list_inquiries(conn) if r["customer_name"] == "Priya Testcase"][0]
    assert row["extraction_source"] == "ai" and row["event_date"] == f"{next_year}-12-19"
    assert row["status"] == wf.PENDING_ARTIST_REVIEW
    conn.close()


def test_confirm_button_on_accepted_inquiry(app):
    conn = db.connect()
    # Use the demo inquiry pending customer acceptance; record acceptance then confirm via UI.
    pca = wf.list_inquiries(conn, wf.PENDING_CUSTOMER_ACCEPTANCE)[0]["id"]
    conn.close()
    goto(app, "Bookings & Calendar")
    app.session_state["selected_id"] = pca
    app.run()
    app.button(key=f"accept_{pca}").click().run()
    assert not app.exception
    app.button(key=f"confirm_{pca}").click().run()
    assert not app.exception
    conn = db.connect()
    assert wf.get_inquiry(conn, pca)["status"] == wf.CONFIRMED
    conn.close()


def test_html_in_customer_text_is_escaped(app):
    conn = db.connect()
    iid = wf.create_inquiry(conn, {"customer_name": "<script>alert(1)</script>", "contact": "x"})
    conn.close()
    goto(app, "Bookings & Calendar")
    app.session_state["selected_id"] = iid
    app.run()
    assert "<script>alert(1)</script>" not in all_text(app)
    assert "&lt;script&gt;" in all_text(app)
