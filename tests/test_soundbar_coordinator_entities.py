"""Tests for SoundbarCoordinator (push merge, standby grace, reconnect) and HA entities."""

from __future__ import annotations

import asyncio
import sys
import types
import unittest
from pathlib import Path
from typing import Any, Dict, List
from unittest.mock import AsyncMock, MagicMock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))


def _install_ha_stubs() -> None:
    """Install minimal Home Assistant stubs for offline unit testing."""
    if "homeassistant" in sys.modules:
        return

    ha = types.ModuleType("homeassistant")
    sys.modules["homeassistant"] = ha

    # homeassistant.const
    ha_const = types.ModuleType("homeassistant.const")
    ha_const.CONF_HOST = "host"
    ha_const.CONF_NAME = "name"

    class Platform:
        MEDIA_PLAYER = "media_player"
        SWITCH = "switch"
        NUMBER = "number"
        SELECT = "select"
        BUTTON = "button"
        SENSOR = "sensor"

    ha_const.Platform = Platform
    sys.modules["homeassistant.const"] = ha_const

    # homeassistant.core
    ha_core = types.ModuleType("homeassistant.core")

    class HomeAssistant:
        def __init__(self) -> None:
            self.data: Dict[str, Any] = {}
            self.tasks: List[asyncio.Task] = []

        def async_create_task(self, coro):
            t = asyncio.create_task(coro)
            self.tasks.append(t)
            return t

    ha_core.HomeAssistant = HomeAssistant
    ha_core.ServiceCall = MagicMock
    ha_core.callback = lambda fn: fn
    sys.modules["homeassistant.core"] = ha_core

    # homeassistant.config_entries
    ha_ce = types.ModuleType("homeassistant.config_entries")

    class ConfigEntry:
        def __init__(self, data: Dict[str, Any], options: Dict[str, Any] | None = None, entry_id: str = "e1") -> None:
            self.data = data
            self.options = options or {}
            self.entry_id = entry_id
            self.title = data.get("name", "Samsung Q990F")

    ha_ce.ConfigEntry = ConfigEntry
    ha_ce.ConfigFlow = type("ConfigFlow", (), {"__init_subclass__": classmethod(lambda cls, **kw: None)})
    ha_ce.OptionsFlow = type("OptionsFlow", (), {})
    sys.modules["homeassistant.config_entries"] = ha_ce

    # homeassistant.exceptions
    ha_exc = types.ModuleType("homeassistant.exceptions")
    ha_exc.ConfigEntryNotReady = type("ConfigEntryNotReady", (Exception,), {})
    sys.modules["homeassistant.exceptions"] = ha_exc

    # homeassistant.helpers.*
    ha_helpers = types.ModuleType("homeassistant.helpers")
    sys.modules["homeassistant.helpers"] = ha_helpers

    ha_dev = types.ModuleType("homeassistant.helpers.device_registry")
    ha_dev.DeviceInfo = dict
    sys.modules["homeassistant.helpers.device_registry"] = ha_dev

    ha_ent = types.ModuleType("homeassistant.helpers.entity")

    class EntityCategory:
        CONFIG = "config"
        DIAGNOSTIC = "diagnostic"

    ha_ent.EntityCategory = EntityCategory
    sys.modules["homeassistant.helpers.entity"] = ha_ent

    ha_ep = types.ModuleType("homeassistant.helpers.entity_platform")
    ha_ep.AddEntitiesCallback = Any
    sys.modules["homeassistant.helpers.entity_platform"] = ha_ep

    ha_uc = types.ModuleType("homeassistant.helpers.update_coordinator")

    class UpdateFailed(Exception):
        pass

    class DataUpdateCoordinator:
        def __init__(self, hass, logger, *, name, update_interval=None, config_entry=None) -> None:
            self.hass = hass
            self.logger = logger
            self.name = name
            self.update_interval = update_interval
            self.config_entry = config_entry
            self.data: Dict[str, Any] = {}
            self.last_update_success = True
            self._listeners: List[Any] = []

        def __class_getitem__(cls, item):
            return cls

        def async_set_updated_data(self, data: Dict[str, Any]) -> None:
            self.data = data
            self.last_update_success = True
            for cb in list(self._listeners):
                cb()

        def async_add_listener(self, cb):
            self._listeners.append(cb)
            return lambda: self._listeners.remove(cb) if cb in self._listeners else None

        async def async_request_refresh(self) -> None:
            self.data = await self._async_update_data()

    class CoordinatorEntity:
        def __init__(self, coordinator) -> None:
            self.coordinator = coordinator

        def __class_getitem__(cls, item):
            return cls

        @property
        def available(self) -> bool:
            return self.coordinator.last_update_success

        def async_write_ha_state(self) -> None:
            pass

    ha_uc.DataUpdateCoordinator = DataUpdateCoordinator
    ha_uc.CoordinatorEntity = CoordinatorEntity
    ha_uc.UpdateFailed = UpdateFailed
    sys.modules["homeassistant.helpers.update_coordinator"] = ha_uc


