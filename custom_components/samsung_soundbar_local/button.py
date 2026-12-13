"""Button entities: channel reset, firmware check/start, network info refresh."""

from __future__ import annotations

from typing import Awaitable, Callable, List, Optional

from homeassistant.components.button import ButtonEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity import EntityCategory
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import Attr, DOMAIN, Feature
from .coordinator import SoundbarCoordinator


def build_buttons(coordinator: SoundbarCoordinator) -> List[ButtonEntity]:
    async def _reset_channels() -> None:
        await coordinator.sb.reset_channel_volumes()
        channels = coordinator.section(Feature.CHANNEL_VOLUME).get(Attr.CHANNEL_VOLUME)
        if isinstance(channels, list):
            coordinator.async_optimistic_update(
                Feature.CHANNEL_VOLUME,
                {
                    Attr.CHANNEL_VOLUME: [
                        {**ch, "value": 0} if isinstance(ch, dict) else ch
                        for ch in channels
                    ]
                },
            )

    async def _check_update() -> None:
        res = await coordinator.sb.check_update()
        if res:
            coordinator.async_optimistic_update(Feature.SW_UPDATE, res)

    async def _start_update() -> None:
        await coordinator.sb.start_update()

    async def _refresh_network() -> None:
        await coordinator.sb.request_network_info()

    return [
        _ActionButton(
            coordinator,
            "reset_channels",
            "Reset Channel Levels",
            "mdi:restore",
            _reset_channels,
        ),
        _ActionButton(
            coordinator,
            "check_update",
            "Check Firmware Update",
            "mdi:cloud-refresh-outline",
            _check_update,
            EntityCategory.DIAGNOSTIC,
        ),
        _ActionButton(
            coordinator,
            "start_update",
            "Start Firmware Update",
            "mdi:cellphone-arrow-down",
            _start_update,
            EntityCategory.CONFIG,
        ),
        _ActionButton(
            coordinator,
            "refresh_network_info",
            "Refresh Network Info",
            "mdi:lan-check",
            _refresh_network,
            EntityCategory.DIAGNOSTIC,
        ),
    ]


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    coord: SoundbarCoordinator = hass.data[DOMAIN][entry.entry_id]
    async_add_entities(build_buttons(coord))


class _ActionButton(CoordinatorEntity[SoundbarCoordinator], ButtonEntity):
    _attr_has_entity_name = True

    def __init__(
        self,
        coordinator: SoundbarCoordinator,
        slug: str,
        name: str,
        icon: str,
        action: Callable[[], Awaitable[None]],
        category: Optional[EntityCategory] = None,
    ) -> None:
        super().__init__(coordinator)
        self._slug = slug
        self._action = action
        self._attr_name = name
        self._attr_icon = icon
        self._attr_unique_id = f"{coordinator.device_id}_{slug}"
        self._attr_device_info = coordinator.device_info
        if category is not None:
            self._attr_entity_category = category

    async def async_press(self) -> None:
        await self._action()
