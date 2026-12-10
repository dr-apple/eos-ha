"""Hourly sync: Solcast PV forecast and §14a tariff from Home Assistant into EOS."""

from __future__ import annotations

import logging
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util

from .api import EosApi, EosError
from .const import (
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
