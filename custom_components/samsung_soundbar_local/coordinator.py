"""Push + fallback-polling DataUpdateCoordinator for Samsung Soundbar (Local MSF)."""

from __future__ import annotations

import asyncio
from datetime import timedelta
import logging
import time
from typing import Any, Callable, Dict, Optional

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_HOST, CONF_NAME
from homeassistant.core import HomeAssistant
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .commands import Soundbar, coerce_bool, extract_payload
from .const import (
    Attr,
    DEFAULT_NAME,
    DEFAULT_POLL_INTERVAL,
    DOMAIN,
    EVT_CONNECT,
    EVT_DISCONNECT,
    EVT_PREFIX,
    Feature,
    STANDBY_GRACE_SECONDS,
)
from .msf_client import SamsungSoundbarClient, SoundbarConnectionError

_LOGGER = logging.getLogger(__name__)


class SoundbarCoordinator(DataUpdateCoordinator[Dict[str, Any]]):
    """Manages the persistent MSF WSS connection, push merges, and fallback polling."""

    def __init__(
        self,
        hass: HomeAssistant,
        client: SamsungSoundbarClient,
        entry: ConfigEntry,
        *,
        poll_interval: int = DEFAULT_POLL_INTERVAL,
        standby_grace_seconds: float = STANDBY_GRACE_SECONDS,
        initial_backoff: float = 2.0,
        max_backoff: float = 60.0,
    ) -> None:
        super().__init__(
            hass,
            _LOGGER,
            name=f"{DOMAIN}_{entry.data[CONF_HOST]}",
            update_interval=timedelta(seconds=poll_interval),
            config_entry=entry,
        )
        self.client = client
        self.sb = Soundbar(client)
        self.entry = entry
        self.host: str = entry.data[CONF_HOST]
        self.device_name: str = entry.data.get(CONF_NAME) or DEFAULT_NAME
        self._standby_grace_seconds = standby_grace_seconds
        self._initial_backoff = initial_backoff
        self._max_backoff = max_backoff

        self._unsub_events: Optional[Callable[[], None]] = None
        self._reconnect_task: Optional[asyncio.Task] = None
        self._disconnected_since: Optional[float] = None
        self._last_power_on: Optional[bool] = None
        self._static_loaded = False
        self._closing = False
        self._poll_lock = asyncio.Lock()

    @property
    def device_id(self) -> str:
        info = self.section(Feature.DEVICE_INFO)
        return (
            info.get(Attr.HW_DUID)
            or info.get(Attr.SERIAL)
            or info.get(Attr.BLE_MAC)
            or self.host
        )

    @property
    def device_info(self) -> DeviceInfo:
        info = self.section(Feature.DEVICE_INFO)
        sw = self.section(Feature.SW_UPDATE)
        ver = self.section(Feature.VERSION_INFO)
        sw_version = sw.get(Attr.UPDATE_VERSION) or ver.get(Attr.MICOM_VERSION)
        return DeviceInfo(
            identifiers={(DOMAIN, self.device_id)},
            name=self.device_name,
            manufacturer="Samsung",
            model="HW-Q990F",
            serial_number=info.get(Attr.SERIAL),
            sw_version=str(sw_version) if sw_version else None,
        )

    @property
    def is_standby_grace(self) -> bool:
        """True if disconnected recently while known to be in standby, avoiding UI flapping."""
        if self.client.is_connected:
            return False
        if self._disconnected_since is None:
            return False
        if self._last_power_on is not False:
            return False
        return (time.monotonic() - self._disconnected_since) < self._standby_grace_seconds

    def section(self, feature: str) -> Dict[str, Any]:
        val = (self.data or {}).get(feature)
        return val if isinstance(val, dict) else {}

    async def async_start_listeners(self) -> None:
        if self._unsub_events is None:
            self._unsub_events = self.client.on_event(self._handle_msf_event)

    async def async_shutdown(self) -> None:
        self._closing = True
        if self._unsub_events is not None:
            self._unsub_events()
            self._unsub_events = None
        if self._reconnect_task and not self._reconnect_task.done():
            self._reconnect_task.cancel()
            try:
                await self._reconnect_task
            except asyncio.CancelledError:
                pass
        self._reconnect_task = None
        await self.client.close()

    def async_optimistic_update(self, feature: str, patch: Dict[str, Any]) -> None:
        """Apply an immediate local state update before the device push arrives."""
        merged = dict(self.data or {})
        current = dict(merged.get(feature) or {}) if isinstance(merged.get(feature), dict) else {}
        current.update(patch)
        merged[feature] = current
        if feature == Feature.SWITCH_BINARY and "value" in patch:
            self._last_power_on = coerce_bool(patch["value"])
        self.async_set_updated_data(merged)

    async def _handle_msf_event(self, event: str, payload: Dict[str, Any]) -> None:
        if event == EVT_DISCONNECT:
            if self._disconnected_since is None:
                self._disconnected_since = time.monotonic()
            pwr = coerce_bool(self.section(Feature.SWITCH_BINARY).get("value"))
            if pwr is not None:
                self._last_power_on = pwr
            self._schedule_reconnect()
            return

        if event == EVT_CONNECT:
            self._disconnected_since = None
            return

        if not event.startswith(EVT_PREFIX):
            return

        feature = event[len(EVT_PREFIX) :]
        inner = extract_payload(payload)
        if not inner:
            return

        merged = dict(self.data or {})
        current = dict(merged.get(feature) or {}) if isinstance(merged.get(feature), dict) else {}
        current.update(inner)
        merged[feature] = current
        if feature == Feature.SWITCH_BINARY and "value" in inner:
            self._last_power_on = coerce_bool(inner["value"])
        self.async_set_updated_data(merged)

    def _schedule_reconnect(self) -> None:
        if self._closing:
            return
        if self._reconnect_task and not self._reconnect_task.done():
            return
        self._reconnect_task = self.hass.async_create_task(self._reconnect_loop())

    async def _reconnect_loop(self) -> None:
        delay = self._initial_backoff
        while not self._closing and not self.client.is_connected:
            await asyncio.sleep(delay)
            if self._closing or self.client.is_connected:
                break
            try:
                async with self._poll_lock:
                    if self._closing or self.client.is_connected:
                        break
                    await self.client.connect()
                    self._disconnected_since = None
                    _LOGGER.info("Reconnected to Samsung Soundbar %s", self.host)
                    snapshot = await self.sb.poll_all(include_static=not self._static_loaded)
                    if snapshot:
                        merged = dict(self.data or {})
                        merged.update(snapshot)
                        if Feature.DEVICE_INFO in merged:
                            self._static_loaded = True
                        pwr = coerce_bool((merged.get(Feature.SWITCH_BINARY) or {}).get("value"))
                        if pwr is not None:
                            self._last_power_on = pwr
                        self.async_set_updated_data(merged)
                return
            except Exception as exc:
                _LOGGER.debug("Reconnect to %s failed (retry in %.1fs): %s", self.host, delay, exc)
                delay = min(self._max_backoff, delay * 2)

    async def _async_update_data(self) -> Dict[str, Any]:
        """Periodic fallback poll; keeps state fresh even if a push was missed."""
        async with self._poll_lock:
            if not self.client.is_connected:
                try:
                    await self.client.connect()
                    self._disconnected_since = None
                except Exception as exc:
                    if self._disconnected_since is None:
                        self._disconnected_since = time.monotonic()
                    self._schedule_reconnect()
                    if self.is_standby_grace and self.data:
                        return self.data
                    raise UpdateFailed(f"Soundbar {self.host} unreachable: {exc}") from exc

            try:
                snapshot = await self.sb.poll_all(include_static=not self._static_loaded)
            except SoundbarConnectionError as exc:
                if self._disconnected_since is None:
                    self._disconnected_since = time.monotonic()
                self._schedule_reconnect()
                if self.is_standby_grace and self.data:
                    return self.data
                raise UpdateFailed(str(exc)) from exc

            if not snapshot:
                if self._disconnected_since is None:
                    self._disconnected_since = time.monotonic()
                if self.is_standby_grace and self.data:
                    return self.data
                raise UpdateFailed("Soundbar poll returned empty state")

            merged = dict(self.data or {})
            merged.update(snapshot)
            if Feature.DEVICE_INFO in merged:
                self._static_loaded = True
            pwr = coerce_bool((merged.get(Feature.SWITCH_BINARY) or {}).get("value"))
            if pwr is not None:
                self._last_power_on = pwr
            return merged
