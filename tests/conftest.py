"""Shared Home Assistant stubs for offline unit testing."""

from __future__ import annotations

import asyncio
import sys
import types
from pathlib import Path
from typing import Any, Dict, List
from unittest.mock import MagicMock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))


def install_ha_stubs() -> None:
    if "homeassistant" in sys.modules:
        return

    ha = types.ModuleType("homeassistant")
    sys.modules["homeassistant"] = ha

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

    ha_def = types.ModuleType("homeassistant.data_entry_flow")
    ha_def.FlowResult = Dict[str, Any]
    sys.modules["homeassistant.data_entry_flow"] = ha_def

    ha_exc = types.ModuleType("homeassistant.exceptions")
    ha_exc.ConfigEntryNotReady = type("ConfigEntryNotReady", (Exception,), {})
    sys.modules["homeassistant.exceptions"] = ha_exc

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

    # homeassistant.components.*
    ha_comp = types.ModuleType("homeassistant.components")
    sys.modules["homeassistant.components"] = ha_comp

    # media_player
    ha_mp = types.ModuleType("homeassistant.components.media_player")

    class MediaPlayerDeviceClass:
        SPEAKER = "speaker"

    class MediaPlayerState:
        ON = "on"
        OFF = "off"
        PLAYING = "playing"
        PAUSED = "paused"
        IDLE = "idle"

    class MediaPlayerEntityFeature:
        PAUSE = 1
        SEEK = 2
        VOLUME_SET = 4
        VOLUME_MUTE = 8
        PREVIOUS_TRACK = 16
        NEXT_TRACK = 32
        TURN_ON = 128
        TURN_OFF = 256
        VOLUME_STEP = 1024
        SELECT_SOURCE = 2048
        STOP = 4096
        PLAY = 16384
        SELECT_SOUND_MODE = 65536

    class MediaPlayerEntity:
        pass

    ha_mp.MediaPlayerDeviceClass = MediaPlayerDeviceClass
    ha_mp.MediaPlayerState = MediaPlayerState
    ha_mp.MediaPlayerEntityFeature = MediaPlayerEntityFeature
    ha_mp.MediaPlayerEntity = MediaPlayerEntity
    sys.modules["homeassistant.components.media_player"] = ha_mp

    # switch
    ha_sw = types.ModuleType("homeassistant.components.switch")
    ha_sw.SwitchEntity = type("SwitchEntity", (), {})
    sys.modules["homeassistant.components.switch"] = ha_sw

    # number
    ha_num = types.ModuleType("homeassistant.components.number")

    class NumberMode:
        SLIDER = "slider"
        BOX = "box"

    ha_num.NumberEntity = type("NumberEntity", (), {})
    ha_num.NumberMode = NumberMode
    sys.modules["homeassistant.components.number"] = ha_num

    # select
    ha_sel = types.ModuleType("homeassistant.components.select")
    ha_sel.SelectEntity = type("SelectEntity", (), {})
    sys.modules["homeassistant.components.select"] = ha_sel

    # button
    ha_btn = types.ModuleType("homeassistant.components.button")
    ha_btn.ButtonEntity = type("ButtonEntity", (), {})
    sys.modules["homeassistant.components.button"] = ha_btn

    # sensor
    ha_sen = types.ModuleType("homeassistant.components.sensor")
    ha_sen.SensorEntity = type("SensorEntity", (), {})
    sys.modules["homeassistant.components.sensor"] = ha_sen


install_ha_stubs()
