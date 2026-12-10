"""Sidebar panel for the EOS integration (served from the integration's www folder)."""

from __future__ import annotations

import logging
from pathlib import Path

from homeassistant.components import frontend
from homeassistant.components.http import StaticPathConfig
from homeassistant.core import HomeAssistant

from .const import DOMAIN

_LOGGER = logging.getLogger(__name__)
PANEL_URL = "eos-ha"
STATIC_URL = "/eos_ha_static"
_WWW = Path(__file__).parent / "www"


async def async_register_panel(hass: HomeAssistant) -> None:
    """Add the EOS entry to the sidebar once per Home Assistant run."""
    if hass.data.get(DOMAIN, {}).get("panel_registered"):
        return
    if "frontend" not in hass.config.components:
        _LOGGER.warning("Frontend not loaded, EOS sidebar panel is not available")
        return
    await hass.http.async_register_static_paths(
        [StaticPathConfig(STATIC_URL, str(_WWW), False)]
    )
    frontend.async_register_built_in_panel(
        hass,
        component_name="custom",
        sidebar_title="EOS",
        sidebar_icon="mdi:lightning-bolt-circle",
        frontend_url_path=PANEL_URL,
        config={"_panel_custom": {"name": "eos-ha-panel", "module_url": f"{STATIC_URL}/panel.js"}},
        require_admin=False,
    )
    hass.data.setdefault(DOMAIN, {})["panel_registered"] = True
