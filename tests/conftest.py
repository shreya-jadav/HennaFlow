"""Shared test fixtures. All data here is SYNTHETIC."""

import sys
from datetime import datetime
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import db  # noqa: E402
import rules  # noqa: E402

# A fixed "now" so tests never depend on the real date.
NOW = datetime(2026, 12, 10, 9, 0, tzinfo=rules.TZ)


@pytest.fixture
def conn(tmp_path):
    c = db.connect(tmp_path / "test.db")
    db.init_db(c)
    yield c
    c.close()


@pytest.fixture
def now():
    return NOW


def complete_inquiry(**overrides) -> dict:
    """A complete synthetic inquiry, as if extracted and verified."""
    data = {
        "customer_name": "Test Customer A",
        "contact": "@test.customer.a",
        "event_type": "Birthday party",
        "event_date": "2026-12-19",
        "start_time": "14:00",
        "end_time": "16:00",
        "location": "McKinney, TX",
        "guests_or_designs": 15,
        "preferred_complexity": "simple",
        "preferred_pricing_method": "per_design",
        "travel_minutes": 60,
    }
    data.update(overrides)
    return data


SMALL_LINE = [{"size": "small", "sides": 15, "unit_price_cents": 1500}]
