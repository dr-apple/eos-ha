"""Pure tests for the wizard-to-EOS mapping."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from custom_components.eos_ha.eos_config import build_config_writes  # noqa: E402

BASE_DATA = {
    "latitude": 52.52,
    "longitude": 13.405,
    "planes": [{"peakpower": 5.0, "tilt": 30, "azimuth": 180, "inverter_paco": 5000}],
    "battery": {"capacity_wh": 10000, "max_charge_w": 4000, "max_discharge_w": 4500, "min_soc": 10, "max_soc": 95},
    "inverter_ac_charge_w": 3000,
    "price_source": "energycharts",
    "fixed_price_eur_kwh": 0.30,
    "feed_in_eur_kwh": 0.08,
    "annual_consumption_kwh": 3500,
}


def _as_dict(writes):
    return dict(writes)


def test_battery_and_inverter_are_linked():
    w = _as_dict(build_config_writes(BASE_DATA))
    battery = w["devices/batteries"]["battery1"]
    assert battery["capacity_wh"] == 10000
    assert battery["max_charge_power_w"] == 4000
    assert battery["min_soc_percentage"] == 10
    assert battery["max_soc_percentage"] == 95
    inverter = w["devices/inverters"]["inverter1"]
    assert inverter["battery_id"] == "battery1"
    assert inverter["max_power_wh"] == 5000
    assert inverter["max_ac_charge_power_w"] == 3000


def test_no_battery_leaves_inverter_unlinked():
    data = {**BASE_DATA, "battery": None}
    w = _as_dict(build_config_writes(data))
    assert w["devices/batteries"] == {}
    assert "battery_id" not in w["devices/inverters"]["inverter1"]


def test_several_planes_sum_inverter_power_and_keep_order():
    data = {
        **BASE_DATA,
        "planes": [
            {"peakpower": 5.0, "tilt": 30, "azimuth": 180, "inverter_paco": 5000},
            {"peakpower": 2.0, "tilt": 20, "azimuth": 90, "inverter_paco": 2000},
        ],
    }
    w = _as_dict(build_config_writes(data))
    assert [p["surface_azimuth"] for p in w["pvforecast/planes"]] == [180.0, 90.0]
    assert w["devices/inverters"]["inverter1"]["max_power_wh"] == 7000


def test_price_sources_select_the_right_provider():
    w = _as_dict(build_config_writes({**BASE_DATA, "price_source": "energycharts"}))
    assert w["elecprice/provider"] == "ElecPriceEnergyCharts"
    assert w["elecprice/energycharts/bidding_zone"] == "DE-LU"

    w = _as_dict(build_config_writes({**BASE_DATA, "price_source": "akkudoktor"}))
    assert w["elecprice/provider"] == "ElecPriceAkkudoktor"

    w = _as_dict(build_config_writes({**BASE_DATA, "price_source": "fixed"}))
    assert w["elecprice/provider"] == "ElecPriceFixed"
    windows = w["elecprice/elecpricefixed/elecprice_marketprice_amt_kwh"]["windows"]
    assert windows == [{"start_time": "00:00", "duration": "24 hours", "value": 0.30}]


def test_feed_in_and_load_values():
    w = _as_dict(build_config_writes(BASE_DATA))
    assert w["feedintariff/provider"] == "FeedInTariffFixed"
    assert w["feedintariff/feedintarifffixed/feed_in_tariff_amt_kwh"]["windows"][0]["value"] == 0.08
    assert w["load/loadakkudoktor/loadakkudoktor_year_energy_kwh"] == 3500.0
    assert w["general/latitude"] == 52.52


def test_wear_cost_is_written_to_eos_battery():
    from custom_components.eos_ha.const import CONF_BATTERY, CONF_LATITUDE, CONF_LONGITUDE, CONF_PLANES, CONF_PRICE_SOURCE, CONF_FEED_IN_EUR_KWH, CONF_ANNUAL_CONSUMPTION_KWH, CONF_INVERTER_AC_CHARGE_W, CONF_WEAR_COST
    from custom_components.eos_ha.eos_config import build_config_writes

    data = {
        CONF_LATITUDE: 49.8, CONF_LONGITUDE: 8.6,
        CONF_PLANES: [{"peakpower": 5, "tilt": 30, "azimuth": 180, "inverter_paco": 5000}],
        CONF_BATTERY: {"capacity_wh": 10000, "max_charge_w": 5000, "max_discharge_w": 5000,
                       "min_soc": 10, "max_soc": 100, CONF_WEAR_COST: 0.04},
        CONF_PRICE_SOURCE: "akkudoktor", CONF_FEED_IN_EUR_KWH: 0.0,
        CONF_ANNUAL_CONSUMPTION_KWH: 5000, CONF_INVERTER_AC_CHARGE_W: 3000,
    }
    batteries = dict(build_config_writes(data))["devices/batteries"]["battery1"]
    assert batteries["levelized_cost_of_storage_amt_kwh"] == 0.04
