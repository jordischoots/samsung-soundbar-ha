"""High-level command facade for Samsung Soundbar (HW-Q990F & Q-series) over MSF."""

from __future__ import annotations

import json
import logging
from typing import Any, Dict, List, Optional

from .const import Attr, Feature, SOURCE_LABEL_TO_CMD
from .msf_client import SamsungSoundbarClient, SoundbarConnectionError

_LOGGER = logging.getLogger(__name__)


def extract_payload(reply: Dict[str, Any]) -> Dict[str, Any]:
    """Unwrap an MSF response envelope into its inner payload dict."""
    if not isinstance(reply, dict):
        return {}
    p = reply.get("payload")
    if isinstance(p, str):
        try:
            decoded = json.loads(p)
            if isinstance(decoded, dict):
                return decoded
        except ValueError:
            return {}
    if isinstance(p, dict):
        return p
    if "payload" in reply and p is None:
        return {}
    return reply


def coerce_bool(val: Any) -> Optional[bool]:
    """Safely coerce Samsung MSF bool/int/str values ('on'/'off', 1/0, True/False, -1->None)."""
    if val is None:
        return None
    if isinstance(val, bool):
        return val
    if isinstance(val, (int, float)):
        if val < 0:
            return None
        return val != 0
    if isinstance(val, str):
        s = val.strip().lower()
        if s in ("on", "true", "1", "yes", "muted"):
            return True
        if s in ("off", "false", "0", "no", "unmuted"):
            return False
    return None


def coerce_int(val: Any) -> Optional[int]:
    if val is None or isinstance(val, bool):
        return None
    try:
        return int(round(float(val)))
    except (TypeError, ValueError):
        return None


