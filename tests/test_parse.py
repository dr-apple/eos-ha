"""Tests for the pure EOS payload helpers, using a real EOS 0.4.0rc5 capture."""

import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "custom_components" / "eos_ha"))

from parse import actuator_states, parse_time, series_rows  # noqa: E402

FIXTURES = Path(__file__).parent / "fixtures"
PLAN = json.loads((FIXTURES / "eos_plan.json").read_text())
SOLUTION = json.loads((FIXTURES / "eos_solution.json").read_text())


def test_parse_time_handles_offset_and_garbage():
    assert parse_time("2026-12-10T15:00:00+01:00").utcoffset() == timedelta(hours=1)
    assert parse_time(None) is None
    assert parse_time("not a date") is None


def test_actuator_states_picks_current_and_next():
    now = parse_time("2026-12-10T16:30:00+01:00")
    states = actuator_states(PLAN, now)

    assert set(states) == {"battery1"}
    current = states["battery1"]["current"]
    nxt = states["battery1"]["next"]
    assert current["execution_time"] == "2026-12-10T16:00:00+01:00"
    assert current["operation_mode_id"] == "FORCED_CHARGE"
    assert nxt["execution_time"] == "2026-12-10T17:00:00+01:00"
    assert nxt["operation_mode_id"] == "SELF_CONSUMPTION"


def test_actuator_states_before_first_instruction_has_no_current():
    now = parse_time("2026-12-10T10:00:00+01:00")
    states = actuator_states(PLAN, now)
    assert states["battery1"]["current"] is None
    assert states["battery1"]["next"]["execution_time"] == "2026-12-10T15:00:00+01:00"


def test_actuator_states_without_plan_is_empty():
    assert actuator_states(None, datetime.now(timezone.utc)) == {}


def test_series_rows_merge_prediction_and_solution():
    rows = series_rows(SOLUTION)
    assert len(rows) == 24  # EOS horizon is 24 h
    first = rows[0]
    assert first["time"] == "2026-12-10T15:00:00+01:00"
    assert first["pv_wh"] == 2121.3
    assert first["load_wh"] == 1280.560819463566
    assert first["grid_import_wh"] == 983.713003410901
    assert first["price_kwh"] == 0.2
    assert first["feed_in_kwh"] == 0.08
    assert first["soc_percent"] == 0.0


def test_series_rows_are_sorted_and_empty_safe():
    rows = series_rows(SOLUTION)
    times = [r["time"] for r in rows]
    assert times == sorted(times)
    assert series_rows(None) == []
    assert series_rows({}) == []
