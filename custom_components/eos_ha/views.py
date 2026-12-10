"""HTTP API for the EOS panel in the sidebar. All views require a logged-in user."""

from __future__ import annotations

import logging
import time
from typing import Any

from homeassistant.components.http import HomeAssistantView
from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util

from .api import EosError
from .const import CONF_BATTERY, DOMAIN, CONF_PUSHED
from .eos_config import build_config_writes
from .parse import series_rows
from .settings import read_settings, validate_settings
from .sync import async_sync_forecasts

_LOGGER = logging.getLogger(__name__)


def _first_coordinator(hass: HomeAssistant):  # type: ignore[no-untyped-def]
    for entry in hass.config_entries.async_entries(DOMAIN):
        if getattr(entry, "runtime_data", None) is not None:
            return entry, entry.runtime_data
    return None, None


class EosOverviewView(HomeAssistantView):
    """Plan summary, instructions and hourly rows for the panel."""

    url = "/api/eos_ha/overview"
    name = "api:eos_ha:overview"
    requires_auth = True

    async def get(self, request):  # type: ignore[no-untyped-def]
        hass: HomeAssistant = request.app["hass"]
        _entry, coordinator = _first_coordinator(hass)
        if coordinator is None:
            return self.json_message("EOS is not set up", status_code=503)
        data = coordinator.data
        plan = data.plan if data else None
        solution = data.solution if data else None
        instructions = [
            {
                "time": i.get("execution_time"),
                "mode": i.get("operation_mode_id"),
                "factor": i.get("operation_mode_factor"),
                "actuator": i.get("actuator_id"),
            }
            for i in (plan or {}).get("instructions") or []
        ]
        return self.json(
            {
                "generated_at": (plan or {}).get("generated_at"),
                "valid_from": (plan or {}).get("valid_from"),
                "valid_until": (plan or {}).get("valid_until"),
                "total_costs_amt": (solution or {}).get("total_costs_amt"),
                "total_revenues_amt": (solution or {}).get("total_revenues_amt"),
                "total_losses_wh": (solution or {}).get("total_losses_energy_wh"),
                "instructions": instructions,
                "rows": series_rows(solution),
                "suggestions": coordinator.suggestions,
                "now": dt_util.now().isoformat(),
            }
        )


class EosSettingsView(HomeAssistantView):
    """Read and change the EOS settings. Writes go to the config entry and to EOS."""

    url = "/api/eos_ha/settings"
    name = "api:eos_ha:settings"
    requires_auth = True

    async def get(self, request):  # type: ignore[no-untyped-def]
        hass: HomeAssistant = request.app["hass"]
        entry, _coordinator = _first_coordinator(hass)
        if entry is None:
            return self.json_message("EOS is not set up", status_code=503)
        return self.json(read_settings(dict(entry.data)))

    async def post(self, request):  # type: ignore[no-untyped-def]
        hass: HomeAssistant = request.app["hass"]
        entry, coordinator = _first_coordinator(hass)
        if entry is None:
            return self.json_message("EOS is not set up", status_code=503)
        try:
            payload = await request.json()
            clean = validate_settings(payload)
        except ValueError as err:
            return self.json_message(str(err), status_code=400)

        new_data = {**entry.data, **clean}
        hass.config_entries.async_update_entry(entry, data=new_data)

        api = coordinator.api
        started = time.monotonic()
        try:
            for path, value in build_config_writes(new_data):
                step = time.monotonic()
                await api.put_config(path, value)
                _LOGGER.info("EOS save: PUT %s took %.2fs", path, time.monotonic() - step)
            # Changing the PV provider or planes makes EOS drop the imported forecast,
            # so push Solcast and tariff data again before planning.
            step = time.monotonic()
            try:
                await async_sync_forecasts(hass, entry, api)
            except ValueError as err:
                _LOGGER.warning("EOS save: forecast sync skipped: %s", err)
            _LOGGER.info("EOS save: forecast sync took %.2fs", time.monotonic() - step)
            step = time.monotonic()
            await api.run()
            _LOGGER.info("EOS save: run took %.2fs", time.monotonic() - step)
        except EosError as err:
            _LOGGER.warning("Settings saved, but EOS did not accept them: %s", err)
            return self.json_message(f"Gespeichert, aber EOS hat abgelehnt: {err}", status_code=502)

        step = time.monotonic()
        await coordinator.async_request_refresh()
        _LOGGER.info(
            "EOS save: refresh took %.2fs, total %.2fs",
            time.monotonic() - step,
            time.monotonic() - started,
        )
        return self.json({"saved": True, "pushed": new_data.get(CONF_PUSHED, False)})


CONTROL_KEYS = (
    "control_enabled",
    "control_mode_select",
    "control_mode_map",
    "control_stop_button",
    "control_stop_after_forced",
    "control_mode_auto",
    "control_forced_enabled",
    "control_forced_auto",
    "control_forced_device",
)


