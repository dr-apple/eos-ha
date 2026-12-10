"""Coordinator that polls EOS for plan and solution."""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .api import EosApi, EosError
from .const import DOMAIN, SCAN_INTERVAL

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

    async def _async_update_data(self) -> EosData:
        try:
            plan = await self.api.plan()
            solution = await self.api.solution()
        except EosError as err:
            raise UpdateFailed(f"EOS not reachable: {err}") from err
        return EosData(plan=plan, solution=solution)