_install_ha_stubs()

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from custom_components.samsung_soundbar_local.const import Attr, Feature
from custom_components.samsung_soundbar_local.coordinator import SoundbarCoordinator


class _StubClient:
    def __init__(self) -> None:
        self.host = "192.168.1.144"
        self.token = "tok12345"
        self.is_connected = True
        self._cbs: List[Any] = []
        self.connect = AsyncMock(side_effect=self._do_connect)
        self.close = AsyncMock()

    async def _do_connect(self) -> None:
        self.is_connected = True

    def on_event(self, cb):
        self._cbs.append(cb)
        return lambda: self._cbs.remove(cb) if cb in self._cbs else None

    async def emit_event(self, event: str, payload: Dict[str, Any]) -> None:
        for cb in list(self._cbs):
            res = cb(event, payload)
            if asyncio.iscoroutine(res):
                await res


class TestSoundbarCoordinator(unittest.IsolatedAsyncioTestCase):
    async def test_push_event_merges_audio_and_soundmode_into_data(self) -> None:
        hass = HomeAssistant()
        entry = ConfigEntry({"host": "192.168.1.144", "name": "Samsung Q990F", "token": "tok"})
        client = _StubClient()
        coord = SoundbarCoordinator(hass, client, entry)
        coord.data = {
            Feature.AUDIO: {"volume": 11, "mute": False},
            Feature.SOUNDMODE: {Attr.SOUNDMODE: "adaptive sound"},
        }
        notified = []
        coord.async_add_listener(lambda: notified.append(True))

        await coord.async_start_listeners()
        await client.emit_event(
            "s2m.av.audio",
            {"type": "event.audio", "payload": {"volume": 22, "mute": False}},
        )
        await client.emit_event(
            "s2m.av.soundmode",
            {"type": "event.soundmode", "payload": {Attr.SOUNDMODE: "surround"}},
        )

        self.assertEqual(coord.data[Feature.AUDIO]["volume"], 22)
        self.assertEqual(coord.data[Feature.SOUNDMODE][Attr.SOUNDMODE], "surround")
        self.assertGreaterEqual(len(notified), 2)
        await coord.async_shutdown()

    async def test_disconnect_during_standby_sets_grace_off_before_unavailable(self) -> None:
        hass = HomeAssistant()
        entry = ConfigEntry({"host": "192.168.1.144", "name": "Samsung Q990F", "token": "tok"})
        client = _StubClient()
        coord = SoundbarCoordinator(hass, client, entry, standby_grace_seconds=60.0)
        coord.data = {Feature.SWITCH_BINARY: {"value": False}}
        await coord.async_start_listeners()

        client.is_connected = False
        client.connect = AsyncMock(side_effect=RuntimeError("offline"))
        await client.emit_event("ms.channel.disconnect", {"reason": "closed"})

        self.assertTrue(coord.is_standby_grace)
        # Simulate grace window expired
        coord._disconnected_since -= 120.0
        self.assertFalse(coord.is_standby_grace)
        await coord.async_shutdown()

    async def test_reconnect_loop_uses_backoff_and_repolls(self) -> None:
        hass = HomeAssistant()
        entry = ConfigEntry({"host": "192.168.1.144", "name": "Samsung Q990F", "token": "tok"})
        client = _StubClient()
        coord = SoundbarCoordinator(hass, client, entry, initial_backoff=0.01, max_backoff=0.05)
        coord.sb.poll_all = AsyncMock(return_value={Feature.AUDIO: {"volume": 15, "mute": False}})
        await coord.async_start_listeners()

        attempts = 0

        async def flaky_connect() -> None:
            nonlocal attempts
            attempts += 1
            if attempts < 2:
                raise RuntimeError("transient")
            client.is_connected = True

        client.is_connected = False
        client.connect = AsyncMock(side_effect=flaky_connect)
        await client.emit_event("ms.channel.disconnect", {"reason": "closed"})

        await asyncio.sleep(0.08)
        self.assertGreaterEqual(attempts, 2)
        self.assertTrue(client.is_connected)
        self.assertEqual(coord.data.get(Feature.AUDIO, {}).get("volume"), 15)
        await coord.async_shutdown()