class Soundbar:
    """Feature-complete async command facade over SamsungSoundbarClient."""

    def __init__(self, client: SamsungSoundbarClient) -> None:
        self.client = client

    # ------------------------------------------------------------ power / audio
    async def get_power(self) -> Dict[str, Any]:
        return extract_payload(
            await self.client.request(Feature.SWITCH_BINARY, "get.switch.binary")
        )

    async def set_power(self, on: bool) -> None:
        await self.client.request(
            Feature.SWITCH_BINARY,
            "set.switch.binary",
            {"value": bool(on)},
            expect_payload=False,
        )

    async def get_audio(self) -> Dict[str, Any]:
        return extract_payload(await self.client.request(Feature.AUDIO, "get.audio"))

    async def set_volume(self, volume: int) -> None:
        level = max(0, min(100, int(volume)))
        await self.client.request(
            Feature.AUDIO, "set.audio", {"volume": level}, expect_payload=False
        )

    async def set_mute(self, muted: bool) -> None:
        await self.client.request(
            Feature.AUDIO, "set.audio", {"mute": bool(muted)}, expect_payload=False
        )

    # ------------------------------------------------------------ sound mode
    async def get_sound_mode(self) -> Dict[str, Any]:
        return extract_payload(
            await self.client.request(Feature.SOUNDMODE, "get.soundmode")
        )

    async def set_sound_mode(self, mode: str) -> None:
        await self.client.request(
            Feature.SOUNDMODE,
            "set.soundmode",
            {Attr.SOUNDMODE: mode},
            expect_payload=False,
        )

    # ------------------------------------------------------------ input source
    async def get_source(self) -> Dict[str, Any]:
        return extract_payload(
            await self.client.request(Feature.SOUNDFROM, "get.soundFrom")
        )

    async def set_source(self, source: str) -> None:
        cmd_source = SOURCE_LABEL_TO_CMD.get(source, source)
        await self.client.request(
            Feature.SOUNDFROM,
            "set.soundFrom",
            {Attr.SOUNDFROM: cmd_source},
            expect_payload=False,
        )

    async def get_last_connections(self) -> Dict[str, Any]:
        return extract_payload(
            await self.client.request(Feature.LAST_CONNECTIONS, "get.lastConnections")
        )

    # ------------------------------------------------------------ woofer / tone / eq
    async def get_woofer(self) -> Dict[str, Any]:
        return extract_payload(await self.client.request(Feature.WOOFER, "get.woofer"))

    async def set_woofer(self, level: int) -> None:
        await self.client.request(
            Feature.WOOFER,
            "set.woofer",
            {Attr.WOOFER: max(-12, min(6, int(level)))},
            expect_payload=False,
        )

    async def get_tone(self) -> Dict[str, Any]:
        return extract_payload(await self.client.request(Feature.TONE, "get.tone"))

    async def set_tone_bass(self, value: int) -> None:
        await self.client.request(
            Feature.TONE,
            "set.tone.bass",
            {Attr.BASS: max(-6, min(6, int(value)))},
            expect_payload=False,
        )

    async def set_tone_treble(self, value: int) -> None:
        await self.client.request(
            Feature.TONE,
            "set.tone.treble",
            {Attr.TREBLE: max(-6, min(6, int(value)))},
            expect_payload=False,
        )

    async def get_eq(self) -> Dict[str, Any]:
        return extract_payload(await self.client.request(Feature.EQ, "get.eq"))

    async def set_eq_mode(self, mode: str) -> None:
        await self.client.request(
            Feature.EQ,
            "set.eq",
            {Attr.ACTION: "setEQmode", Attr.EQ_NAME: mode},
            expect_payload=False,
        )

    async def set_eq_bands(self, bands: List[str]) -> None:
        await self.client.request(
            Feature.EQ,
            "set.eq",
            {
                Attr.ACTION: "setEQvalue",
                Attr.EQ_NAME: "CUSTOM",
                Attr.EQ_BAND: [str(b) for b in bands],
            },
            expect_payload=False,
        )

    # ------------------------------------------------------------ channel volumes
    async def get_channel_volume(self) -> Dict[str, Any]:
        return extract_payload(
            await self.client.request(Feature.CHANNEL_VOLUME, "get.channelVolume")
        )

    async def set_channel_volume(self, channel: str, value: int) -> None:
        await self.client.request(
            Feature.CHANNEL_VOLUME,
            "set.channelVolume.channelVolume",
            {Attr.CHANNEL_VOLUME: {"name": channel, "value": max(-6, min(6, int(value)))}},
            expect_payload=False,
        )

    async def reset_channel_volumes(self) -> None:
        await self.client.request(
            Feature.CHANNEL_VOLUME,
            "set.channelVolume.channelReset",
            {Attr.CHANNEL_RESET: True},
            expect_payload=False,
        )

    # ------------------------------------------------------------ spacefit / ava / advancedaudio
    async def get_space_fit(self) -> Dict[str, Any]:
        return extract_payload(
            await self.client.request(Feature.SPACEFIT_SOUND, "get.spacefitSound")
        )

    async def set_space_fit(self, on: bool) -> None:
        await self.client.request(
            Feature.SPACEFIT_SOUND,
            "set.spacefitSound",
            {Attr.SPACEFIT_SOUND: 1 if on else 0},
            expect_payload=False,
        )

    async def get_active_voice_amplifier(self) -> Dict[str, Any]:
        return extract_payload(
            await self.client.request(
                Feature.ACTIVE_VOICE_AMPLIFIER, "get.activeVoiceAmplifier"
            )
        )

    async def set_active_voice_amplifier(self, on: bool) -> None:
        await self.client.request(
            Feature.ACTIVE_VOICE_AMPLIFIER,
            "set.activeVoiceAmplifier",
            {Attr.ACTIVE_VOICE_AMPLIFIER: 1 if on else 0},
            expect_payload=False,
        )

    async def get_advanced_audio(self) -> Dict[str, Any]:
        return extract_payload(
            await self.client.request(Feature.ADVANCEDAUDIO, "get.advancedaudio")
        )

    async def set_bass_boost(self, on: bool) -> None:
        await self.client.request(
            Feature.ADVANCEDAUDIO,
            "set.advancedaudio.bassboost",
            {Attr.BASSBOOST: 1 if on else 0},
            expect_payload=False,
        )

    async def set_moderate_bass(self, on: bool) -> None:
        await self.client.request(
            Feature.ADVANCEDAUDIO,
            "set.advancedaudio.moderatebass",
            {Attr.MODERATEBASS: 1 if on else 0},
            expect_payload=False,
        )

    async def set_night_mode(self, on: bool) -> None:
        await self.client.request(
            Feature.ADVANCEDAUDIO,
            "set.advancedaudio.nightmode",
            {Attr.NIGHTMODE: 1 if on else 0},
            expect_payload=False,
        )

    async def set_virtual(self, on: bool) -> None:
        await self.client.request(
            Feature.ADVANCEDAUDIO,
            "set.advancedaudio.virtual",
            {Attr.VIRTUAL: 1 if on else 0},
            expect_payload=False,
        )

    async def set_voice_amplifier(self, on: bool) -> None:
        await self.client.request(
            Feature.ADVANCEDAUDIO,
            "set.advancedaudio.voiceamplifier",
            {Attr.VOICE_AMPLIFIER: 1 if on else 0},
            expect_payload=False,
        )

    # ------------------------------------------------------------ audiosync / prompt / bt
    async def get_audio_sync(self) -> Dict[str, Any]:
        return extract_payload(
            await self.client.request(Feature.AUDIOSYNC, "get.audiosync")
        )

    async def set_audio_sync(self, value: int) -> None:
        await self.client.request(
            Feature.AUDIOSYNC,
            "set.audiosync.audiosync",
            {Attr.AUDIOSYNC: max(0, min(300, int(value)))},
            expect_payload=False,
        )

    async def get_voice_guide(self) -> Dict[str, Any]:
        return extract_payload(
            await self.client.request(Feature.AUDIO_PROMPT, "get.audioPrompt")
        )

    async def set_voice_guide(self, on: bool) -> None:
        await self.client.request(
            Feature.AUDIO_PROMPT,
            "set.audioPrompt.audioPrompt",
            {Attr.AUDIO_PROMPT: bool(on)},
            expect_payload=False,
        )

    async def set_voice_guide_language(self, language: str) -> None:
        await self.client.request(
            Feature.AUDIO_PROMPT,
            "set.audioPrompt.language",
            {Attr.LANGUAGE: language},
            expect_payload=False,
        )

    async def get_bt_pairing_mode(self) -> Dict[str, Any]:
        return extract_payload(
            await self.client.request(Feature.BT_PAIRING_MODE, "get.btPairingMode")
        )

    async def set_bt_pairing_mode(self, on: bool) -> None:
        await self.client.request(
            Feature.BT_PAIRING_MODE,
            "set.btPairingMode",
            {Attr.PAIRING_MODE: bool(on)},
            expect_payload=False,
        )

    # ------------------------------------------------------------ system / info / updates
    async def get_symphony(self) -> Dict[str, Any]:
        return extract_payload(
            await self.client.request(Feature.SYMPHONY, "get.symphony")
        )

    async def get_mic(self) -> Dict[str, Any]:
        return extract_payload(await self.client.request(Feature.MIC, "get.mic"))

    async def get_device_detail(self) -> Dict[str, Any]:
        return extract_payload(
            await self.client.request(Feature.DEVICE_DETAIL, "get.devicedetail")
        )

    async def set_device_name(self, name: str) -> None:
        await self.client.request(
            Feature.DEVICE_DETAIL,
            "set.devicedetail.devicename",
            {"devicename": name},
            expect_payload=False,
        )

    async def get_device_info(self) -> Dict[str, Any]:
        return extract_payload(
            await self.client.request(Feature.DEVICE_INFO, "get.deviceinfo")
        )

    async def get_version_info(self) -> Dict[str, Any]:
        return extract_payload(
            await self.client.request(Feature.VERSION_INFO, "get.versionInfo")
        )

    async def request_network_info(self) -> None:
        await self.client.request(
            Feature.NETWORK_INFO,
            "set.networkInfo",
            {Attr.REQUEST_NW_INFO: True},
            expect_payload=False,
        )

    async def get_auto_update(self) -> Dict[str, Any]:
        return extract_payload(
            await self.client.request(Feature.AUTO_UPDATE, "get.autoUpdate")
        )

    async def set_auto_update(self, on: bool) -> None:
        await self.client.request(
            Feature.AUTO_UPDATE,
            "set.autoUpdate",
            {Attr.AUTO_UPDATE: "on" if on else "off"},
            expect_payload=False,
        )

    async def check_update(self) -> Dict[str, Any]:
        return extract_payload(
            await self.client.request(Feature.SW_UPDATE, "get.swUpdate")
        )

    async def start_update(self) -> None:
        await self.client.request(
            Feature.SW_UPDATE, "set.swUpdate", {"action": "start"}, expect_payload=False
        )

    # ------------------------------------------------------------ media / playback
    async def get_playback(self) -> Dict[str, Any]:
        return extract_payload(
            await self.client.request(Feature.MEDIA_PLAYBACK, "get.mediaPlayback")
        )

    async def media_play(self) -> None:
        await self.client.request(
            Feature.MEDIA_PLAYBACK,
            "set.mediaPlayback",
            {Attr.MEDIA_MODES: "play"},
            expect_payload=False,
        )

    async def media_pause(self) -> None:
        await self.client.request(
            Feature.MEDIA_PLAYBACK,
            "set.mediaPlayback",
            {Attr.MEDIA_MODES: "pause"},
            expect_payload=False,
        )

    async def media_stop(self) -> None:
        await self.client.request(
            Feature.MEDIA_PLAYBACK,
            "set.mediaPlayback",
            {Attr.MEDIA_MODES: "stop"},
            expect_payload=False,
        )

    async def media_next(self) -> None:
        await self.client.request(
            Feature.MEDIA_TRACK_CONTROL,
            "set.mediaTrackControl",
            {Attr.TRACK_CONTROL_MODES: "next"},
            expect_payload=False,
        )

    async def media_previous(self) -> None:
        await self.client.request(
            Feature.MEDIA_TRACK_CONTROL,
            "set.mediaTrackControl",
            {Attr.TRACK_CONTROL_MODES: "previous"},
            expect_payload=False,
        )

    async def get_music_info(self) -> Dict[str, Any]:
        return extract_payload(
            await self.client.request(Feature.MUSIC_INFO, "get.musicInfo")
        )

    async def get_audio_track_data(self) -> Dict[str, Any]:
        return extract_payload(
            await self.client.request(Feature.AUDIO_TRACK_DATA, "get.audioTrackData")
        )

    async def get_player_info(self) -> Dict[str, Any]:
        return extract_payload(
            await self.client.request(Feature.PLAYER_INFO, "get.playerinfo")
        )

    # ------------------------------------------------------------ google / va / group
    async def get_google_support(self) -> Dict[str, Any]:
        return extract_payload(
            await self.client.request(Feature.GOOGLE_SUPPORT, "get.googlesupport")
        )

    async def set_google_tos(self, accepted: bool) -> None:
        await self.client.request(
            Feature.GOOGLE_SUPPORT,
            "set.googlesupport",
            {Attr.GOOGLE_TOS: 1 if accepted else 0},
            expect_payload=False,
        )

    async def set_google_usage_report(self, enabled: bool) -> None:
        await self.client.request(
            Feature.GOOGLE_SUPPORT,
            "set.googlesupport",
            {Attr.GOOGLE_USAGE: 1 if enabled else 0},
            expect_payload=False,
        )

    async def get_va_support(self) -> Dict[str, Any]:
        return extract_payload(
            await self.client.request(Feature.VA_SUPPORT, "get.vasupport")
        )

    async def set_default_va(self, assistant: str) -> None:
        await self.client.request(
            Feature.VA_SUPPORT,
            "set.vasupport",
            {Attr.DEFAULT_VA: assistant},
            expect_payload=False,
        )

    async def get_group_info(self) -> Dict[str, Any]:
        return extract_payload(
            await self.client.request(Feature.GROUP_INFO, "get.groupinfo")
        )

    async def set_group_config(self, config: Dict[str, Any]) -> None:
        await self.client.request(
            Feature.GROUP_CONF, "set.groupconf", config, expect_payload=False
        )

    # ------------------------------------------------------------ full snapshot
    async def poll_all(self, include_static: bool = True) -> Dict[str, Any]:
        """Fetch all live Q990F features (skipping unsupported/timeout legacy endpoints)."""
        calls: Dict[str, Any] = {
            Feature.SWITCH_BINARY: self.get_power,
            Feature.AUDIO: self.get_audio,
            Feature.SOUNDMODE: self.get_sound_mode,
            Feature.SOUNDFROM: self.get_source,
            Feature.LAST_CONNECTIONS: self.get_last_connections,
            Feature.WOOFER: self.get_woofer,
            Feature.TONE: self.get_tone,
            Feature.EQ: self.get_eq,
            Feature.CHANNEL_VOLUME: self.get_channel_volume,
            Feature.SPACEFIT_SOUND: self.get_space_fit,
            Feature.ACTIVE_VOICE_AMPLIFIER: self.get_active_voice_amplifier,
            Feature.ADVANCEDAUDIO: self.get_advanced_audio,
            Feature.AUDIOSYNC: self.get_audio_sync,
            Feature.SYMPHONY: self.get_symphony,
            Feature.AUDIO_PROMPT: self.get_voice_guide,
            Feature.BT_PAIRING_MODE: self.get_bt_pairing_mode,
            Feature.MEDIA_PLAYBACK: self.get_playback,
            Feature.MUSIC_INFO: self.get_music_info,
            Feature.AUDIO_TRACK_DATA: self.get_audio_track_data,
            Feature.PLAYER_INFO: self.get_player_info,
            Feature.AUTO_UPDATE: self.get_auto_update,
            Feature.SW_UPDATE: self.check_update,
        }
        if include_static:
            calls.update(
                {
                    Feature.DEVICE_DETAIL: self.get_device_detail,
                    Feature.DEVICE_INFO: self.get_device_info,
                    Feature.VERSION_INFO: self.get_version_info,
                    Feature.MIC: self.get_mic,
                    Feature.GOOGLE_SUPPORT: self.get_google_support,
                    Feature.VA_SUPPORT: self.get_va_support,
                    Feature.GROUP_INFO: self.get_group_info,
                }
            )
        out: Dict[str, Any] = {}
        if not self.client.is_connected:
            raise SoundbarConnectionError("not connected")
        for feat, fn in calls.items():
            if not self.client.is_connected:
                raise SoundbarConnectionError("connection dropped during poll")
            try:
                out[feat] = await fn()
            except SoundbarConnectionError:
                raise
            except Exception as exc:
                _LOGGER.debug("poll_all %s failed: %s", feat, exc)
        return out
