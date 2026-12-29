"""Config flow: the feeder's address (readsb's data folder is found), reconfigure, options."""

from __future__ import annotations

import logging
from typing import Any
from urllib.parse import urlsplit

from homeassistant.config_entries import ConfigFlow, ConfigFlowResult, OptionsFlowWithReload
from homeassistant.const import CONF_HOST
from homeassistant.core import callback
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.selector import (
    NumberSelector,
    NumberSelectorConfig,
    NumberSelectorMode,
)
import voluptuous as vol

from .api import FeederConnectionError, FeederData, FeederNotFound, find_feeder
from .const import (
    CONF_DATA_URL,
    CONF_SCAN_INTERVAL,
    DEFAULT_SCAN_INTERVAL,
    DOMAIN,
    MAX_SCAN_INTERVAL,
    MIN_SCAN_INTERVAL,
)

_LOGGER = logging.getLogger(__name__)


def unique_id(data_url: str) -> str:
    """The entry's ID: host, port and path of the data folder; changes with the address."""
    parts = urlsplit(data_url)
    return f"{parts.netloc.lower()}{parts.path.rstrip('/')}"


def title(data_url: str, data: FeederData) -> str:
    """The agent's host name, else the address."""
    host = (data.agent or {}).get("host_name")
    return host if isinstance(host, str) and host else urlsplit(data_url).hostname or data_url


class FeederConfigFlow(ConfigFlow, domain=DOMAIN):
    """Add a feeder."""

    VERSION = 2

    @staticmethod
    @callback
    def async_get_options_flow(config_entry) -> FeederOptionsFlow:
        """Options: poll interval."""
        return FeederOptionsFlow()

    async def _probe(self, host: str) -> tuple[str | None, FeederData | None, dict[str, str]]:
        """Find readsb's data folder; return its URL, the first poll and any form errors."""
        try:
            client, data = await find_feeder(async_get_clientsession(self.hass), host)
        except FeederConnectionError:
            return None, None, {"base": "cannot_connect"}
        except FeederNotFound:
            return None, None, {"base": "not_readsb"}
        except Exception:
            _LOGGER.exception("Unexpected error talking to %s", host)
            return None, None, {"base": "unknown"}
        return client.data_url, data, {}

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Address typed in by hand."""
        errors: dict[str, str] = {}
        if user_input is not None:
            data_url, data, errors = await self._probe(user_input[CONF_HOST])
            if data_url and data:
                await self.async_set_unique_id(unique_id(data_url))
                self._abort_if_unique_id_configured()
                return self.async_create_entry(
                    title=title(data_url, data),
                    data={CONF_HOST: user_input[CONF_HOST], CONF_DATA_URL: data_url},
                )
        schema = vol.Schema(
            {vol.Required(CONF_HOST, default=(user_input or {}).get(CONF_HOST, "")): str}
        )
        return self.async_show_form(step_id="user", data_schema=schema, errors=errors)

    async def async_step_reconfigure(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Point an entry at the feeder's new address."""
        entry = self._get_reconfigure_entry()
        errors: dict[str, str] = {}
        if user_input is not None:
            data_url, data, errors = await self._probe(user_input[CONF_HOST])
            if data_url and data:
                new_id = unique_id(data_url)
                other = await self.async_set_unique_id(new_id)
                if other and other.entry_id != entry.entry_id:
                    return self.async_abort(reason="already_configured")
                return self.async_update_reload_and_abort(
                    entry,
                    unique_id=new_id,
                    data={CONF_HOST: user_input[CONF_HOST], CONF_DATA_URL: data_url},
                )
        schema = vol.Schema(
            {
                vol.Required(
                    CONF_HOST, default=(user_input or {}).get(CONF_HOST, entry.data[CONF_HOST])
                ): str
            }
        )
        return self.async_show_form(step_id="reconfigure", data_schema=schema, errors=errors)


class FeederOptionsFlow(OptionsFlowWithReload):
    """Poll interval."""

    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """One form."""
        if user_input is not None:
            return self.async_create_entry(data=user_input)
        current = self.config_entry.options.get(CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL)
        schema = vol.Schema(
            {
                vol.Required(CONF_SCAN_INTERVAL, default=current): vol.All(
                    NumberSelector(
                        NumberSelectorConfig(
                            min=MIN_SCAN_INTERVAL,
                            max=MAX_SCAN_INTERVAL,
                            step=5,
                            unit_of_measurement="s",
                            mode=NumberSelectorMode.BOX,
                        )
                    ),
                    vol.Coerce(int),
                )
            }
        )
        return self.async_show_form(step_id="init", data_schema=schema)