if __name__ == "__main__":
    unittest.main()


class TestSoundbarEntities(unittest.IsolatedAsyncioTestCase):
    def _make_coord(self) -> SoundbarCoordinator:
        import json

        hass = HomeAssistant()
        entry = ConfigEntry({"host": "192.168.1.144", "name": "Samsung Q990F", "token": "tok"})
        client = _StubClient()
        coord = SoundbarCoordinator(hass, client, entry)
        probe = json.loads(
            (Path(__file__).resolve().parent.parent / "tests/fixtures/q990f-live-probe.json").read_text()
        )["probes"]
        coord.data = {k: v["payload"] for k, v in probe.items() if isinstance(v, dict) and "payload" in v}
        return coord

    async def test_media_player_state_volume_source_soundmode_and_standby_grace(self) -> None:
        from custom_components.samsung_soundbar_local.media_player import SamsungSoundbarMediaPlayer

        coord = self._make_coord()
        coord.sb.set_volume = AsyncMock()
        coord.sb.set_source = AsyncMock()
        coord.sb.set_sound_mode = AsyncMock()
        mp = SamsungSoundbarMediaPlayer(coord)

        self.assertEqual(mp.state, "on")
        self.assertAlmostEqual(mp.volume_level, 0.11, places=2)
        self.assertFalse(mp.is_volume_muted)
        self.assertEqual(mp.source, "HDMI 1")
        self.assertIn("TV ARC/eARC", mp.source_list)
        self.assertEqual(mp.sound_mode, "adaptive sound")
        self.assertIn("surround", mp.sound_mode_list)
        self.assertEqual(mp.extra_state_attributes["codec"], "STEREO PCM")

        await mp.async_set_volume_level(0.25)
        coord.sb.set_volume.assert_awaited_once_with(25)
        await mp.async_select_source("TV ARC/eARC")
        coord.sb.set_source.assert_awaited_once_with("TV ARC/eARC")
        await mp.async_select_sound_mode("surround")
        coord.sb.set_sound_mode.assert_awaited_once_with("surround")

        # Standby grace keeps entity available & 'off'
        coord.data[Feature.SWITCH_BINARY] = {"value": False}
        coord._last_power_on = False
        coord.client.is_connected = False
        coord._disconnected_since = 9999999999.0
        coord.last_update_success = False
        self.assertTrue(mp.available)
        self.assertEqual(mp.state, "off")

    async def test_switches_coerce_strings_and_bools_and_call_setters(self) -> None:
        from custom_components.samsung_soundbar_local.switch import build_switches

        coord = self._make_coord()
        coord.sb.set_night_mode = AsyncMock()
        coord.sb.set_moderate_bass = AsyncMock()
        coord.sb.set_space_fit = AsyncMock()
        switches = {s._slug: s for s in build_switches(coord)}

        self.assertFalse(switches["night_mode"].is_on)
        self.assertFalse(switches["moderate_bass"].is_on)
        self.assertTrue(switches["auto_update"].is_on)
        self.assertFalse(switches["voice_guide"].is_on)
        self.assertIsNone(switches["spacefit_sound"].is_on)  # -1 -> None safely

        await switches["night_mode"].async_turn_on()
        coord.sb.set_night_mode.assert_awaited_once_with(True)
        await switches["moderate_bass"].async_turn_on()
        coord.sb.set_moderate_bass.assert_awaited_once_with(True)
        await switches["spacefit_sound"].async_turn_on()
        coord.sb.set_space_fit.assert_awaited_once_with(True)

    async def test_numbers_subwoofer_audiosync_dynamic_eq_and_channels(self) -> None:
        from custom_components.samsung_soundbar_local.number import build_numbers

        coord = self._make_coord()
        coord.sb.set_woofer = AsyncMock()
        coord.sb.set_tone_bass = AsyncMock()
        coord.sb.set_eq_bands = AsyncMock()
        coord.sb.set_channel_volume = AsyncMock()
        nums = {n._slug: n for n in build_numbers(coord)}

        self.assertEqual(nums["woofer"].native_value, 4.0)
        self.assertEqual(nums["audio_sync"].native_value, 100.0)
        self.assertEqual(nums["tone_bass"].native_value, 0.0)
        self.assertEqual(nums["tone_treble"].native_value, 0.0)
        self.assertIn("eq_150hz", nums)
        self.assertIn("eq_10000hz", nums)
        self.assertIn("ch_spk_center", nums)
        self.assertIn("ch_spk_rear_side", nums)

        await nums["woofer"].async_set_native_value(-2.0)
        coord.sb.set_woofer.assert_awaited_once_with(-2)
        await nums["eq_150hz"].async_set_native_value(3.0)
        coord.sb.set_eq_bands.assert_awaited_once_with(["3", "0", "0", "0", "0", "0", "0"])
        await nums["ch_spk_center"].async_set_native_value(2.0)
        coord.sb.set_channel_volume.assert_awaited_once_with("Spk_Center", 2)

    async def test_selects_buttons_and_sensors_handle_partial_payloads(self) -> None:
        from custom_components.samsung_soundbar_local.button import build_buttons
        from custom_components.samsung_soundbar_local.select import build_selects
        from custom_components.samsung_soundbar_local.sensor import build_sensors

        coord = self._make_coord()
        coord.sb.set_eq_mode = AsyncMock()
        coord.sb.set_voice_guide_language = AsyncMock()
        coord.sb.reset_channel_volumes = AsyncMock()

        selects = {s._slug: s for s in build_selects(coord)}
        self.assertEqual(selects["eq_mode"].current_option, "NONE")
        self.assertIn("POP", selects["eq_mode"].options)
        self.assertEqual(selects["voice_guide_language"].current_option, "ENG")
        await selects["eq_mode"].async_select_option("POP")
        coord.sb.set_eq_mode.assert_awaited_once_with("POP")
        await selects["voice_guide_language"].async_select_option("DEU")
        coord.sb.set_voice_guide_language.assert_awaited_once_with("DEU")

        buttons = {b._slug: b for b in build_buttons(coord)}
        await buttons["reset_channels"].async_press()
        coord.sb.reset_channel_volumes.assert_awaited_once()

        sensors = {s._slug: s for s in build_sensors(coord)}
        self.assertEqual(sensors["codec"].native_value, "STEREO PCM")
        self.assertEqual(sensors["firmware"].native_value, "1103.1")
        self.assertEqual(sensors["q_symphony"].native_value, "Supported (Off)")

        # Partial / empty data must never crash
        coord.data = {}
        for s in sensors.values():
            _ = s.native_value
            _ = s.extra_state_attributes


class TestReviewFindingsCoordinator(unittest.IsolatedAsyncioTestCase):
    async def test_empty_poll_with_existing_data_raises_update_failed(self) -> None:
        from homeassistant.helpers.update_coordinator import UpdateFailed

        hass = HomeAssistant()
        entry = ConfigEntry({"host": "192.168.1.144", "name": "Samsung Q990F", "token": "tok"})
        client = _StubClient()
        coord = SoundbarCoordinator(hass, client, entry)
        coord.data = {Feature.SWITCH_BINARY: {"value": True}}
        coord._last_power_on = True
        coord.sb.poll_all = AsyncMock(return_value={})

        with self.assertRaises(UpdateFailed):
            await coord._async_update_data()

    async def test_standby_grace_false_when_power_unknown(self) -> None:
        hass = HomeAssistant()
        entry = ConfigEntry({"host": "192.168.1.144", "name": "Samsung Q990F", "token": "tok"})
        client = _StubClient()
        coord = SoundbarCoordinator(hass, client, entry, standby_grace_seconds=60.0)
        client.is_connected = False
        coord._disconnected_since = 9999999999.0
        coord._last_power_on = None
        self.assertFalse(coord.is_standby_grace)
