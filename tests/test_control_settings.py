"""Tests for the control settings cleaned before they are stored."""

import pytest

from custom_components.eos_ha.views import _clean_control


def test_clean_control_keeps_booleans_and_text():
    out = _clean_control({
        "control_enabled": 1,
        "control_mode_select": " select.batteries_betriebsmodus ",
        "control_mode_map": "NON_EXPORT=maximise_self_consumption",
        "control_mode_auto": False,
        "control_forced_enabled": False,
        "control_forced_auto": False,
    })
    assert out["control_enabled"] is True
    assert out["control_mode_select"] == "select.batteries_betriebsmodus"
    assert out["control_mode_auto"] is False
    assert out["control_forced_device"] is None


def test_clean_control_rejects_bad_mapping_line():
    with pytest.raises(ValueError, match="MODUS=Option"):
        _clean_control({"control_enabled": True, "control_mode_map": "NON_EXPORT maximise"})


def test_clean_control_rejects_enabled_without_anything_set():
    with pytest.raises(ValueError, match="nichts ist eingerichtet"):
        _clean_control({"control_enabled": True, "control_mode_map": "", "control_forced_enabled": False})
