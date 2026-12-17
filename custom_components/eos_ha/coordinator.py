"""Coordinator that polls EOS for plan and solution."""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util

from .api import EosApi, EosError
from .const import CONF_BATTERY, CONF_CONTROL_MODE_SELECT, DOMAIN, SCAN_INTERVAL
from .control import active_mode, decide_actions, decide_forced_actions

_LOGGER = logging.getLogger(__name__)


@dataclass
class EosData:
    """Latest data read from EOS. Plan or solution is None until EOS made one."""

    plan: dict[str, Any] | None
    solution: dict[str, Any] | None


class EosCoordinator(DataUpdateCoordinator[EosData]):
    """Fetch plan and solution on a fixed interval."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry, api: EosApi) -> None:
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=DOMAIN,
            update_interval=SCAN_INTERVAL,
        )
        self.api = api
        self._last_mode: str | None = None
        self._last_forced_key: str | None = None
        self.suggestions: list[dict[str, Any]] = []

    async def _async_update_data(self) -> EosData:
        try:
            plan = await self.api.plan()
            solution = await self.api.solution()
        except EosError as err:
            raise UpdateFailed(f"EOS not reachable: {err}") from err
        await self._async_apply_control(plan)
        await self._async_apply_ev_limit()
        return EosData(plan=plan, solution=solution)

    async def _async_apply_ev_limit(self) -> None:
        """Set the car's charge limit to the planned target (automatic or suggestion only)."""
        from .ev import decide_ev_limit

        options = dict(self.config_entry.options)
        if not options.get("ev_enabled"):
            return
        state = self.hass.states.get(options.get("ev_limit_entity") or "")
        current = state.state if state and state.state not in ("unknown", "unavailable") else None
        for domain, service, data in decide_ev_limit(options, current):
            if not options.get("ev_limit_auto", False):
                self.suggestions.append({"kind": "ev_limit", "domain": domain, "service": service, "data": data})
                continue
            try:
                await self.hass.services.async_call(domain, service, data, blocking=True)
            except HomeAssistantError as err:
                _LOGGER.warning("Charge limit %s.%s failed: %s", domain, service, err)

    async def _async_apply_control(self, plan: dict[str, Any] | None) -> None:
        """Run the device actions the user enabled. Errors are logged, never raised."""
        options = dict(self.config_entry.options)
        self.suggestions = []
        if not options.get("control_enabled"):
            return
        now = dt_util.now()
        mode = active_mode(plan, now)
        select_entity = options.get(CONF_CONTROL_MODE_SELECT) or ""
        state = self.hass.states.get(select_entity) if select_entity else None
        select_state = state.state if state else None

        actions = decide_actions(mode, self._last_mode, options, select_state)
        battery = self.config_entry.data.get(CONF_BATTERY) or {}
        forced_actions, self._last_forced_key = decide_forced_actions(
            plan,
            now,
            self._last_mode,
            self._last_forced_key,
            options,
            battery.get("max_charge_w"),
        )
        # Per device: "automatic" runs the call, otherwise it is only listed as a suggestion.
        mode_auto = options.get("control_mode_auto", True)
        forced_auto = options.get("control_forced_auto", False)
        for calls, auto, kind in ((actions, mode_auto, "mode"), (forced_actions, forced_auto, "forced")):
            for domain, service, data in calls:
                if not auto:
                    self.suggestions.append({"kind": kind, "domain": domain, "service": service, "data": data})
                    continue
                try:
                    await self.hass.services.async_call(domain, service, data, blocking=True)
                except HomeAssistantError as err:
                    _LOGGER.warning("Device control %s.%s failed: %s", domain, service, err)
        if mode is not None:
            self._last_mode = mode
