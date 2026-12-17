"""Tests for the Tesla planning settings and the EOS config they produce."""

from datetime import datetime
from zoneinfo import ZoneInfo

import pytest

from custom_components.eos_ha.ev import build_ev_config, clean_ev, next_departure

BERLIN = ZoneInfo("Europe/Berlin")
GOOD = {
    "ev_enabled": True, "ev_capacity_kwh": 60, "ev_mode": "target_departure", "ev_target_soc": 80,
    "ev_departure": "07:00", "ev_source": "pv",
    "ev_soc_entity": "sensor.snow_battery", "ev_limit_entity": "number.snow_charge_limit",
}


def test_next_departure_rolls_to_tomorrow_when_passed():
    evening = datetime(2026, 12, 10, 20, 0, tzinfo=BERLIN)
    assert next_departure(evening, "07:00").day == 11
    morning = datetime(2026, 12, 10, 5, 0, tzinfo=BERLIN)
    assert next_departure(morning, "07:00").day == 10


def test_target_departure_sets_min_soc_and_deadline():
    cfg = build_ev_config(clean_ev(GOOD), datetime(2026, 12, 10, 20, 0, tzinfo=BERLIN), 42)
    assert cfg["min_soc_percentage"] == 80
    assert cfg["min_soc_deadline_datetime"].startswith("2026-12-11T07:00")
    assert cfg["capacity_wh"] == 60000
    assert cfg["initial_soc_percentage"] == 42


def test_target_only_has_no_deadline_and_departure_only_is_full():
    now = datetime(2026, 12, 10, 20, 0, tzinfo=BERLIN)
    only = build_ev_config(clean_ev({**GOOD, "ev_mode": "target_only"}), now, 30)
    assert only["min_soc_deadline_datetime"] is None
    dep = build_ev_config(clean_ev({**GOOD, "ev_mode": "departure_only"}), now, 30)
    assert dep["min_soc_percentage"] == 100
    assert dep["min_soc_deadline_datetime"] is not None


@pytest.mark.parametrize(
    "change, message",
    [
        ({"ev_capacity_kwh": 5}, "Akkugröße"),
        ({"ev_target_soc": 120}, "Ziel-Ladestand"),
        ({"ev_departure": "25:00"}, "Abfahrtszeit"),
        ({"ev_mode": "bogus"}, "Ziel-Modus"),
        ({"ev_soc_entity": "switch.x"}, "ev_soc_entity"),
    ],
)
def test_bad_values_are_rejected(change, message):
    with pytest.raises(ValueError, match=message):
        clean_ev({**GOOD, **change})


def test_ev_limit_target_follows_mode():
    from custom_components.eos_ha.ev import ev_limit_target

    assert ev_limit_target({"ev_mode": "target_departure", "ev_target_soc": 80}) == 80
    assert ev_limit_target({"ev_mode": "target_only", "ev_target_soc": 70}) == 70
    assert ev_limit_target({"ev_mode": "departure_only", "ev_target_soc": 70}) == 100


def test_decide_ev_limit_only_when_needed():
    from custom_components.eos_ha.ev import decide_ev_limit

    opts = {**GOOD, "ev_limit_auto": False}
    calls = decide_ev_limit(opts, "60")
    assert calls == [("number", "set_value", {"entity_id": "number.snow_charge_limit", "value": 80})]
    assert decide_ev_limit(opts, "80") == []
    assert decide_ev_limit(opts, None) == [("number", "set_value", {"entity_id": "number.snow_charge_limit", "value": 80})]
    assert decide_ev_limit({**opts, "ev_enabled": False}, "60") == []


def test_clean_ev_keeps_limit_auto_flag():
    assert clean_ev({**GOOD, "ev_limit_auto": True})["ev_limit_auto"] is True
    assert clean_ev(GOOD)["ev_limit_auto"] is False
