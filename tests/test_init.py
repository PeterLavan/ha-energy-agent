"""Tests for energy agent: config flow, setup and sensor values."""

from datetime import datetime, timedelta, timezone

from freezegun.api import FrozenDateTimeFactory
from homeassistant import config_entries
from homeassistant.const import CONF_API_KEY
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.helpers.selector import TextSelectorType
from pytest_homeassistant_custom_component.common import MockConfigEntry, async_fire_time_changed

from custom_components.energy_agent.const import DOMAIN

API = "https://app.energy-agent.at/api"
CID = "11111111-1111-1111-1111-111111111111"
WHOAMI = {
    "authenticated": True,
    "user": {"id": "u1", "email": "x@example.com", "role": "member", "tenant_id": "t1", "tenant_name": "Test EG"},
    "api_key": {"id": "k1", "name": "ha", "key_prefix": "ea_ab", "created_at": "2026-12-01T00:00:00Z", "last_used_at": None},
}
NOW = datetime(2026, 12, 21, 11, 7, tzinfo=timezone.utc)  # 12:07 Vienna


def _assert_key_is_masked(result):
    assert result["data_schema"].schema[CONF_API_KEY].config["type"] == TextSelectorType.PASSWORD


def _points(start: datetime, n: int, kwh: float):
    return [
        {"timestamp": (start + timedelta(minutes=15 * i)).isoformat().replace("+00:00", "Z"),
         "p10_kwh": kwh / 2, "p50_kwh": kwh, "p90_kwh": kwh * 2, "kind": "forecast"}
        for i in range(n)
    ]


def _mock(aioclient_mock):
    aioclient_mock.get(f"{API}/v0/whoami", json=WHOAMI)
    aioclient_mock.get(f"{API}/v0/communities", json=[{"id": CID, "name": "Sonnen EG", "short_name": None}])
    # Vienna midnight 2026-12-21 = 2026-12-20T23:00Z; 3 days of points
    start = datetime(2026, 12, 20, 23, 0, tzinfo=timezone.utc)
    aioclient_mock.get(
        f"{API}/v0/communities/{CID}/forecast?target=generation",
        json={"community_id": CID, "target": "generation", "state": "healthy",
              "start_ts": "x", "end_ts": "y", "points": _points(start, 96 * 2, 0.5), "models": []},
    )
    aioclient_mock.get(
        f"{API}/v0/communities/{CID}/forecast?target=consumption", status=404,
        json={"error_code": "FORECAST_NOT_CONFIGURED", "message": "no"},
    )


async def test_flow_and_sensors(hass: HomeAssistant, aioclient_mock, freezer: FrozenDateTimeFactory, hass_client):
    await hass.config.async_set_time_zone("Europe/Vienna")
    freezer.move_to(NOW)
    _mock(aioclient_mock)

    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": config_entries.SOURCE_USER})
    assert result["type"] is FlowResultType.FORM
    _assert_key_is_masked(result)
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {CONF_API_KEY: " ea_secret "})
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == "energy agent (Test EG)"
    assert result["data"] == {CONF_API_KEY: "ea_secret"}
    await hass.async_block_till_done()

    # forecast called with a window and the key header
    fc_calls = [c for c in aioclient_mock.mock_calls if "forecast" in str(c[1])]
    assert fc_calls and "start_ts" in str(fc_calls[0][1])
    assert fc_calls[0][3]["X-API-Key"] == "ea_secret"

    states = {s.entity_id: s for s in hass.states.async_all("sensor")}
    print(sorted(states))
    assert not any("verbrauch" in e or "consumption" in e for e in states)  # not configured
    power = next(s for e, s in states.items() if e.endswith("_now"))
    assert float(power.state) == 2.0  # 0.5 kWh / 15 min
    assert power.attributes["p90"] == 4.0
    assert power.attributes["forecast"][0]["datetime"].startswith("2026-12-21T12:00")
    # the full curve must stay out of the recorder (16 KB attribute limit)
    assert "forecast" in power.state_info["unrecorded_attributes"]
    today = next(s for e, s in states.items() if e.endswith("_today"))
    assert float(today.state) == 48.0  # 96 * 0.5
    tomorrow = next(s for e, s in states.items() if e.endswith("_tomorrow"))
    assert float(tomorrow.state) == 48.0
    remaining = next(s for e, s in states.items() if "rest_of_today" in e)
    assert float(remaining.state) == 24.0  # 12:00..24:00 = 48 intervals
    status = next(s for e, s in states.items() if e.endswith("_status"))
    assert status.state == "healthy"

    # the forecast card is served and loaded in the frontend
    client = await hass_client()
    resp = await client.get("/energy_agent/energy-agent-card.js")
    assert resp.status == 200
    assert "energy-agent-card" in await resp.text()
    from homeassistant.components.frontend import DATA_EXTRA_MODULE_URL
    assert any("energy-agent-card.js?v=" in u for u in hass.data[DATA_EXTRA_MODULE_URL].urls)

    # recomputed at next interval boundary without new data
    freezer.move_to(datetime(2026, 12, 21, 11, 15, 2, tzinfo=timezone.utc))
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    assert float(hass.states.get(remaining.entity_id).state) == 23.5


async def test_invalid_key(hass: HomeAssistant, aioclient_mock):
    aioclient_mock.get(f"{API}/v0/whoami", status=401, json={"error_code": "INVALID_API_KEY", "message": "bad"})
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": config_entries.SOURCE_USER})
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {CONF_API_KEY: "ea_bad"})
    assert result["errors"] == {"base": "invalid_auth"}


async def test_auth_failure_starts_reauth(hass: HomeAssistant, aioclient_mock):
    aioclient_mock.get(f"{API}/v0/communities", status=401, json={"error_code": "INVALID_API_KEY", "message": "bad"})
    entry = MockConfigEntry(domain=DOMAIN, unique_id="u1", data={CONF_API_KEY: "ea_old"})
    entry.add_to_hass(hass)
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert entry.state is config_entries.ConfigEntryState.SETUP_ERROR
    flow = next(f for f in hass.config_entries.flow.async_progress() if f["context"]["source"] == "reauth")
    result = await hass.config_entries.flow.async_configure(flow["flow_id"])
    assert result["step_id"] == "reauth_confirm"
    _assert_key_is_masked(result)
