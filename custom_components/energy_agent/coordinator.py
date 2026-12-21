"""Data update coordinator for energy agent."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta
import logging

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util

from .api import (
    Community,
    EnergyAgentApi,
    EnergyAgentAuthError,
    EnergyAgentError,
    Forecast,
)
from .const import DOMAIN, TARGETS, UPDATE_INTERVAL

_LOGGER = logging.getLogger(__name__)

type EnergyAgentConfigEntry = ConfigEntry[EnergyAgentCoordinator]


@dataclass(slots=True)
class CommunityData:
    community: Community
    forecasts: dict[str, Forecast | None] = field(default_factory=dict)


def forecast_window(now: datetime) -> tuple[datetime, datetime]:
    """Local midnight today until local midnight three days later, in UTC.

    The API accepts 24 h back to 5 days ahead, so this always fits. It
    covers "today" and "tomorrow" completely and always at least the next
    48 hours for the forecast card.
    """
    today = dt_util.start_of_local_day(now)
    end = dt_util.start_of_local_day(today + timedelta(days=3, hours=12))
    return dt_util.as_utc(today), dt_util.as_utc(end)


class EnergyAgentCoordinator(DataUpdateCoordinator[dict[str, CommunityData]]):
    """Fetches communities and their forecasts."""

    config_entry: EnergyAgentConfigEntry

    def __init__(self, hass: HomeAssistant, entry: EnergyAgentConfigEntry, api: EnergyAgentApi) -> None:
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=DOMAIN,
            update_interval=UPDATE_INTERVAL,
        )
        self.api = api

    async def _async_update_data(self) -> dict[str, CommunityData]:
        try:
            communities = await self.api.communities()
            start, end = forecast_window(dt_util.now())
            result: dict[str, CommunityData] = {}
            for community in communities:
                data = CommunityData(community)
                for target in TARGETS:
                    data.forecasts[target] = await self._fetch(community.id, target, start, end)
                result[community.id] = data
        except EnergyAgentAuthError as err:
            raise ConfigEntryAuthFailed(str(err)) from err
        except EnergyAgentError as err:
            raise UpdateFailed(f"energy agent API: {err}") from err
        return result

    async def _fetch(self, community_id: str, target: str, start: datetime, end: datetime) -> Forecast | None:
        try:
            return await self.api.forecast(community_id, target, start, end)
        except EnergyAgentError as err:
            if err.error_code != "FORECAST_RANGE_NOT_ALLOWED":
                raise
            # Fall back to the API default (next 48 h) if the window is refused.
            _LOGGER.debug("Window %s..%s refused, using API default", start, end)
            return await self.api.forecast(community_id, target)
