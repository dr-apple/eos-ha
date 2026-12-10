"""Akkudoktor-EOS integration for Home Assistant."""

from __future__ import annotations

import logging

from homeassistant.components.http import HomeAssistantView
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, ServiceCall
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.exceptions import HomeAssistantError

from .api import EosApi, EosError
from .const import CONF_HOST, CONF_PORT, DOMAIN, PLATFORMS, SERVICE_RUN_OPTIMIZATION
from .coordinator import EosCoordinator
from .parse import series_rows

_LOGGER = logging.getLogger(__name__)


async def async_setup(hass: HomeAssistant, config: dict) -> bool:
    """Register domain-wide service and HTTP view once."""
    hass.data.setdefault(DOMAIN, {})

    async def _run_optimization(call: ServiceCall) -> None:
        for coordinator in _coordinators(hass):
            try:
                await coordinator.api.run()
            except EosError as err:
                raise HomeAssistantError(f"EOS optimization failed: {err}") from err
            await coordinator.async_request_refresh()

    if not hass.services.has_service(DOMAIN, SERVICE_RUN_OPTIMIZATION):
        hass.services.async_register(DOMAIN, SERVICE_RUN_OPTIMIZATION, _run_optimization)
        hass.http.register_view(EosSolutionView())
    return True


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Set up one EOS server."""
    session = async_get_clientsession(hass)
    api = EosApi(session, f"http://{entry.data[CONF_HOST]}:{entry.data[CONF_PORT]}")
    coordinator = EosCoordinator(hass, entry, api)
    await coordinator.async_config_entry_first_refresh()

    entry.runtime_data = coordinator
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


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
