"""Media Player entity for Samsung Soundbar (Local MSF)."""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from homeassistant.components.media_player import (
    MediaPlayerDeviceClass,
    MediaPlayerEntity,
    MediaPlayerEntityFeature,
    MediaPlayerState,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .commands import coerce_bool, coerce_int
from .const import Attr, DOMAIN, Feature
from .coordinator import SoundbarCoordinator

MAX_VOLUME = 100

SUPPORTED_FEATURES = (
    MediaPlayerEntityFeature.TURN_ON
    | MediaPlayerEntityFeature.TURN_OFF
    | MediaPlayerEntityFeature.VOLUME_SET
    | MediaPlayerEntityFeature.VOLUME_STEP
    | MediaPlayerEntityFeature.VOLUME_MUTE
    | MediaPlayerEntityFeature.SELECT_SOURCE
    | MediaPlayerEntityFeature.SELECT_SOUND_MODE
    | MediaPlayerEntityFeature.PLAY
    | MediaPlayerEntityFeature.PAUSE
    | MediaPlayerEntityFeature.STOP
    | MediaPlayerEntityFeature.NEXT_TRACK
    | MediaPlayerEntityFeature.PREVIOUS_TRACK
)

DEFAULT_SOURCES = ["TV ARC/eARC", "HDMI 1", "HDMI 2", "D-IN", "WIFI", "BT"]


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    coord: SoundbarCoordinator = hass.data[DOMAIN][entry.entry_id]
    async_add_entities([SamsungSoundbarMediaPlayer(coord)])


class SamsungSoundbarMediaPlayer(
    CoordinatorEntity[SoundbarCoordinator], MediaPlayerEntity
):
    """Primary media_player entity for Samsung Q-series soundbars."""

    _attr_device_class = MediaPlayerDeviceClass.SPEAKER
    _attr_has_entity_name = True
    _attr_name = None
    _attr_supported_features = SUPPORTED_FEATURES

    def __init__(self, coordinator: SoundbarCoordinator) -> None:
        super().__init__(coordinator)
        self._attr_unique_id = f"{coordinator.device_id}_media_player"
        self._attr_device_info = coordinator.device_info

    @property
    def available(self) -> bool:
        if self.coordinator.is_standby_grace:
            return True
        return super().available

    @property
    def state(self) -> Optional[str]:
        if self.coordinator.is_standby_grace:
            return MediaPlayerState.OFF
        pwr = coerce_bool(self.coordinator.section(Feature.SWITCH_BINARY).get("value"))
        if pwr is False:
            return MediaPlayerState.OFF
        if pwr is None:
            return None
        mode = (
            self.coordinator.section(Feature.MEDIA_PLAYBACK).get(Attr.MEDIA_MODES) or ""
        ).lower()
        if mode == "play":
            return MediaPlayerState.PLAYING
        if mode == "pause":
            return MediaPlayerState.PAUSED
        return MediaPlayerState.ON

    @property
    def volume_level(self) -> Optional[float]:
        vol = coerce_int(self.coordinator.section(Feature.AUDIO).get("volume"))
        if vol is None:
            return None
        return max(0.0, min(1.0, vol / MAX_VOLUME))

    @property
    def is_volume_muted(self) -> Optional[bool]:
        return coerce_bool(self.coordinator.section(Feature.AUDIO).get("mute"))

    @property
    def source(self) -> Optional[str]:
        sf = self.coordinator.section(Feature.SOUNDFROM).get(Attr.SOUNDFROM)
        if isinstance(sf, dict):
            return sf.get("connectionType") or sf.get("name")
        if isinstance(sf, str):
            return sf
        return None

    @property
    def source_list(self) -> List[str]:
        conns = self.coordinator.section(Feature.LAST_CONNECTIONS).get(
            Attr.LAST_CONNECTIONS
        )
        seen: List[str] = []
        if isinstance(conns, list):
            for item in conns:
                if isinstance(item, dict):
                    ctype = item.get("connectionType")
                    if ctype and ctype not in seen:
                        seen.append(str(ctype))
        for src in DEFAULT_SOURCES:
            if src not in seen:
                seen.append(src)
        cur = self.source
        if cur and cur not in seen:
            seen.insert(0, cur)
        return seen

    @property
    def sound_mode(self) -> Optional[str]:
        val = self.coordinator.section(Feature.SOUNDMODE).get(Attr.SOUNDMODE)
        return str(val) if val else None

    @property
    def sound_mode_list(self) -> List[str]:
        modes = self.coordinator.section(Feature.SOUNDMODE).get(
            Attr.SUPPORTED_SOUNDMODE
        )
        if isinstance(modes, list) and modes:
            return [str(m) for m in modes]
        return ["standard", "surround", "game pro", "adaptive sound"]

    @property
    def media_title(self) -> Optional[str]:
        t = self.coordinator.section(Feature.AUDIO_TRACK_DATA).get(Attr.TRACK_TITLE)
        return str(t) if t else None

    @property
    def media_artist(self) -> Optional[str]:
        a = self.coordinator.section(Feature.AUDIO_TRACK_DATA).get(Attr.TRACK_ARTIST)
        return str(a) if a else None

    @property
    def media_album_name(self) -> Optional[str]:
        a = self.coordinator.section(Feature.AUDIO_TRACK_DATA).get(Attr.TRACK_ALBUM)
        return str(a) if a else None

    @property
    def media_image_url(self) -> Optional[str]:
        u = self.coordinator.section(Feature.AUDIO_TRACK_DATA).get(Attr.TRACK_THUMBNAIL)
        return str(u) if u else None

    @property
    def extra_state_attributes(self) -> Dict[str, Any]:
        player = self.coordinator.section(Feature.PLAYER_INFO)
        music = self.coordinator.section(Feature.MUSIC_INFO)
        sf = self.coordinator.section(Feature.SOUNDFROM)
        detail = self.coordinator.section(Feature.DEVICE_DETAIL)
        return {
            "codec": player.get("codecinfo"),
            "content_provider": music.get(Attr.MUSIC_INFO_PROVIDER) or None,
            "sb_mode": sf.get(Attr.SB_MODE),
            "device_name": detail.get("devicename"),
        }

    # ------------------------------------------------------------ commands
    async def async_turn_on(self) -> None:
        await self.coordinator.sb.set_power(True)
        self.coordinator.async_optimistic_update(Feature.SWITCH_BINARY, {"value": True})

    async def async_turn_off(self) -> None:
        await self.coordinator.sb.set_power(False)
        self.coordinator.async_optimistic_update(Feature.SWITCH_BINARY, {"value": False})

    async def async_set_volume_level(self, volume: float) -> None:
        lvl = max(0, min(MAX_VOLUME, int(round(volume * MAX_VOLUME))))
        await self.coordinator.sb.set_volume(lvl)
        self.coordinator.async_optimistic_update(Feature.AUDIO, {"volume": lvl})

    async def async_volume_up(self) -> None:
        cur = coerce_int(self.coordinator.section(Feature.AUDIO).get("volume")) or 0
        await self.async_set_volume_level(min(MAX_VOLUME, cur + 1) / MAX_VOLUME)

    async def async_volume_down(self) -> None:
        cur = coerce_int(self.coordinator.section(Feature.AUDIO).get("volume")) or 0
        await self.async_set_volume_level(max(0, cur - 1) / MAX_VOLUME)

    async def async_mute_volume(self, mute: bool) -> None:
        await self.coordinator.sb.set_mute(mute)
        self.coordinator.async_optimistic_update(Feature.AUDIO, {"mute": bool(mute)})

    async def async_select_source(self, source: str) -> None:
        await self.coordinator.sb.set_source(source)
        self.coordinator.async_optimistic_update(
            Feature.SOUNDFROM, {Attr.SOUNDFROM: {"connectionType": source}}
        )

    async def async_select_sound_mode(self, sound_mode: str) -> None:
        await self.coordinator.sb.set_sound_mode(sound_mode)
        self.coordinator.async_optimistic_update(
            Feature.SOUNDMODE, {Attr.SOUNDMODE: sound_mode}
        )

    async def async_media_play(self) -> None:
        await self.coordinator.sb.media_play()

    async def async_media_pause(self) -> None:
        await self.coordinator.sb.media_pause()

    async def async_media_stop(self) -> None:
        await self.coordinator.sb.media_stop()

    async def async_media_next_track(self) -> None:
        await self.coordinator.sb.media_next()

    async def async_media_previous_track(self) -> None:
        await self.coordinator.sb.media_previous()
