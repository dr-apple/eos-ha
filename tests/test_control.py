"""Tests for the optional device control (pure logic, no Home Assistant needed)."""

from datetime import datetime

from custom_components.eos_ha.control import active_mode, decide_actions, parse_mode_map

PLAN = {
    "instructions": [
        {"actuator_id": "battery1", "execution_time": "2026-12-10T17:00:00+01:00",
         "operation_mode_id": "NON_EXPORT"},
        {"actuator_id": "battery1", "execution_time": "2026-12-11T00:00:00+01:00",
         "operation_mode_id": "FORCED_CHARGE"},
        {"actuator_id": "battery1", "execution_time": "2026-12-11T02:00:00+01:00",
         "operation_mode_id": "NON_EXPORT"},
    ]
}
NOW_NIGHT = datetime.fromisoformat("2026-12-11T01:00:00+01:00")
NOW_EVENING = datetime.fromisoformat("2026-12-10T18:00:00+01:00")

ON = {
    "control_enabled": True,
    "control_mode_select": "select.batteries_betriebsmodus",
    "control_mode_map": "NON_EXPORT=maximise_self_consumption\nFORCED_CHARGE=forcible_charge",
    "control_stop_button": "button.batterien_zwangsladung_stoppen",
    "control_stop_after_forced": True,
}


def test_parse_mode_map_ignores_blank_and_broken_lines():
    text = "NON_EXPORT=maximise_self_consumption\n\nbroken line\n=nothing\nFORCED_CHARGE= \n"
    assert parse_mode_map(text) == {"NON_EXPORT": "maximise_self_consumption"}


def test_parse_mode_map_empty():
    assert parse_mode_map(None) == {}
    assert parse_mode_map("") == {}


def test_active_mode_picks_latest_started_instruction():
    assert active_mode(PLAN, NOW_NIGHT) == "FORCED_CHARGE"
    assert active_mode(PLAN, NOW_EVENING) == "NON_EXPORT"
    assert active_mode(None, NOW_EVENING) is None


def test_nothing_happens_when_control_is_off():
    assert decide_actions("FORCED_CHARGE", "NON_EXPORT", {**ON, "control_enabled": False}, "x") == []


def test_mode_select_only_when_option_differs():
    acts = decide_actions("FORCED_CHARGE", "NON_EXPORT", ON, "maximise_self_consumption")
    assert acts == [("select", "select_option",
                     {"entity_id": "select.batteries_betriebsmodus", "option": "forcible_charge"})]
    assert decide_actions("FORCED_CHARGE", "NON_EXPORT", ON, "forcible_charge") == []


def test_unmapped_mode_is_skipped():
    opts = {**ON, "control_mode_map": "NON_EXPORT=maximise_self_consumption"}
    assert decide_actions("FORCED_CHARGE", None, opts, "maximise_self_consumption") == []


def test_stop_button_only_when_leaving_forced_charge():
    acts = decide_actions("NON_EXPORT", "FORCED_CHARGE", ON, "maximise_self_consumption")
    assert ("button", "press", {"entity_id": "button.batterien_zwangsladung_stoppen"}) in acts
    acts = decide_actions("FORCED_CHARGE", "FORCED_CHARGE", ON, "forcible_charge")
    assert all(a[0] != "button" for a in acts)


def test_stop_button_respects_its_own_switch():
    opts = {**ON, "control_stop_after_forced": False}
    acts = decide_actions("NON_EXPORT", "FORCED_CHARGE", opts, "maximise_self_consumption")
    assert all(a[0] != "button" for a in acts)


def test_each_feature_works_alone():
    only_select = {"control_enabled": True, "control_mode_select": "select.x",
                   "control_mode_map": "NON_EXPORT=a"}
    assert decide_actions("NON_EXPORT", None, only_select, "b") == [
        ("select", "select_option", {"entity_id": "select.x", "option": "a"})]
    only_button = {"control_enabled": True, "control_stop_button": "button.y",
                   "control_stop_after_forced": True}
    assert decide_actions("NON_EXPORT", "FORCED_CHARGE", only_button, None) == [
        ("button", "press", {"entity_id": "button.y"})]


FORCED_PLAN = {
    "instructions": [
        {"actuator_id": "battery1", "execution_time": "2026-12-11T00:00:00+01:00",
         "operation_mode_id": "FORCED_CHARGE", "operation_mode_factor": 0.3},
        {"actuator_id": "battery1", "execution_time": "2026-12-11T01:00:00+01:00",
         "operation_mode_id": "NON_EXPORT", "operation_mode_factor": 1.0},
    ]
}
NOW_00 = datetime.fromisoformat("2026-12-11T00:10:00+01:00")
NOW_01 = datetime.fromisoformat("2026-12-11T01:05:00+01:00")
FORCED_ON = {"control_enabled": True, "control_forced_enabled": True,
             "control_forced_device": "dev123"}


def test_forced_request_uses_factor_and_time_to_next_instruction():
    from custom_components.eos_ha.control import forced_request

    req = forced_request(FORCED_PLAN, NOW_00, 5000)
    assert req["power_w"] == 1500
    assert req["minutes"] == 50


def test_forced_request_none_without_forced_mode_or_power():
    from custom_components.eos_ha.control import forced_request

    assert forced_request(FORCED_PLAN, NOW_01, 5000) is None
    assert forced_request(FORCED_PLAN, NOW_00, None) is None


def test_forced_start_once_per_slot_then_stop_when_leaving():
    from custom_components.eos_ha.control import decide_forced_actions

    acts, key = decide_forced_actions(FORCED_PLAN, NOW_00, None, None, FORCED_ON, 5000)
    assert acts == [("huawei_solar", "forcible_charge",
                     {"device_id": "dev123", "duration": 50, "power": "1500"})]
    # same slot again: nothing new
    acts2, key2 = decide_forced_actions(FORCED_PLAN, NOW_00, "FORCED_CHARGE", key, FORCED_ON, 5000)
    assert acts2 == []
    # plan leaves forced charge: stop once
    acts3, key3 = decide_forced_actions(FORCED_PLAN, NOW_01, "FORCED_CHARGE", key2, FORCED_ON, 5000)
    assert acts3 == [("huawei_solar", "stop_forcible_charge", {"device_id": "dev123"})]
    assert key3 is None


def test_forced_off_without_switch_or_device():
    from custom_components.eos_ha.control import decide_forced_actions

    off = {**FORCED_ON, "control_forced_enabled": False}
    assert decide_forced_actions(FORCED_PLAN, NOW_00, None, None, off, 5000) == ([], None)
    nodev = {"control_forced_enabled": True}
    assert decide_forced_actions(FORCED_PLAN, NOW_00, None, None, nodev, 5000) == ([], None)
