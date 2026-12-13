"""Number entities: subwoofer, tone bass/treble, audio sync, 7-band EQ, per-channel speaker levels."""

from __future__ import annotations

from typing import Any, List, Optional

from homeassistant.components.number import NumberEntity, NumberMode
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .commands import coerce_int
from .const import Attr, CHANNEL_LABELS, DOMAIN, EQ_BAND_LABELS, Feature
from .coordinator import SoundbarCoordinator


def build_numbers(coordinator: SoundbarCoordinator) -> List[NumberEntity]:
    entities: List[NumberEntity] = [
        _WooferNumber(coordinator),
        _ToneNumber(coordinator, "tone_bass", "Bass", Attr.BASS, "set_tone_bass", "mdi:speaker"),
        _ToneNumber(coordinator, "tone_treble", "Treble", Attr.TREBLE, "set_tone_treble", "mdi:sine-wave"),
        _AudioSyncNumber(coordinator),
    ]

    # 7-band EQ sliders (150Hz .. 10kHz)
    eq_bands = coordinator.section(Feature.EQ).get(Attr.EQ_BAND)
    band_count = len(eq_bands) if isinstance(eq_bands, list) and eq_bands else len(EQ_BAND_LABELS)
    for idx in range(min(band_count, len(EQ_BAND_LABELS))):
        slug_suffix, label = EQ_BAND_LABELS[idx]
        entities.append(_EqBandNumber(coordinator, idx, f"eq_{slug_suffix}", label))

    # Dynamic per-channel speaker volumes from live Q990F channelVolume list
    channels = coordinator.section(Feature.CHANNEL_VOLUME).get(Attr.CHANNEL_VOLUME)
    if isinstance(channels, list) and channels:
        for ch in channels:
            if isinstance(ch, dict) and ch.get("name"):
                ch_name = str(ch["name"])
                entities.append(_ChannelVolumeNumber(coordinator, ch_name))
    else:
        for ch_name in CHANNEL_LABELS:
            entities.append(_ChannelVolumeNumber(coordinator, ch_name))

    return entities


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    coord: SoundbarCoordinator = hass.data[DOMAIN][entry.entry_id]
    async_add_entities(build_numbers(coord))


class _BaseSoundbarNumber(CoordinatorEntity[SoundbarCoordinator], NumberEntity):
    _attr_has_entity_name = True
    _attr_mode = NumberMode.SLIDER

    def __init__(self, coordinator: SoundbarCoordinator, slug: str, name: str, icon: str) -> None:
        super().__init__(coordinator)
        self._slug = slug
        self._attr_name = name
        self._attr_icon = icon
        self._attr_unique_id = f"{coordinator.device_id}_{slug}"
        self._attr_device_info = coordinator.device_info


class _WooferNumber(_BaseSoundbarNumber):
    _attr_native_min_value = -12.0
    _attr_native_max_value = 6.0
    _attr_native_step = 1.0
    _attr_native_unit_of_measurement = "dB"

    def __init__(self, coordinator: SoundbarCoordinator) -> None:
        super().__init__(coordinator, "woofer", "Subwoofer Level", "mdi:speaker-multiple")

    @property
    def native_value(self) -> Optional[float]:
        v = coerce_int(self.coordinator.section(Feature.WOOFER).get(Attr.WOOFER))
        return float(v) if v is not None else None

    async def async_set_native_value(self, value: float) -> None:
        lvl = int(round(value))
        await self.coordinator.sb.set_woofer(lvl)
        self.coordinator.async_optimistic_update(Feature.WOOFER, {Attr.WOOFER: lvl})


class _ToneNumber(_BaseSoundbarNumber):
    _attr_native_min_value = -6.0
    _attr_native_max_value = 6.0
    _attr_native_step = 1.0
    _attr_native_unit_of_measurement = "dB"

    def __init__(
        self,
        coordinator: SoundbarCoordinator,
        slug: str,
        name: str,
        attr_key: str,
        setter_name: str,
        icon: str,
    ) -> None:
        super().__init__(coordinator, slug, name, icon)
        self._attr_key = attr_key
        self._setter_name = setter_name

    @property
    def native_value(self) -> Optional[float]:
        v = coerce_int(self.coordinator.section(Feature.TONE).get(self._attr_key))
        return float(v) if v is not None else None

    async def async_set_native_value(self, value: float) -> None:
        lvl = int(round(value))
        await getattr(self.coordinator.sb, self._setter_name)(lvl)
        self.coordinator.async_optimistic_update(Feature.TONE, {self._attr_key: lvl})


