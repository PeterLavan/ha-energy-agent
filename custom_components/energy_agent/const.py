"""Constants for the energy agent integration."""

from datetime import timedelta
from typing import Final

DOMAIN: Final = "energy_agent"
BASE_URL: Final = "https://app.energy-agent.at/api"
UPDATE_INTERVAL: Final = timedelta(minutes=15)
INTERVAL: Final = timedelta(minutes=15)

TARGET_GENERATION: Final = "generation"
TARGET_CONSUMPTION: Final = "consumption"
TARGETS: Final = (TARGET_GENERATION, TARGET_CONSUMPTION)

FORECAST_STATES: Final = [
    "disabled",
    "preparing",
    "estimated",
    "bootstrap",
    "healthy",
    "blocked",
    "stale",
    "failed",
    "not_eligible",
]
