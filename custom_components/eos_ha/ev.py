"""Electric vehicle (Tesla) planning: settings and the EOS config they produce. Pure functions."""

from __future__ import annotations

from datetime import datetime, time, timedelta
from typing import Any

EV_DEVICE_ID = "ev1"
EV_MODES = ("target_departure", "target_only", "departure_only")
EV_SOURCES = ("pv", "grid", "both")
DEFAULT_EV: dict[str, Any] = {
    "ev_enabled": False,
    "ev_capacity_kwh": 60.0,
    "ev_mode": "target_departure",
    "ev_target_soc": 80,
    "ev_departure": "07:00",
    "ev_source": "pv",
    "ev_soc_entity": "sensor.snow_battery",
    "ev_limit_entity": "number.snow_charge_limit",
    "ev_max_charge_w": 11000,
    "ev_limit_auto": False,
}


def clean_ev(payload: dict[str, Any]) -> dict[str, Any]:
    """Validate the EV settings from the panel. Raises ValueError with a German message."""
    out = {**DEFAULT_EV}
    out["ev_enabled"] = bool(payload.get("ev_enabled"))
    cap = float(payload.get("ev_capacity_kwh") or 0)
    if not 10 <= cap <= 200:
        raise ValueError("Akkugröße: muss zwischen 10 und 200 kWh liegen")
    out["ev_capacity_kwh"] = cap
    mode = payload.get("ev_mode")
    if mode not in EV_MODES:
        raise ValueError("Ziel-Modus ungültig")
    out["ev_mode"] = mode
    soc = int(float(payload.get("ev_target_soc") or 0))
    if not 10 <= soc <= 100:
        raise ValueError("Ziel-Ladestand: muss zwischen 10 und 100 % liegen")
    out["ev_target_soc"] = soc
    departure = str(payload.get("ev_departure") or "")
    try:
        time.fromisoformat(departure)
    except ValueError as err:
        raise ValueError("Abfahrtszeit: Format HH:MM") from err
    out["ev_departure"] = departure
    source = payload.get("ev_source")
    if source not in EV_SOURCES:
        raise ValueError("Ladequelle ungültig")
    out["ev_source"] = source
    out["ev_limit_auto"] = bool(payload.get("ev_limit_auto"))
    for key in ("ev_soc_entity", "ev_limit_entity"):
        value = str(payload.get(key) or "").strip()
        if not value.startswith(("sensor.", "number.")):
            raise ValueError(f"{key}: Entität fehlt oder ist falsch")
        out[key] = value
    return out


def ev_limit_target(options: dict[str, Any]) -> int:
    """The charge limit the car should have: the target, or 100 % for 'departure_only'."""
    if options.get("ev_mode") == "departure_only":
        return 100
    return int(options.get("ev_target_soc") or DEFAULT_EV["ev_target_soc"])


def decide_ev_limit(options: dict[str, Any], current: str | None) -> list[tuple[str, str, dict[str, Any]]]:
    """Return the number.set_value call that sets the car's charge limit, if it is needed.

    Only when the EV planning is on and the limit entity differs from the target.
    The coordinator decides whether the call runs or is only suggested.
    """
    entity = options.get("ev_limit_entity")
    if not options.get("ev_enabled") or not entity:
        return []
    target = ev_limit_target(options)
    try:
        if current is not None and float(current) == target:
            return []
    except ValueError:
        pass
    return [("number", "set_value", {"entity_id": entity, "value": target})]


def next_departure(now: datetime, departure: str) -> datetime:
    """The next time the departure clock reads HH:MM, at or after now."""
    hh, mm = (int(x) for x in departure.split(":"))
    candidate = now.replace(hour=hh, minute=mm, second=0, microsecond=0)
    if candidate <= now:
        candidate += timedelta(days=1)
    return candidate


def build_ev_config(options: dict[str, Any], now: datetime, soc_percent: float | None) -> dict[str, Any]:
    """The EOS electric vehicle entry for these settings."""
    mode = options.get("ev_mode", "target_departure")
    target = int(options.get("ev_target_soc", 80))
    deadline = next_departure(now, options.get("ev_departure", "07:00")).isoformat()
    if mode == "target_only":
        min_soc, deadline_value = target, None
    elif mode == "departure_only":
        min_soc, deadline_value = 100, deadline
    else:
        min_soc, deadline_value = target, deadline
    return {
        "device_id": EV_DEVICE_ID,
        "capacity_wh": int(float(options.get("ev_capacity_kwh", 60)) * 1000),
        "charging_efficiency": 0.9,
        "discharging_efficiency": 1.0,
        "max_charge_power_w": int(options.get("ev_max_charge_w", 11000)),
        "initial_soc_percentage": int(round(soc_percent or 0)),
        "min_soc_percentage": min_soc,
        "max_soc_percentage": 100,
        "min_soc_deadline_datetime": deadline_value,
    }