class _AudioSyncNumber(_BaseSoundbarNumber):
    _attr_native_min_value = 0.0
    _attr_native_max_value = 300.0
    _attr_native_step = 25.0
    _attr_native_unit_of_measurement = "ms"

    def __init__(self, coordinator: SoundbarCoordinator) -> None:
        super().__init__(coordinator, "audio_sync", "Audio Sync", "mdi:av-timer")

    @property
    def native_value(self) -> Optional[float]:
        v = coerce_int(self.coordinator.section(Feature.AUDIOSYNC).get(Attr.AUDIOSYNC))
        return float(v) if v is not None else None

    async def async_set_native_value(self, value: float) -> None:
        ms = int(round(value))
        await self.coordinator.sb.set_audio_sync(ms)
        self.coordinator.async_optimistic_update(Feature.AUDIOSYNC, {Attr.AUDIOSYNC: ms})


class _EqBandNumber(_BaseSoundbarNumber):
    _attr_native_min_value = -6.0
    _attr_native_max_value = 6.0
    _attr_native_step = 1.0
    _attr_native_unit_of_measurement = "dB"

    def __init__(
        self, coordinator: SoundbarCoordinator, band_index: int, slug: str, name: str
    ) -> None:
        super().__init__(coordinator, slug, name, "mdi:tune-vertical")
        self._band_index = band_index

    @property
    def native_value(self) -> Optional[float]:
        bands = self.coordinator.section(Feature.EQ).get(Attr.EQ_BAND)
        if isinstance(bands, list) and len(bands) > self._band_index:
            v = coerce_int(bands[self._band_index])
            return float(v) if v is not None else None
        return None

    async def async_set_native_value(self, value: float) -> None:
        lvl = int(round(value))
        eq = self.coordinator.section(Feature.EQ)
        bands = [str(b) for b in (eq.get(Attr.EQ_BAND) or ["0"] * 7)]
        while len(bands) <= self._band_index:
            bands.append("0")
        bands[self._band_index] = str(lvl)
        await self.coordinator.sb.set_eq_bands(bands)
        self.coordinator.async_optimistic_update(
            Feature.EQ, {Attr.EQ_NAME: "CUSTOM", Attr.EQ_BAND: bands}
        )


class _ChannelVolumeNumber(_BaseSoundbarNumber):
    _attr_native_min_value = -6.0
    _attr_native_max_value = 6.0
    _attr_native_step = 1.0
    _attr_native_unit_of_measurement = "dB"

    def __init__(self, coordinator: SoundbarCoordinator, channel_name: str) -> None:
        friendly = CHANNEL_LABELS.get(
            channel_name, channel_name.replace("Spk_", "").replace("_", " ")
        )
        slug = f"ch_{channel_name.lower()}"
        super().__init__(coordinator, slug, f"Channel {friendly}", "mdi:surround-sound-7-1")
        self._channel_name = channel_name

    @property
    def native_value(self) -> Optional[float]:
        channels = self.coordinator.section(Feature.CHANNEL_VOLUME).get(Attr.CHANNEL_VOLUME)
        if isinstance(channels, list):
            for ch in channels:
                if isinstance(ch, dict) and ch.get("name") == self._channel_name:
                    v = coerce_int(ch.get("value"))
                    return float(v) if v is not None else None
        return None

    async def async_set_native_value(self, value: float) -> None:
        lvl = int(round(value))
        await self.coordinator.sb.set_channel_volume(self._channel_name, lvl)
        channels = list(
            self.coordinator.section(Feature.CHANNEL_VOLUME).get(Attr.CHANNEL_VOLUME) or []
        )
        updated: List[Any] = []
        found = False
        for ch in channels:
            if isinstance(ch, dict) and ch.get("name") == self._channel_name:
                updated.append({**ch, "value": lvl})
                found = True
            else:
                updated.append(ch)
        if not found:
            updated.append({"name": self._channel_name, "status": 1, "value": lvl})
        self.coordinator.async_optimistic_update(
            Feature.CHANNEL_VOLUME, {Attr.CHANNEL_VOLUME: updated}
        )
