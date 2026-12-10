"""Map the setup wizard answers to EOS configuration writes.

Pure functions, no Home Assistant imports. Every path and value shape here was
checked against EOS 0.4.0rc5 (PUT /v1/config/<path>).
"""

from __future__ import annotations

from typing import Any

from .const import (
    CONF_ANNUAL_CONSUMPTION_KWH,
    CONF_BATTERY,
    CONF_FEED_IN_EUR_KWH,
    CONF_FIXED_PRICE_EUR_KWH,
    CONF_INVERTER_AC_CHARGE_W,
    CONF_LATITUDE,
    CONF_LONGITUDE,
    CONF_PLANES,
    CONF_PRICE_SOURCE,
    CONF_PV_SOURCE,
    CONF_WEAR_COST,
    PRICE_ENERGYCHARTS,
    PRICE_FIXED,
    PRICE_HA_TARIFF,
    PV_SOLCAST,
)


def _windows(value: float) -> dict[str, Any]:
    """One value for the whole day, in the window format EOS expects."""
    return {"windows": [{"start_time": "00:00", "duration": "24 hours", "value": value}]}


def plane_list(planes: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Convert wizard PV planes to EOS plane settings."""
    return [
        {
            "peakpower": float(p["peakpower"]),
            "surface_tilt": float(p["tilt"]),
            "surface_azimuth": float(p["azimuth"]),
            "inverter_paco": int(p["inverter_paco"]),
        }
        for p in planes
    ]


def build_config_writes(data: dict[str, Any]) -> list[tuple[str, Any]]:
    """Return the ordered (path, value) pairs to PUT to EOS for these answers."""
    planes = data.get(CONF_PLANES) or []
    battery = data.get(CONF_BATTERY)
    inverter_max_w = sum(int(p["inverter_paco"]) for p in planes)

    pv_provider = "PVForecastImport" if data.get(CONF_PV_SOURCE) == PV_SOLCAST else "PVForecastAkkudoktor"
    writes: list[tuple[str, Any]] = [
        ("general/latitude", float(data[CONF_LATITUDE])),
        ("general/longitude", float(data[CONF_LONGITUDE])),
        ("pvforecast/provider", pv_provider),
        ("pvforecast/planes", plane_list(planes)),
    ]

    if battery:
        batteries = {
            "battery1": {
                "device_id": "battery1",
                "capacity_wh": int(battery["capacity_wh"]),
                "charging_efficiency": 0.95,
                "discharging_efficiency": 0.95,
                "max_charge_power_w": int(battery["max_charge_w"]),
                "max_discharge_power_w": int(battery["max_discharge_w"]),
                "initial_soc_percentage": 50,
                "min_soc_percentage": int(battery["min_soc"]),
                "max_soc_percentage": int(battery["max_soc"]),
                **(
                    {"levelized_cost_of_storage_amt_kwh": float(battery[CONF_WEAR_COST])}
                    if CONF_WEAR_COST in battery
                    else {}
                ),
            }
        }
    else:
        batteries = {}

    inverter: dict[str, Any] = {
        "device_id": "inverter1",
        "max_power_wh": inverter_max_w,
        "max_ac_charge_power_w": int(data[CONF_INVERTER_AC_CHARGE_W]),
    }
    if battery:
        inverter["battery_id"] = "battery1"

    writes.append(("devices/batteries", batteries))
    writes.append(("devices/inverters", {"inverter1": inverter}))

    source = data.get(CONF_PRICE_SOURCE)
    if source == PRICE_HA_TARIFF:
        # Hourly values are pushed by the sync in __init__/sync.py, not here.
        writes.append(("elecprice/provider", "ElecPriceImport"))
    elif source == PRICE_FIXED:
        writes.append(("elecprice/provider", "ElecPriceFixed"))
        writes.append(
            (
                "elecprice/elecpricefixed/elecprice_marketprice_amt_kwh",
                _windows(float(data[CONF_FIXED_PRICE_EUR_KWH])),
            )
        )
    elif source == PRICE_ENERGYCHARTS:
        writes.append(("elecprice/provider", "ElecPriceEnergyCharts"))
        writes.append(("elecprice/energycharts/bidding_zone", "DE-LU"))
    else:
        writes.append(("elecprice/provider", "ElecPriceAkkudoktor"))

    writes.append(("feedintariff/provider", "FeedInTariffFixed"))
    writes.append(
        (
            "feedintariff/feedintarifffixed/feed_in_tariff_amt_kwh",
            _windows(float(data[CONF_FEED_IN_EUR_KWH])),
        )
    )

    writes.append(("load/provider", "LoadAkkudoktor"))
    writes.append(
        (
            "load/loadakkudoktor/loadakkudoktor_year_energy_kwh",
            float(data[CONF_ANNUAL_CONSUMPTION_KWH]),
        )
    )
    return writes
