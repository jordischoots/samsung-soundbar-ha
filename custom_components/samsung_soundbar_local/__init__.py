"""Samsung Soundbar (Local MSF) Home Assistant integration."""

from __future__ import annotations

import logging
from typing import Any

import voluptuous as vol

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_HOST, CONF_NAME, Platform
from homeassistant.core import HomeAssistant, ServiceCall
from homeassistant.exceptions import ConfigEntryNotReady

from .const import (
    CONF_INSECURE_SSL,
    CONF_POLL_INTERVAL,
    CONF_TOKEN,
    CONF_UUID,
    DEFAULT_NAME,
    DEFAULT_POLL_INTERVAL,
    DOMAIN,
    Feature,
)
from .coordinator import SoundbarCoordinator
from .msf_client import SamsungSoundbarClient

_LOGGER = logging.getLogger(__name__)

PLATFORMS: list[Platform] = [
    Platform.MEDIA_PLAYER,
    Platform.SWITCH,
    Platform.NUMBER,
    Platform.SELECT,
    Platform.BUTTON,
    Platform.SENSOR,
]

SERVICE_SET_DEVICE_NAME = "set_device_name"
SERVICE_SET_CHANNEL_VOLUME = "set_channel_volume"
SERVICE_SET_EQ_BAND = "set_eq_band"
SERVICE_SET_GROUP_CONFIG = "set_group_config"
SERVICE_SEND_RAW_COMMAND = "send_raw_command"


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Set up Samsung Soundbar (Local MSF) from a config entry."""
    hass.data.setdefault(DOMAIN, {})

    host = entry.data[CONF_HOST]
    name = entry.data.get(CONF_NAME) or DEFAULT_NAME
    token = entry.options.get(CONF_TOKEN) or entry.data.get(CONF_TOKEN)
    client_uuid = entry.data.get(CONF_UUID)
    insecure_ssl = bool(
        entry.options.get(CONF_INSECURE_SSL, entry.data.get(CONF_INSECURE_SSL, True))
    )
    poll_interval = int(
        entry.options.get(CONF_POLL_INTERVAL, DEFAULT_POLL_INTERVAL)
    )

    client = SamsungSoundbarClient(
        host,
        token=token,
        name="HomeAssistant",
        uuid=client_uuid,
        insecure_ssl=insecure_ssl,
    )

    try:
        await client.connect()
    except Exception as exc:
        await client.close()
        raise ConfigEntryNotReady(f"Cannot connect to Samsung Soundbar {host}: {exc}") from exc

    coordinator = SoundbarCoordinator(
        hass, client, entry, poll_interval=poll_interval
    )
    await coordinator.async_start_listeners()
    try:
        await coordinator.async_config_entry_first_refresh()
    except Exception:
        await coordinator.async_shutdown()
        raise

    hass.data[DOMAIN][entry.entry_id] = coordinator
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    _async_register_services(hass)

    entry.async_on_unload(entry.add_update_listener(_async_update_listener))
    return True


async def _async_update_listener(hass: HomeAssistant, entry: ConfigEntry) -> None:
    await hass.config_entries.async_reload(entry.entry_id)


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Unload a config entry."""
    unload_ok = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    coordinator: SoundbarCoordinator | None = hass.data.get(DOMAIN, {}).pop(
        entry.entry_id, None
    )
    if coordinator is not None:
        await coordinator.async_shutdown()
    if not hass.data.get(DOMAIN):
        for svc in (
            SERVICE_SET_DEVICE_NAME,
            SERVICE_SET_CHANNEL_VOLUME,
            SERVICE_SET_EQ_BAND,
            SERVICE_SET_GROUP_CONFIG,
            SERVICE_SEND_RAW_COMMAND,
        ):
            if hass.services.has_service(DOMAIN, svc):
                hass.services.async_remove(DOMAIN, svc)
    return unload_ok


