"""Akkudoktor-EOS integration for Home Assistant."""

from __future__ import annotations

import logging

from homeassistant.components.http import HomeAssistantView
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, ServiceCall
from homeassistant.const import EVENT_HOMEASSISTANT_STARTED
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.event import async_track_time_change

from .api import EosApi, EosError
from .const import (
    CONF_BATTERY,
    CONF_WEAR_COST,
    DEFAULT_WEAR_COST,
    CONF_HOST,
    CONF_PLANES,
    CONF_PORT,
    CONF_PRICE_SOURCE,
    CONF_PUSHED,
    CONF_PV_SOURCE,
    DOMAIN,
    PLATFORMS,
    PRICE_HA_TARIFF,
    PV_SOLCAST,
    SERVICE_RUN_OPTIMIZATION,
)
from .coordinator import EosCoordinator
from .eos_config import build_config_writes
from .parse import series_rows
from .panel import async_register_panel
from .sync import async_push_battery_soc, async_sync_and_plan
from .views import VIEWS

_LOGGER = logging.getLogger(__name__)


async def async_setup(hass: HomeAssistant, config: dict) -> bool:
    """Register domain-wide service and HTTP view once."""
    hass.data.setdefault(DOMAIN, {})

    async def _run_optimization(call: ServiceCall) -> None:
        for coordinator in _coordinators(hass):
            try:
                await async_push_battery_soc(hass, coordinator.config_entry, coordinator.api)
                await coordinator.api.run()
            except EosError as err:
                raise HomeAssistantError(f"EOS optimization failed: {err}") from err
            await coordinator.async_request_refresh()

    if not hass.services.has_service(DOMAIN, SERVICE_RUN_OPTIMIZATION):
        hass.services.async_register(DOMAIN, SERVICE_RUN_OPTIMIZATION, _run_optimization)
        hass.http.register_view(EosSolutionView())
        for view in VIEWS:
            hass.http.register_view(view())
    await async_register_panel(hass)
    return True


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Set up one EOS server."""
    session = async_get_clientsession(hass)
    api = EosApi(session, f"http://{entry.data[CONF_HOST]}:{entry.data[CONF_PORT]}")
    coordinator = EosCoordinator(hass, entry, api)
    await coordinator.async_config_entry_first_refresh()

    if CONF_PLANES in entry.data and not entry.data.get(CONF_PUSHED):
        await _push_wizard_config(hass, entry, api)
    await _ensure_wear_cost(hass, entry, api)

    entry.runtime_data = coordinator
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)

    if _uses_ha_forecasts(entry):
        async def _hourly(_now) -> None:  # type: ignore[no-untyped-def]
            await async_sync_and_plan(hass, entry, api)

        entry.async_on_unload(async_track_time_change(hass, _hourly, minute=5, second=0))
        async def _initial(_event=None) -> None:  # type: ignore[no-untyped-def]
            await async_sync_and_plan(hass, entry, api)

        # Solcast sensors may not exist yet during startup: wait for HA to start.
        if hass.is_running:
            entry.async_create_background_task(hass, _initial(), "eos_ha_initial_sync")
        else:
            hass.bus.async_listen_once(EVENT_HOMEASSISTANT_STARTED, _initial)
    return True


def _uses_ha_forecasts(entry: ConfigEntry) -> bool:
    return entry.data.get(CONF_PV_SOURCE) == PV_SOLCAST or (
        entry.data.get(CONF_PRICE_SOURCE) == PRICE_HA_TARIFF
    )


async def _push_wizard_config(hass: HomeAssistant, entry: ConfigEntry, api: EosApi) -> None:
    """Write the wizard answers to EOS once. Retried on next start if EOS refuses."""
    try:
        for path, value in build_config_writes(entry.data):
            await api.put_config(path, value)
    except EosError as err:
        _LOGGER.warning("Could not write setup values to EOS, will retry on next start: %s", err)
        return
    hass.config_entries.async_update_entry(entry, data={**entry.data, CONF_PUSHED: True})


async def _ensure_wear_cost(hass: HomeAssistant, entry: ConfigEntry, api: EosApi) -> None:
    """Existing installs predate the wear cost: write the default once to EOS."""
    battery = entry.data.get(CONF_BATTERY)
    if not battery or CONF_WEAR_COST in battery:
        return
    try:
        await api.put_config(
            "devices/batteries/battery1/levelized_cost_of_storage_amt_kwh",
            DEFAULT_WEAR_COST,
        )
    except EosError as err:
        _LOGGER.warning("Could not write battery wear cost to EOS, will retry: %s", err)
        return
    hass.config_entries.async_update_entry(
        entry, data={**entry.data, CONF_BATTERY: {**battery, CONF_WEAR_COST: DEFAULT_WEAR_COST}}
    )


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Unload one EOS server."""
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)


def _coordinators(hass: HomeAssistant) -> list[EosCoordinator]:
    return [
        entry.runtime_data
        for entry in hass.config_entries.async_entries(DOMAIN)
        if getattr(entry, "runtime_data", None) is not None
    ]


class EosSolutionView(HomeAssistantView):
    """Serve the hourly solution table to the EOS Karte (requires login)."""

    url = "/api/eos_ha/solution"
    name = "api:eos_ha:solution"
    requires_auth = True

    async def get(self, request):  # type: ignore[no-untyped-def]
        """Return merged hourly rows of the first configured EOS server."""
        hass: HomeAssistant = request.app["hass"]
        coordinators = _coordinators(hass)
        if not coordinators:
            return self.json_message("EOS is not set up", status_code=503)
        data = coordinators[0].data
        return self.json(
            {
                "rows": series_rows(data.solution if data else None),
                "total_costs_amt": (data.solution or {}).get("total_costs_amt") if data else None,
                "total_revenues_amt": (data.solution or {}).get("total_revenues_amt")
                if data
                else None,
            }
        )
