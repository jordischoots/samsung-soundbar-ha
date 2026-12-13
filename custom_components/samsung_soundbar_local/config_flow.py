"""Config flow for Samsung Soundbar (Local MSF)."""

from __future__ import annotations

import logging
from typing import Any, Dict, Optional
import uuid as uuid_lib

import voluptuous as vol

from homeassistant import config_entries
from homeassistant.const import CONF_HOST, CONF_NAME
from homeassistant.core import callback
from homeassistant.data_entry_flow import FlowResult

from .commands import Soundbar
from .const import (
    Attr,
    CONF_INSECURE_SSL,
    CONF_POLL_INTERVAL,
    CONF_TOKEN,
    CONF_UUID,
    DEFAULT_NAME,
    DEFAULT_POLL_INTERVAL,
    DOMAIN,
)
from .msf_client import SamsungSoundbarClient

_LOGGER = logging.getLogger(__name__)


class SamsungSoundbarLocalConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    """Handle config flow for Samsung Soundbar (Local MSF)."""

    VERSION = 1

    def __init__(self) -> None:
        self._discovered_host: Optional[str] = None
        self._discovered_name: Optional[str] = None

    async def async_step_user(
        self, user_input: Optional[Dict[str, Any]] = None
    ) -> FlowResult:
        errors: Dict[str, str] = {}
        if user_input is not None:
            host = user_input[CONF_HOST].strip()
            name = (user_input.get(CONF_NAME) or DEFAULT_NAME).strip()
            token = (user_input.get(CONF_TOKEN) or "").strip()
            client_uuid = (user_input.get(CONF_UUID) or "").strip() or str(uuid_lib.uuid4())
            insecure_ssl = bool(user_input.get(CONF_INSECURE_SSL, True))

            client = SamsungSoundbarClient(
                host,
                token=token or None,
                name="HomeAssistant",
                uuid=client_uuid,
                insecure_ssl=insecure_ssl,
            )
            unique_id = host
            try:
                await client.connect()
                sb = Soundbar(client)
                info = await sb.get_device_info()
                unique_id = (
                    info.get(Attr.HW_DUID)
                    or info.get(Attr.SERIAL)
                    or info.get(Attr.BLE_MAC)
                    or host
                )
                issued_token = client.token or token
                await client.close()
            except Exception as exc:
                _LOGGER.warning("Samsung Soundbar connect validation failed: %s", exc)
                await client.close()
                errors["base"] = "cannot_connect"
            else:
                await self.async_set_unique_id(unique_id)
                self._abort_if_unique_id_configured(updates={CONF_HOST: host})
                return self.async_create_entry(
                    title=name,
                    data={
                        CONF_HOST: host,
                        CONF_NAME: name,
                        CONF_TOKEN: issued_token,
                        CONF_UUID: client_uuid,
                        CONF_INSECURE_SSL: insecure_ssl,
                    },
                )

        default_host = self._discovered_host or ""
        default_name = self._discovered_name or DEFAULT_NAME
        schema = vol.Schema(
            {
                vol.Required(CONF_HOST, default=default_host): str,
                vol.Optional(CONF_NAME, default=default_name): str,
                vol.Required(CONF_TOKEN): str,
                vol.Optional(CONF_UUID, default=""): str,
                vol.Optional(CONF_INSECURE_SSL, default=True): bool,
            }
        )
        return self.async_show_form(step_id="user", data_schema=schema, errors=errors)

    async def async_step_zeroconf(self, discovery_info: Any) -> FlowResult:
        """Handle mDNS/zeroconf discovery (_samsungmsf._tcp.local.)."""
        host = getattr(discovery_info, "host", None)
        if host is None and isinstance(discovery_info, dict):
            host = discovery_info.get("host")
        props = getattr(discovery_info, "properties", None) or {}
        name = props.get("fn") or getattr(discovery_info, "name", None) or DEFAULT_NAME
        if not host:
            return self.async_abort(reason="no_host")
        self._discovered_host = str(host)
        self._discovered_name = str(name).split(".")[0]
        # Abort if any existing entry already targets this host
        for entry in self._async_current_entries():
            if entry.data.get(CONF_HOST) == self._discovered_host:
                return self.async_abort(reason="already_configured")
        self.context["title_placeholders"] = {"name": self._discovered_name}
        return await self.async_step_user()

    @staticmethod
    @callback
    def async_get_options_flow(
        config_entry: config_entries.ConfigEntry,
    ) -> SamsungSoundbarOptionsFlow:
        return SamsungSoundbarOptionsFlow()


class SamsungSoundbarOptionsFlow(config_entries.OptionsFlow):
    """Options flow for updating token, poll interval, and SSL verification."""

    async def async_step_init(
        self, user_input: Optional[Dict[str, Any]] = None
    ) -> FlowResult:
        if user_input is not None:
            return self.async_create_entry(title="", data=user_input)
        entry = self.config_entry
        return self.async_show_form(
            step_id="init",
            data_schema=vol.Schema(
                {
                    vol.Optional(
                        CONF_TOKEN,
                        default=entry.options.get(
                            CONF_TOKEN, entry.data.get(CONF_TOKEN, "")
                        ),
                    ): str,
                    vol.Optional(
                        CONF_POLL_INTERVAL,
                        default=entry.options.get(
                            CONF_POLL_INTERVAL, DEFAULT_POLL_INTERVAL
                        ),
                    ): vol.All(vol.Coerce(int), vol.Range(min=10, max=300)),
                    vol.Optional(
                        CONF_INSECURE_SSL,
                        default=entry.options.get(
                            CONF_INSECURE_SSL,
                            entry.data.get(CONF_INSECURE_SSL, True),
                        ),
                    ): bool,
                }
            ),
        )