def _control_payload(options: dict[str, Any]) -> dict[str, Any]:
    return {key: options.get(key) for key in CONTROL_KEYS}


def _clean_control(payload: dict[str, Any]) -> dict[str, Any]:
    """Keep only known keys; entity ids as text, booleans as bool. Raises ValueError."""
    from .control import parse_mode_map

    clean: dict[str, Any] = {}
    for key in CONTROL_KEYS:
        value = payload.get(key)
        if key.endswith(("_enabled", "_auto", "after_forced")):
            clean[key] = bool(value)
        elif key == "control_mode_map":
            text = str(value or "")
            for line in text.splitlines():
                if line.strip() and "=" not in line:
                    raise ValueError(f"Zuordnung ungültig: „{line.strip()}“ (Format MODUS=Option)")
            clean[key] = text
        else:
            clean[key] = str(value or "").strip() or None
    if clean["control_enabled"] and not parse_mode_map(clean["control_mode_map"]) and not clean["control_forced_enabled"]:
        raise ValueError("Steuerung ist an, aber nichts ist eingerichtet")
    return clean


class EosControlView(HomeAssistantView):
    """Read and change the device-control options (stored in the config entry options)."""

    url = "/api/eos_ha/control"
    name = "api:eos_ha:control"
    requires_auth = True

    async def get(self, request):  # type: ignore[no-untyped-def]
        hass: HomeAssistant = request.app["hass"]
        entry, _coordinator = _first_coordinator(hass)
        if entry is None:
            return self.json_message("EOS is not set up", status_code=503)
        return self.json(_control_payload(dict(entry.options)))

    async def post(self, request):  # type: ignore[no-untyped-def]
        hass: HomeAssistant = request.app["hass"]
        entry, _coordinator = _first_coordinator(hass)
        if entry is None:
            return self.json_message("EOS is not set up", status_code=503)
        try:
            clean = _clean_control(await request.json())
        except ValueError as err:
            return self.json_message(str(err), status_code=400)
        hass.config_entries.async_update_entry(entry, options={**entry.options, **clean})
        return self.json({"saved": True})


class EosEvView(HomeAssistantView):
    """Tesla planning settings. Saving pushes the car to EOS and plans again."""

    url = "/api/eos_ha/ev"
    name = "api:eos_ha:ev"
    requires_auth = True

    async def get(self, request):  # type: ignore[no-untyped-def]
        from .ev import DEFAULT_EV

        hass: HomeAssistant = request.app["hass"]
        entry, _coordinator = _first_coordinator(hass)
        if entry is None:
            return self.json_message("EOS is not set up", status_code=503)
        return self.json({key: entry.options.get(key, value) for key, value in DEFAULT_EV.items()})

    async def post(self, request):  # type: ignore[no-untyped-def]
        from .ev import clean_ev
        from .sync import async_sync_forecasts

        hass: HomeAssistant = request.app["hass"]
        entry, coordinator = _first_coordinator(hass)
        if entry is None:
            return self.json_message("EOS is not set up", status_code=503)
        try:
            payload = await request.json()
            _LOGGER.info("EV save received: ev_enabled=%r", payload.get("ev_enabled"))
            clean = clean_ev(payload)
        except ValueError as err:
            _LOGGER.warning("EV save rejected: %s", err)
            return self.json_message(str(err), status_code=400)
        hass.config_entries.async_update_entry(entry, options={**entry.options, **clean})
        _LOGGER.info("EV save stored: ev_enabled=%r", entry.options.get("ev_enabled"))
        try:
            await async_sync_forecasts(hass, entry, coordinator.api)
            await coordinator.api.run()
        except EosError as err:
            return self.json_message(f"Gespeichert, aber EOS hat abgelehnt: {err}", status_code=502)
        await coordinator.async_request_refresh()
        return self.json({"saved": True})


class EosRunView(HomeAssistantView):
    """Start an optimization run now."""

    url = "/api/eos_ha/run"
    name = "api:eos_ha:run"
    requires_auth = True

    async def post(self, request):  # type: ignore[no-untyped-def]
        hass: HomeAssistant = request.app["hass"]
        _entry, coordinator = _first_coordinator(hass)
        if coordinator is None:
            return self.json_message("EOS is not set up", status_code=503)
        try:
            await coordinator.api.run()
        except EosError as err:
            return self.json_message(f"EOS-Berechnung fehlgeschlagen: {err}", status_code=502)
        await coordinator.async_request_refresh()
        return self.json({"ran": True})


VIEWS: tuple[type[HomeAssistantView], ...] = (EosOverviewView, EosSettingsView, EosControlView, EosEvView, EosRunView)
