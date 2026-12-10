"""Read and validate the settings edited in the EOS panel (pure, no Home Assistant).

Only the answers the wizard also asks are editable here. Each value is checked
before it is stored and pushed to EOS.
"""

from __future__ import annotations

from typing import Any

from .const import (
    CONF_ANNUAL_CONSUMPTION_KWH,
    CONF_BATTERY,
    CONF_FEED_IN_EUR_KWH,
    CONF_FIXED_PRICE_EUR_KWH,
    CONF_INVERTER_AC_CHARGE_W,
    CONF_PLANES,
    CONF_PRICE_SOURCE,
    CONF_WEAR_COST,
    PRICE_FIXED,
)


def read_settings(data: dict[str, Any]) -> dict[str, Any]:
    """Return the editable settings of one config entry as the panel shows them."""
    battery = data.get(CONF_BATTERY) or None
    return {
        "planes": [dict(p) for p in data.get(CONF_PLANES) or []],
        "battery": dict(battery) if battery else None,
        "inverter_ac_charge_w": data.get(CONF_INVERTER_AC_CHARGE_W),
        "price_source": data.get(CONF_PRICE_SOURCE),
        "fixed_price_eur_kwh": data.get(CONF_FIXED_PRICE_EUR_KWH),
        "feed_in_eur_kwh": data.get(CONF_FEED_IN_EUR_KWH),
        "annual_consumption_kwh": data.get(CONF_ANNUAL_CONSUMPTION_KWH),
    }


def _num(value: Any, name: str, low: float, high: float) -> float:
    try:
        number = float(value)
    except (TypeError, ValueError) as err:
        raise ValueError(f"{name}: keine Zahl") from err
    if not low <= number <= high:
        raise ValueError(f"{name}: muss zwischen {low:g} und {high:g} liegen")
    return number


def validate_settings(payload: dict[str, Any]) -> dict[str, Any]:
    """Check a panel payload and return clean values. Raises ValueError with a German message."""
    planes_in = payload.get("planes") or []
    if not planes_in:
        raise ValueError("planes: mindestens eine PV-Fläche")
    planes = [
        {
            "peakpower": _num(p.get("peakpower"), "Peakleistung", 0.1, 500),
            "tilt": _num(p.get("tilt"), "Neigung", 0, 90),
            "azimuth": _num(p.get("azimuth"), "Ausrichtung", 0, 360),
            "inverter_paco": int(_num(p.get("inverter_paco"), "Wechselrichter", 100, 100000)),
        }
        for p in planes_in
    ]

    battery_in = payload.get("battery")
    battery: dict[str, Any] | None = None
    if battery_in:
        min_soc = int(_num(battery_in.get("min_soc"), "Mindest-SoC", 0, 100))
        max_soc = int(_num(battery_in.get("max_soc"), "Maximal-SoC", 0, 100))
        if min_soc >= max_soc:
            raise ValueError("Mindest-SoC muss kleiner als Maximal-SoC sein")
        battery = {
            "capacity_wh": int(_num(battery_in.get("capacity_wh"), "Kapazität", 100, 1000000)),
            "max_charge_w": int(_num(battery_in.get("max_charge_w"), "Max. Ladeleistung", 0, 100000)),
            "max_discharge_w": int(_num(battery_in.get("max_discharge_w"), "Max. Entladeleistung", 0, 100000)),
            "min_soc": min_soc,
            "max_soc": max_soc,
            CONF_WEAR_COST: _num(battery_in.get(CONF_WEAR_COST), "Verschleißkosten", 0, 1),
        }

    source = payload.get("price_source") or PRICE_FIXED
    result: dict[str, Any] = {
        CONF_PLANES: planes,
        CONF_BATTERY: battery,
        CONF_INVERTER_AC_CHARGE_W: int(_num(payload.get("inverter_ac_charge_w"), "AC-Laden", 0, 100000)),
        CONF_PRICE_SOURCE: source,
        CONF_FIXED_PRICE_EUR_KWH: _num(payload.get("fixed_price_eur_kwh"), "Fester Preis", 0, 1),
        CONF_FEED_IN_EUR_KWH: _num(payload.get("feed_in_eur_kwh"), "Einspeisevergütung", 0, 1),
        CONF_ANNUAL_CONSUMPTION_KWH: _num(
            payload.get("annual_consumption_kwh"), "Jahresverbrauch", 100, 100000
        ),
    }
    return result
