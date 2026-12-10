"""Tests for the panel settings: validation and reading."""

import pytest

from custom_components.eos_ha.settings import read_settings, validate_settings

GOOD = {
    "planes": [{"peakpower": 5, "tilt": 30, "azimuth": 180, "inverter_paco": 5000}],
    "battery": {"capacity_wh": 10000, "max_charge_w": 5000, "max_discharge_w": 5000,
                "min_soc": 10, "max_soc": 100, "wear_cost_eur_kwh": 0.1},
    "inverter_ac_charge_w": 3000,
    "price_source": "fixed",
    "fixed_price_eur_kwh": 0.3,
    "feed_in_eur_kwh": 0.08,
    "annual_consumption_kwh": 5000,
}


def test_valid_payload_is_cleaned():
    out = validate_settings(GOOD)
    assert out["planes"][0]["peakpower"] == 5.0
    assert out["battery"]["wear_cost_eur_kwh"] == 0.1
    assert out["fixed_price_eur_kwh"] == 0.3


def test_battery_optional():
    out = validate_settings({**GOOD, "battery": None})
    assert out["battery"] is None


def test_rejects_bad_soc_order():
    bad = {**GOOD, "battery": {**GOOD["battery"], "min_soc": 90, "max_soc": 20}}
    with pytest.raises(ValueError, match="Mindest-SoC"):
        validate_settings(bad)


def test_rejects_out_of_range_and_missing_planes():
    with pytest.raises(ValueError, match="Neigung"):
        validate_settings({**GOOD, "planes": [{**GOOD["planes"][0], "tilt": 120}]})
    with pytest.raises(ValueError, match="PV-Fläche"):
        validate_settings({**GOOD, "planes": []})


def test_read_settings_roundtrip_keys():
    data = {"planes": GOOD["planes"], "battery": {"capacity_wh": 10000}, "price_source": "fixed"}
    shown = read_settings(data)
    assert shown["planes"][0]["tilt"] == 30
    assert shown["battery"]["capacity_wh"] == 10000
