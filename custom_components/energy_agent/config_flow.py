"""Config flow for energy agent."""

from __future__ import annotations

from collections.abc import Mapping
import logging
from typing import Any

import voluptuous as vol

from homeassistant.config_entries import ConfigFlow, ConfigFlowResult
from homeassistant.const import CONF_API_KEY
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.selector import TextSelector, TextSelectorConfig, TextSelectorType

from .api import EnergyAgentApi, EnergyAgentAuthError, EnergyAgentConnectionError, EnergyAgentError
from .const import DOMAIN

_LOGGER = logging.getLogger(__name__)

SCHEMA = vol.Schema(
    {vol.Required(CONF_API_KEY): TextSelector(TextSelectorConfig(type=TextSelectorType.PASSWORD))}
)


class EnergyAgentConfigFlow(ConfigFlow, domain=DOMAIN):
    VERSION = 1

    async def _validate(self, api_key: str) -> tuple[dict[str, Any] | None, dict[str, str]]:
        api = EnergyAgentApi(async_get_clientsession(self.hass), api_key)
        try:
            return await api.whoami(), {}
        except EnergyAgentAuthError:
            return None, {"base": "invalid_auth"}
        except EnergyAgentConnectionError:
            return None, {"base": "cannot_connect"}
        except EnergyAgentError:
            _LOGGER.exception("Unexpected API error")
            return None, {"base": "unknown"}

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            api_key = user_input[CONF_API_KEY].strip()
            info, errors = await self._validate(api_key)
            if info is not None:
                user = info.get("user", {})
                await self.async_set_unique_id(user.get("id"))
                self._abort_if_unique_id_configured()
                return self.async_create_entry(
                    title=f"energy agent ({user.get('tenant_name', '')})".replace(" ()", ""),
                    data={CONF_API_KEY: api_key},
                )
        return self.async_show_form(step_id="user", data_schema=SCHEMA, errors=errors)

    async def async_step_reauth(self, entry_data: Mapping[str, Any]) -> ConfigFlowResult:
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            api_key = user_input[CONF_API_KEY].strip()
            info, errors = await self._validate(api_key)
            if info is not None:
                await self.async_set_unique_id(info.get("user", {}).get("id"))
                self._abort_if_unique_id_mismatch(reason="wrong_account")
                return self.async_update_reload_and_abort(
                    self._get_reauth_entry(), data_updates={CONF_API_KEY: api_key}
                )
        return self.async_show_form(step_id="reauth_confirm", data_schema=SCHEMA, errors=errors)
