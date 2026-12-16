"""Hourly sync: Solcast PV forecast and §14a tariff from Home Assistant into EOS."""

from __future__ import annotations

import logging
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util

from .api import EosApi, EosError
from .const import (
    BATTERY_SOC_KEY,
    CONF_BATTERY,
    CONF_BATTERY_SOC_ENTITY,
    DEFAULT_BATTERY_SOC_ENTITY,
    CONF_NNE_HT,
    CONF_NNE_NT,
    CONF_NNE_ST,
    CONF_PRICE_BASE_ENTITY,
    CONF_PRICE_SOURCE,
    CONF_PV_SOURCE,
    CONF_SOLCAST_TODAY,
    CONF_SOLCAST_TOMORROW,
    DEFAULT_NNE_HT,
    DEFAULT_NNE_NT,
    DEFAULT_NNE_ST,
    DEFAULT_PRICE_BASE_ENTITY,
    DEFAULT_SOLCAST_TODAY,
    DEFAULT_SOLCAST_TOMORROW,
    PRICE_HA_TARIFF,
    PV_SOLCAST,
    SYNC_HOURS,
)
from .forecast import floor_to_hour, solcast_watts, tariff_eur_per_wh

_LOGGER = logging.getLogger(__name__)
MIN_PV_HOURS = 24  # EOS needs at least the 24 h control horizon


def _hourly_attribute(hass: HomeAssistant, entity_id: str) -> list[dict[str, Any]]:
    state = hass.states.get(entity_id)
    if state is None:
        _LOGGER.warning("Solcast sensor %s not found", entity_id)
        return []
    return state.attributes.get("detailedHourly") or []


async def async_sync_forecasts(hass: HomeAssistant, entry: ConfigEntry, api: EosApi) -> bool:
    """Push Solcast PV and §14a prices to EOS. Returns True if anything was pushed."""
    data = entry.data
    start = floor_to_hour(dt_util.now())
    pushed = False

    options = dict(entry.options)
    if await async_push_battery_soc(hass, entry, api):
        pushed = True
    if options.get("ev_enabled"):
        await _push_ev(hass, options, api)
        pushed = True

    if data.get(CONF_PV_SOURCE) == PV_SOLCAST:
        lists = [
            _hourly_attribute(hass, data.get(CONF_SOLCAST_TODAY, DEFAULT_SOLCAST_TODAY)),
            _hourly_attribute(hass, data.get(CONF_SOLCAST_TOMORROW, DEFAULT_SOLCAST_TOMORROW)),
        ]
        watts = solcast_watts(lists, start, SYNC_HOURS)
        if len(watts) >= MIN_PV_HOURS:
            await api.put_import(
                "PVForecastImport",
                {"start_datetime": start.isoformat(), "interval": "1 hour", "pvforecast_ac_power": watts},
            )
            pushed = True
        else:
            _LOGGER.warning(
                "Solcast forecast covers only %s h from now, need %s h; PV not updated",
                len(watts),
                MIN_PV_HOURS,
            )

    if data.get(CONF_PRICE_SOURCE) == PRICE_HA_TARIFF:
        base_state = hass.states.get(data.get(CONF_PRICE_BASE_ENTITY, DEFAULT_PRICE_BASE_ENTITY))
        if base_state is None or base_state.state in ("unknown", "unavailable"):
            _LOGGER.warning("Working-price helper not available; §14a tariff not updated")
        else:
            prices = tariff_eur_per_wh(
                start,
                SYNC_HOURS,
                float(base_state.state),
                float(data.get(CONF_NNE_HT, DEFAULT_NNE_HT)),
                float(data.get(CONF_NNE_ST, DEFAULT_NNE_ST)),
                float(data.get(CONF_NNE_NT, DEFAULT_NNE_NT)),
            )
            await api.put_import(
                "ElecPriceImport",
                {"start_datetime": start.isoformat(), "interval": "1 hour", "elecprice_marketprice_wh": prices},
            )
            pushed = True

    return pushed


async def async_push_battery_soc(hass: HomeAssistant, entry: ConfigEntry, api: EosApi) -> bool:
    """Send the home battery's state of charge to EOS. Returns True if it was sent."""
    if not entry.data.get(CONF_BATTERY):
        return False
    entity_id = entry.options.get(CONF_BATTERY_SOC_ENTITY, DEFAULT_BATTERY_SOC_ENTITY)
    state = hass.states.get(entity_id)
    if state is None or state.state in ("unknown", "unavailable"):
        _LOGGER.warning("Battery state of charge unknown (%s); EOS plans without it", entity_id)
        return False
    try:
        soc = float(state.state)
    except ValueError:
        _LOGGER.warning("Battery state of charge not a number (%s): %s", entity_id, state.state)
        return False
    if not 0 <= soc <= 100:
        _LOGGER.warning("Battery state of charge out of range (%s): %s", entity_id, soc)
        return False
    await api.put_measurement(BATTERY_SOC_KEY, round(soc / 100, 3), dt_util.now().isoformat())
    return True


async def async_sync_and_plan(hass: HomeAssistant, entry: ConfigEntry, api: EosApi) -> None:
    """Sync forecasts, then ask EOS for a new plan. Errors are logged, not raised."""
    try:
        pushed = await async_sync_forecasts(hass, entry, api)
    except (EosError, ValueError) as err:
        _LOGGER.warning("Forecast sync failed: %s", err)
        return
    if pushed:
        try:
            await api.run()
        except EosError as err:
            _LOGGER.warning("EOS planning after sync failed: %s", err)


async def _push_ev(hass: HomeAssistant, options: dict[str, Any], api: EosApi) -> None:
    """Send the car's settings and its current state of charge to EOS."""
    from .ev import EV_DEVICE_ID, build_ev_config

    now = dt_util.now()
    soc_state = hass.states.get(options.get("ev_soc_entity", ""))
    soc: float | None = None
    if soc_state and soc_state.state not in ("unknown", "unavailable"):
        try:
            soc = float(soc_state.state)
        except ValueError:
            soc = None
    if soc is None:
        _LOGGER.warning("EV state of charge unknown (%s); EV not planned", options.get("ev_soc_entity"))
        return
    config = build_ev_config(options, now, soc)
    await api.put_config("devices/electric_vehicles", {EV_DEVICE_ID: config})
    await api.put_measurement(f"{EV_DEVICE_ID}-soc-factor", round(soc / 100, 3), now.isoformat())
