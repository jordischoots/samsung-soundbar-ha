"""Sensor entities: audio codec, firmware, Q-Symphony, subwoofer link, mic, update, network, connections, group."""

from __future__ import annotations

from typing import Any, Callable, Dict, List, Optional

from homeassistant.components.sensor import SensorEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity import EntityCategory
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import Attr, DOMAIN, Feature
from .coordinator import SoundbarCoordinator


def _qsymphony_state(coord: SoundbarCoordinator) -> Optional[str]:
    sym = coord.section(Feature.SYMPHONY)
    if not sym:
        return None
    cfg = sym.get(Attr.SYMPHONY_CONFIG) if isinstance(sym.get(Attr.SYMPHONY_CONFIG), dict) else {}
    status = cfg.get("status")
    supported = sym.get(Attr.IS_SUPPORTED)
    if status and str(status).lower() not in ("off", "none"):
        return f"Active ({status})"
    if supported:
        return "Supported (Off)"
    return "Unsupported"


def _last_connections_state(coord: SoundbarCoordinator) -> Optional[str]:
    conns = coord.section(Feature.LAST_CONNECTIONS).get(Attr.LAST_CONNECTIONS)
    if not isinstance(conns, list) or not conns:
        return None
    active = [c.get("connectionType") for c in conns if isinstance(c, dict) and c.get("status") == 1]
    if active:
        return ", ".join(str(a) for a in active if a)
    return f"{len(conns)} inputs"


def build_sensors(coordinator: SoundbarCoordinator) -> List[SensorEntity]:
    return [
        _LambdaSensor(
            coordinator,
            "codec",
            "Audio Codec",
            "mdi:waveform",
            lambda c: c.section(Feature.PLAYER_INFO).get("codecinfo"),
            lambda c: {
                "provider": c.section(Feature.MUSIC_INFO).get(Attr.MUSIC_INFO_PROVIDER) or None,
                "playback_mode": c.section(Feature.MEDIA_PLAYBACK).get(Attr.MEDIA_MODES),
            },
        ),
        _LambdaSensor(
            coordinator,
            "subwoofer_connection",
            "Subwoofer Connection",
            "mdi:speaker-wireless",
            lambda c: c.section(Feature.WOOFER).get(Attr.WOOFER_CONNECTION),
            lambda c: {"idset": c.section(Feature.WOOFER).get(Attr.WOOFER_IDSET)},
            EntityCategory.DIAGNOSTIC,
        ),
        _LambdaSensor(
            coordinator,
            "q_symphony",
            "Q-Symphony",
            "mdi:television-speaker",
            _qsymphony_state,
            lambda c: {
                "symphony_status": c.section(Feature.SYMPHONY).get(Attr.SYMPHONY_STATUS),
                "configuration": c.section(Feature.SYMPHONY).get(Attr.SYMPHONY_CONFIG),
            },
            EntityCategory.DIAGNOSTIC,
        ),
        _LambdaSensor(
            coordinator,
            "firmware",
            "Firmware",
            "mdi:chip",
            lambda c: (
                c.section(Feature.SW_UPDATE).get(Attr.UPDATE_VERSION)
                or c.section(Feature.VERSION_INFO).get(Attr.MICOM_VERSION)
            ),
            lambda c: {
                "micom_version": c.section(Feature.VERSION_INFO).get(Attr.MICOM_VERSION),
                "dial_version": c.section(Feature.VERSION_INFO).get(Attr.DIAL_VERSION),
                "update_available": c.section(Feature.SW_UPDATE).get(Attr.UPDATE_AVAILABLE),
                "update_status": c.section(Feature.SW_UPDATE).get(Attr.UPDATE_STATUS),
                "update_progress": c.section(Feature.SW_UPDATE).get(Attr.UPDATE_PROGRESS),
                "serial": c.section(Feature.DEVICE_INFO).get(Attr.SERIAL),
                "hw_duid": c.section(Feature.DEVICE_INFO).get(Attr.HW_DUID),
            },
            EntityCategory.DIAGNOSTIC,
        ),
        _LambdaSensor(
            coordinator,
            "mic_status",
            "Built-in Mic",
            "mdi:microphone",
            lambda c: (
                "Supported"
                if c.section(Feature.MIC).get(Attr.MIC_SUPPORT)
                else ("Not Supported" if Feature.MIC in (c.data or {}) else None)
            ),
            lambda c: dict(c.section(Feature.MIC)),
            EntityCategory.DIAGNOSTIC,
        ),
        _LambdaSensor(
            coordinator,
            "network_info",
            "Network Info",
            "mdi:wifi",
            lambda c: c.section(Feature.NETWORK_INFO).get("ssid") or c.host,
            lambda c: {
                "host": c.host,
                "ble_mac": c.section(Feature.DEVICE_INFO).get(Attr.BLE_MAC),
                "bt_mac": c.section(Feature.DEVICE_INFO).get(Attr.BT_MAC),
                "p2p_mac": c.section(Feature.DEVICE_INFO).get(Attr.P2P_MAC),
                "network_payload": c.section(Feature.NETWORK_INFO),
            },
            EntityCategory.DIAGNOSTIC,
        ),
        _LambdaSensor(
            coordinator,
            "last_connections",
            "Active Inputs",
            "mdi:hdmi-port",
            _last_connections_state,
            lambda c: {
                "connections": c.section(Feature.LAST_CONNECTIONS).get(Attr.LAST_CONNECTIONS) or []
            },
            EntityCategory.DIAGNOSTIC,
        ),
        _LambdaSensor(
            coordinator,
            "group_info",
            "Speaker Group",
            "mdi:speaker-multiple",
            lambda c: c.section(Feature.GROUP_INFO).get("configuration"),
            lambda c: dict(c.section(Feature.GROUP_INFO)),
            EntityCategory.DIAGNOSTIC,
        ),
    ]


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    coord: SoundbarCoordinator = hass.data[DOMAIN][entry.entry_id]
    async_add_entities(build_sensors(coord))


class _LambdaSensor(CoordinatorEntity[SoundbarCoordinator], SensorEntity):
    _attr_has_entity_name = True

    def __init__(
        self,
        coordinator: SoundbarCoordinator,
        slug: str,
        name: str,
        icon: str,
        value_fn: Callable[[SoundbarCoordinator], Any],
        attrs_fn: Optional[Callable[[SoundbarCoordinator], Dict[str, Any]]] = None,
        category: Optional[EntityCategory] = None,
    ) -> None:
        super().__init__(coordinator)
        self._slug = slug
        self._value_fn = value_fn
        self._attrs_fn = attrs_fn
        self._attr_name = name
        self._attr_icon = icon
        self._attr_unique_id = f"{coordinator.device_id}_{slug}"
        self._attr_device_info = coordinator.device_info
        if category is not None:
            self._attr_entity_category = category

    @property
    def native_value(self) -> Optional[str]:
        val = self._value_fn(self.coordinator)
        return str(val) if val is not None and val != "" else None

    @property
    def extra_state_attributes(self) -> Dict[str, Any]:
        if self._attrs_fn is None:
            return {}
        return self._attrs_fn(self.coordinator)
