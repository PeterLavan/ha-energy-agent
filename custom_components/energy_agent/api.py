"""Small async client for the energy agent API v0."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

import aiohttp

from .const import BASE_URL

TIMEOUT = aiohttp.ClientTimeout(total=30)


class EnergyAgentError(Exception):
    """Generic API error."""

    def __init__(self, message: str, error_code: str | None = None, status: int | None = None) -> None:
        super().__init__(message)
        self.error_code = error_code
        self.status = status


class EnergyAgentAuthError(EnergyAgentError):
    """API key missing, invalid or revoked."""


class EnergyAgentConnectionError(EnergyAgentError):
    """Server not reachable."""


@dataclass(slots=True)
class Community:
    id: str
    name: str
    short_name: str | None


@dataclass(slots=True)
class ForecastPoint:
    start: datetime  # aware, UTC
    p10: float
    p50: float
    p90: float
    kind: str


@dataclass(slots=True)
class Forecast:
    target: str
    state: str
    points: list[ForecastPoint] = field(default_factory=list)
    models: list[dict[str, Any]] = field(default_factory=list)


def _parse_ts(value: str) -> datetime:
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


class EnergyAgentApi:
    """Client for https://app.energy-agent.at/api/v0."""

    def __init__(self, session: aiohttp.ClientSession, api_key: str, base_url: str = BASE_URL) -> None:
        self._session = session
        self._api_key = api_key
        self._base_url = base_url.rstrip("/")

    async def _get(self, path: str, params: dict[str, str] | None = None) -> Any:
        url = f"{self._base_url}{path}"
        headers = {"X-API-Key": self._api_key, "Accept": "application/json"}
        try:
            async with self._session.get(url, headers=headers, params=params, timeout=TIMEOUT) as resp:
                try:
                    body = await resp.json(content_type=None)
                except (aiohttp.ContentTypeError, ValueError):
                    body = None
                if resp.status < 400:
                    return body
                code = body.get("error_code") if isinstance(body, dict) else None
                msg = body.get("message") if isinstance(body, dict) else None
                msg = msg or f"HTTP {resp.status}"
                if resp.status in (401, 403):
                    raise EnergyAgentAuthError(msg, code, resp.status)
                raise EnergyAgentError(msg, code, resp.status)
        except (aiohttp.ClientError, TimeoutError) as err:
            raise EnergyAgentConnectionError(str(err) or type(err).__name__) from err

    async def whoami(self) -> dict[str, Any]:
        return await self._get("/v0/whoami")

    async def communities(self) -> list[Community]:
        data = await self._get("/v0/communities")
        return [Community(c["id"], c["name"], c.get("short_name")) for c in data or []]

    async def forecast(
        self,
        community_id: str,
        target: str,
        start: datetime | None = None,
        end: datetime | None = None,
    ) -> Forecast | None:
        """Return the forecast, or None if none is set up for this target."""
        params = {"target": target}
        if start is not None:
            params["start_ts"] = start.isoformat()
        if end is not None:
            params["end_ts"] = end.isoformat()
        try:
            data = await self._get(f"/v0/communities/{community_id}/forecast", params)
        except EnergyAgentError as err:
            if err.error_code == "FORECAST_NOT_CONFIGURED":
                return None
            raise
        points = [
            ForecastPoint(
                start=_parse_ts(p["timestamp"]),
                p10=float(p["p10_kwh"]),
                p50=float(p["p50_kwh"]),
                p90=float(p["p90_kwh"]),
                kind=p.get("kind", "forecast"),
            )
            for p in data.get("points") or []
        ]
        points.sort(key=lambda p: p.start)
        return Forecast(
            target=data.get("target", target),
            state=data.get("state", "unknown"),
            points=points,
            models=data.get("models") or [],
        )