def _get_coordinator(hass: HomeAssistant, entry_id: str | None = None) -> SoundbarCoordinator:
    entries: dict[str, SoundbarCoordinator] = hass.data.get(DOMAIN, {})
    if entry_id and entry_id in entries:
        return entries[entry_id]
    if not entries:
        raise ValueError("No Samsung Soundbar entries configured")
    return next(iter(entries.values()))


def _async_register_services(hass: HomeAssistant) -> None:
    if hass.services.has_service(DOMAIN, SERVICE_SEND_RAW_COMMAND):
        return

    async def handle_set_device_name(call: ServiceCall) -> None:
        coord = _get_coordinator(hass, call.data.get("entry_id"))
        new_name = str(call.data["name"]).strip()
        await coord.sb.set_device_name(new_name)
        coord.async_optimistic_update(Feature.DEVICE_DETAIL, {"devicename": new_name})

    async def handle_set_channel_volume(call: ServiceCall) -> None:
        coord = _get_coordinator(hass, call.data.get("entry_id"))
        await coord.sb.set_channel_volume(str(call.data["channel"]), int(call.data["value"]))

    async def handle_set_eq_band(call: ServiceCall) -> None:
        coord = _get_coordinator(hass, call.data.get("entry_id"))
        idx = int(call.data["band_index"])
        val = max(-6, min(6, int(call.data["value"])))
        eq = coord.section(Feature.EQ)
        bands = list(eq.get("x.com.samsung.networkaudio.EQband") or ["0"] * 7)
        while len(bands) <= idx:
            bands.append("0")
        bands[idx] = str(val)
        await coord.sb.set_eq_bands(bands)
        coord.async_optimistic_update(
            Feature.EQ,
            {"x.com.samsung.networkaudio.EQname": "CUSTOM", "x.com.samsung.networkaudio.EQband": bands},
        )

    async def handle_set_group_config(call: ServiceCall) -> None:
        coord = _get_coordinator(hass, call.data.get("entry_id"))
        await coord.sb.set_group_config(dict(call.data["config"]))

    async def handle_send_raw(call: ServiceCall) -> None:
        coord = _get_coordinator(hass, call.data.get("entry_id"))
        await coord.client.send_raw(
            str(call.data["feature"]),
            str(call.data["command_type"]),
            dict(call.data.get("payload") or {}),
            expect_payload=bool(call.data.get("expect_payload", False)),
        )

    hass.services.async_register(
        DOMAIN,
        SERVICE_SET_DEVICE_NAME,
        handle_set_device_name,
        schema=vol.Schema({vol.Required("name"): str, vol.Optional("entry_id"): str}),
    )
    hass.services.async_register(
        DOMAIN,
        SERVICE_SET_CHANNEL_VOLUME,
        handle_set_channel_volume,
        schema=vol.Schema(
            {
                vol.Required("channel"): str,
                vol.Required("value"): vol.All(vol.Coerce(int), vol.Range(min=-6, max=6)),
                vol.Optional("entry_id"): str,
            }
        ),
    )
    hass.services.async_register(
        DOMAIN,
        SERVICE_SET_EQ_BAND,
        handle_set_eq_band,
        schema=vol.Schema(
            {
                vol.Required("band_index"): vol.All(vol.Coerce(int), vol.Range(min=0, max=6)),
                vol.Required("value"): vol.All(vol.Coerce(int), vol.Range(min=-6, max=6)),
                vol.Optional("entry_id"): str,
            }
        ),
    )
    hass.services.async_register(
        DOMAIN,
        SERVICE_SET_GROUP_CONFIG,
        handle_set_group_config,
        schema=vol.Schema({vol.Required("config"): dict, vol.Optional("entry_id"): str}),
    )
    hass.services.async_register(
        DOMAIN,
        SERVICE_SEND_RAW_COMMAND,
        handle_send_raw,
        schema=vol.Schema(
            {
                vol.Required("feature"): str,
                vol.Required("command_type"): str,
                vol.Optional("payload", default={}): dict,
                vol.Optional("expect_payload", default=False): bool,
                vol.Optional("entry_id"): str,
            }
        ),
    )
