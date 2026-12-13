"""Switch entities for Samsung Soundbar (Local MSF)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Awaitable, Callable, List, Optional

from homeassistant.components.switch import SwitchEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity import EntityCategory
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .commands import coerce_bool
from .const import Attr, DOMAIN, Feature
from .coordinator import SoundbarCoordinator


@dataclass(frozen=True)
class _SwitchSpec:
    slug: str
    name: str
    icon: str
    feature: str
    attr_key: str
    setter_name: str
    optimistic_on: Any = 1
    optimistic_off: Any = 0
    category: Optional[EntityCategory] = None


SWITCH_SPECS: tuple[_SwitchSpec, ...] = (
    _SwitchSpec(
        "night_mode",
        "Night Mode",
        "mdi:weather-night",
        Feature.ADVANCEDAUDIO,
        Attr.NIGHTMODE,
        "set_night_mode",
    ),
    _SwitchSpec(
        "bass_boost",
        "Bass Boost",
        "mdi:speaker-wireless",
        Feature.ADVANCEDAUDIO,
        Attr.BASSBOOST,
        "set_bass_boost",
    ),
    _SwitchSpec(
        "moderate_bass",
        "Moderate Bass",
        "mdi:volume-medium",
        Feature.ADVANCEDAUDIO,
        Attr.MODERATEBASS,
        "set_moderate_bass",
    ),
    _SwitchSpec(
        "voice_amplifier",
        "Voice Enhancement",
        "mdi:account-voice",
        Feature.ADVANCEDAUDIO,
        Attr.VOICE_AMPLIFIER,
        "set_voice_amplifier",
    ),
    _SwitchSpec(
        "virtual",
        "Virtual Surround",
        "mdi:surround-sound",
        Feature.ADVANCEDAUDIO,
        Attr.VIRTUAL,
        "set_virtual",
    ),
    _SwitchSpec(
        "spacefit_sound",
        "SpaceFit Sound Pro",
        "mdi:auto-fix",
        Feature.SPACEFIT_SOUND,
        Attr.SPACEFIT_SOUND,
        "set_space_fit",
    ),
    _SwitchSpec(
        "active_voice_amplifier",
        "Active Voice Amplifier",
        "mdi:microphone-settings",
        Feature.ACTIVE_VOICE_AMPLIFIER,
        Attr.ACTIVE_VOICE_AMPLIFIER,
        "set_active_voice_amplifier",
    ),
    _SwitchSpec(
        "voice_guide",
        "Voice Guide",
        "mdi:comment-processing-outline",
        Feature.AUDIO_PROMPT,
        Attr.AUDIO_PROMPT,
        "set_voice_guide",
        optimistic_on=True,
        optimistic_off=False,
        category=EntityCategory.CONFIG,
    ),
    _SwitchSpec(
        "bt_pairing_mode",
        "Bluetooth Pairing",
        "mdi:bluetooth-connect",
        Feature.BT_PAIRING_MODE,
        Attr.PAIRING_MODE,
        "set_bt_pairing_mode",
        optimistic_on=True,
        optimistic_off=False,
    ),
    _SwitchSpec(
        "auto_update",
        "Auto Update",
        "mdi:update",
        Feature.AUTO_UPDATE,
        Attr.AUTO_UPDATE,
        "set_auto_update",
        optimistic_on="on",
        optimistic_off="off",
        category=EntityCategory.CONFIG,
    ),
    _SwitchSpec(
        "google_tos",
        "Chromecast Agreement",
        "mdi:cast",
        Feature.GOOGLE_SUPPORT,
        Attr.GOOGLE_TOS,
        "set_google_tos",
        category=EntityCategory.CONFIG,
    ),
    _SwitchSpec(
        "google_usage_report",
        "Chromecast Usage Report",
        "mdi:chart-box-outline",
        Feature.GOOGLE_SUPPORT,
        Attr.GOOGLE_USAGE,
        "set_google_usage_report",
        category=EntityCategory.CONFIG,
    ),
)


def build_switches(coordinator: SoundbarCoordinator) -> List[SamsungSoundbarSwitch]:
    return [SamsungSoundbarSwitch(coordinator, spec) for spec in SWITCH_SPECS]


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    coord: SoundbarCoordinator = hass.data[DOMAIN][entry.entry_id]
    async_add_entities(build_switches(coord))


class SamsungSoundbarSwitch(CoordinatorEntity[SoundbarCoordinator], SwitchEntity):
    """Switch entity backed by an MSF feature attribute."""

    _attr_has_entity_name = True

    def __init__(self, coordinator: SoundbarCoordinator, spec: _SwitchSpec) -> None:
        super().__init__(coordinator)
        self._spec = spec
        self._slug = spec.slug
        self._attr_name = spec.name
        self._attr_icon = spec.icon
        self._attr_unique_id = f"{coordinator.device_id}_{spec.slug}"
        self._attr_device_info = coordinator.device_info
        if spec.category is not None:
            self._attr_entity_category = spec.category

    @property
    def is_on(self) -> Optional[bool]:
        raw = self.coordinator.section(self._spec.feature).get(self._spec.attr_key)
        return coerce_bool(raw)

    async def async_turn_on(self, **kwargs: Any) -> None:
        setter: Callable[[bool], Awaitable[None]] = getattr(
            self.coordinator.sb, self._spec.setter_name
        )
        await setter(True)
        self.coordinator.async_optimistic_update(
            self._spec.feature, {self._spec.attr_key: self._spec.optimistic_on}
        )

    async def async_turn_off(self, **kwargs: Any) -> None:
        setter: Callable[[bool], Awaitable[None]] = getattr(
            self.coordinator.sb, self._spec.setter_name
        )
        await setter(False)
        self.coordinator.async_optimistic_update(
            self._spec.feature, {self._spec.attr_key: self._spec.optimistic_off}
        )
