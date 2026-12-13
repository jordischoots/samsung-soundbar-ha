"""Select entities: EQ preset mode and Voice Guide language."""

from __future__ import annotations

from typing import List, Optional

from homeassistant.components.select import SelectEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity import EntityCategory
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import Attr, DOMAIN, Feature
from .coordinator import SoundbarCoordinator


def build_selects(coordinator: SoundbarCoordinator) -> List[SelectEntity]:
    entities: List[SelectEntity] = [
        _EqModeSelect(coordinator),
        _VoiceGuideLanguageSelect(coordinator),
    ]
    va = coordinator.section(Feature.VA_SUPPORT)
    if va.get(Attr.VA_SUPPORT):
        entities.append(_DefaultVaSelect(coordinator))
    return entities


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    coord: SoundbarCoordinator = hass.data[DOMAIN][entry.entry_id]
    async_add_entities(build_selects(coord))


class _BaseSoundbarSelect(CoordinatorEntity[SoundbarCoordinator], SelectEntity):
    _attr_has_entity_name = True

    def __init__(self, coordinator: SoundbarCoordinator, slug: str, name: str, icon: str) -> None:
        super().__init__(coordinator)
        self._slug = slug
        self._attr_name = name
        self._attr_icon = icon
        self._attr_unique_id = f"{coordinator.device_id}_{slug}"
        self._attr_device_info = coordinator.device_info


class _EqModeSelect(_BaseSoundbarSelect):
    def __init__(self, coordinator: SoundbarCoordinator) -> None:
        super().__init__(coordinator, "eq_mode", "EQ Preset", "mdi:equalizer")

    @property
    def options(self) -> List[str]:
        supported = self.coordinator.section(Feature.EQ).get(Attr.SUPPORTED_LIST)
        opts = [str(o) for o in supported] if isinstance(supported, list) and supported else ["NONE", "POP", "JAZZ", "CLASSIC"]
        if "CUSTOM" not in opts:
            opts.append("CUSTOM")
        cur = self.current_option
        if cur and cur not in opts:
            opts.append(cur)
        return opts

    @property
    def current_option(self) -> Optional[str]:
        val = self.coordinator.section(Feature.EQ).get(Attr.EQ_NAME)
        return str(val) if val else None

    async def async_select_option(self, option: str) -> None:
        await self.coordinator.sb.set_eq_mode(option)
        self.coordinator.async_optimistic_update(Feature.EQ, {Attr.EQ_NAME: option})


class _VoiceGuideLanguageSelect(_BaseSoundbarSelect):
    _attr_entity_category = EntityCategory.CONFIG

    def __init__(self, coordinator: SoundbarCoordinator) -> None:
        super().__init__(
            coordinator, "voice_guide_language", "Voice Guide Language", "mdi:translate"
        )

    @property
    def options(self) -> List[str]:
        supported = self.coordinator.section(Feature.AUDIO_PROMPT).get(Attr.SUPPORTED_LIST)
        opts = (
            [str(o) for o in supported]
            if isinstance(supported, list) and supported
            else ["ENG", "DEU", "FRA", "KOR", "SPA", "ENG_UK", "ITA"]
        )
        cur = self.current_option
        if cur and cur not in opts:
            opts.append(cur)
        return opts

    @property
    def current_option(self) -> Optional[str]:
        val = self.coordinator.section(Feature.AUDIO_PROMPT).get(Attr.LANGUAGE)
        return str(val) if val else None

    async def async_select_option(self, option: str) -> None:
        await self.coordinator.sb.set_voice_guide_language(option)
        self.coordinator.async_optimistic_update(
            Feature.AUDIO_PROMPT, {Attr.LANGUAGE: option}
        )


class _DefaultVaSelect(_BaseSoundbarSelect):
    _attr_entity_category = EntityCategory.CONFIG

    def __init__(self, coordinator: SoundbarCoordinator) -> None:
        super().__init__(coordinator, "default_va", "Default Voice Assistant", "mdi:assistant")

    @property
    def options(self) -> List[str]:
        supported = self.coordinator.section(Feature.VA_SUPPORT).get(Attr.SUPPORTED_VA)
        return [str(o) for o in supported] if isinstance(supported, list) and supported else ["none"]

    @property
    def current_option(self) -> Optional[str]:
        val = self.coordinator.section(Feature.VA_SUPPORT).get(Attr.DEFAULT_VA)
        return str(val) if val else "none"

    async def async_select_option(self, option: str) -> None:
        await self.coordinator.sb.set_default_va(option)
        self.coordinator.async_optimistic_update(
            Feature.VA_SUPPORT, {Attr.DEFAULT_VA: option}
        )
