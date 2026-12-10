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

    async def _async_update_data(self) -> EosData:
        try:
            plan = await self.api.plan()
            solution = await self.api.solution()
        except EosError as err:
            raise UpdateFailed(f"EOS not reachable: {err}") from err
        await self._async_apply_control(plan)
        return EosData(plan=plan, solution=solution)

    async def _async_apply_control(self, plan: dict[str, Any] | None) -> None:
        """Run the device actions the user enabled. Errors are logged, never raised."""
        options = dict(self.config_entry.options)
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
        for domain, service, data in [*actions, *forced_actions]:
            try:
                await self.hass.services.async_call(domain, service, data, blocking=True)
            except HomeAssistantError as err:
                _LOGGER.warning("Device control %s.%s failed: %s", domain, service, err)
        if mode is not None:
            self._last_mode = mode
