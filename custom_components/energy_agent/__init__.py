"""The energy agent integration."""

from __future__ import annotations

from pathlib import Path

from homeassistant.components.frontend import add_extra_js_url
from homeassistant.components.http import StaticPathConfig
from homeassistant.const import CONF_API_KEY, Platform
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.event import async_track_time_change
from homeassistant.helpers.typing import ConfigType
from homeassistant.loader import async_get_integration

from .api import EnergyAgentApi
from .const import DOMAIN
from .coordinator import EnergyAgentConfigEntry, EnergyAgentCoordinator

PLATFORMS: list[Platform] = [Platform.SENSOR]
CARD_URL = "/energy_agent/energy-agent-card.js"
CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Serve the forecast card and load it in every dashboard."""
    integration = await async_get_integration(hass, DOMAIN)
    path = Path(__file__).parent / "frontend" / "energy-agent-card.js"
    await hass.http.async_register_static_paths(
        [StaticPathConfig(CARD_URL, str(path), cache_headers=False)]
    )
    # The version query makes browsers fetch the new card after an update.
    add_extra_js_url(hass, f"{CARD_URL}?v={integration.version}")
    return True


async def async_setup_entry(hass: HomeAssistant, entry: EnergyAgentConfigEntry) -> bool:
    api = EnergyAgentApi(async_get_clientsession(hass), entry.data[CONF_API_KEY])
    coordinator = EnergyAgentCoordinator(hass, entry, api)
    await coordinator.async_config_entry_first_refresh()
    entry.runtime_data = coordinator

    @callback
    def _interval_tick(_now) -> None:
        # Values like "now" and "remaining today" move every 15 minutes even
        # without new data, so recompute them on the interval boundaries.
        coordinator.async_update_listeners()

    entry.async_on_unload(
        async_track_time_change(hass, _interval_tick, minute=[0, 15, 30, 45], second=1)
    )
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: EnergyAgentConfigEntry) -> bool:
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
