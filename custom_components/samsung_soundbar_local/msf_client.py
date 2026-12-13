"""Async WSS MSF control client for Samsung soundbars (port 8002)."""

from __future__ import annotations

import asyncio
import json
import logging
import ssl
import time
import uuid as uuid_lib
from typing import Any, Awaitable, Callable, Dict, List, Optional, Tuple, Union
from urllib.parse import quote

from .const import (
    API_PATH,
    CHANNEL_NAME,
    CMD_PREFIX,
    EMIT_METHOD,
    EVT_CHANNEL_PING,
    EVT_CONNECT,
    EVT_DISCONNECT,
    EVT_ERROR,
    EVT_PREFIX,
    EVT_TIMEOUT,
    EVT_UNAUTHORIZED,
    LIBVERSION_EVENT,
    PING_EVENT,
    PING_INTERVAL,
    PING_TIMEOUT,
    PONG_DATA,
    SECURE_PORT,
    TARGET_BROADCAST,
)

_LOGGER = logging.getLogger(__name__)

EventCallback = Callable[[str, Dict[str, Any]], Union[None, Awaitable[None]]]


class SoundbarConnectionError(RuntimeError):
    """Raised when connecting or authenticating to the soundbar fails."""


class SamsungSoundbarClient:
    """Persistent async WSS client for Samsung MSF com.samsung.av.devicecontrol."""

    def __init__(
        self,
        host: str,
        token: Optional[str] = None,
        *,
        port: int = SECURE_PORT,
        name: str = "HomeAssistant",
        uuid: Optional[str] = None,
        insecure_ssl: bool = True,
        ca_cert_path: Optional[str] = None,
        connect_timeout: float = 8.0,
        request_timeout: float = 5.0,
    ) -> None:
        self.host = host
        self.port = port
        self.token = token
        self.name = name
        self.uuid = uuid or str(uuid_lib.uuid4())
        self.insecure_ssl = insecure_ssl
        self.ca_cert_path = ca_cert_path
        self.connect_timeout = connect_timeout
        self.request_timeout = request_timeout

        self._ws: Optional[Any] = None
        self._client_id: Optional[str] = None
        self._seq = 0
        self._connected = asyncio.Event()
        self._connect_error: Optional[Exception] = None
        self._connect_lock = asyncio.Lock()
        self._closing = False
        self._reader_task: Optional[asyncio.Task] = None
        self._ping_task: Optional[asyncio.Task] = None
        self._last_ping_seen = 0.0

        # Pending request futures keyed by (feature, seqId) + fallback per-feature list
        self._pending_seq: Dict[Tuple[str, str], asyncio.Future] = {}
        self._pending_feature: Dict[str, List[asyncio.Future]] = {}
        self._event_callbacks: List[EventCallback] = []
        self.device_info: Dict[str, Any] = {}

    def build_uri(self) -> str:
        """Build exact Samsung MSF WebSocket URI (plain URL-encoded name, not base64)."""
        q = f"name={quote(self.name, safe='')}&uuid={quote(self.uuid, safe='')}"
        if self.token:
            q += f"&token={quote(self.token, safe='')}"
        scheme = "wss" if self.port == SECURE_PORT else "ws"
        return f"{scheme}://{self.host}:{self.port}{API_PATH}channels/{CHANNEL_NAME}?{q}"

    def _ssl_context(self) -> Optional[ssl.SSLContext]:
        if self.port != SECURE_PORT:
            return None
        if self.insecure_ssl or not self.ca_cert_path:
            return ssl._create_unverified_context()
        ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        ctx.check_hostname = False
        ctx.verify_mode = ssl.CERT_REQUIRED
        ctx.load_verify_locations(cafile=self.ca_cert_path)
        return ctx

    @property
    def is_connected(self) -> bool:
        return self._connected.is_set() and self._ws is not None

    @property
    def client_id(self) -> Optional[str]:
        return self._client_id

    def on_event(self, callback: EventCallback) -> Callable[[], None]:
        """Register an async or sync (event_uri, payload) callback."""
        self._event_callbacks.append(callback)

        def _unsub() -> None:
            try:
                self._event_callbacks.remove(callback)
            except ValueError:
                pass

        return _unsub

    async def connect(self) -> None:
        """Connect to the soundbar WSS channel and wait for ms.channel.connect."""
        async with self._connect_lock:
            if self.is_connected:
                return
            import websockets

            # Ensure any stale socket/tasks are cleaned up before reconnecting
            if self._ws is not None or self._reader_task is not None:
                await self._cleanup_connection()

            uri = self.build_uri()
            _LOGGER.debug("Connecting to Samsung Soundbar MSF: %s", self.host)
            ssl_ctx = await asyncio.to_thread(self._ssl_context)
            try:
                ws = await asyncio.wait_for(
                    websockets.connect(
                        uri,
                        ssl=ssl_ctx,
                        max_size=10 * 1024 * 1024,
                        ping_interval=None,
                    ),
                    timeout=self.connect_timeout,
                )
            except Exception as exc:
                raise SoundbarConnectionError(
                    f"connect to {self.host}:{self.port} failed: {exc}"
                ) from exc

            self._ws = ws
            self._closing = False
            self._connect_error = None
            self._connected.clear()
            self._last_ping_seen = time.monotonic()
            self._reader_task = asyncio.create_task(self._reader_loop(ws))
            try:
                await asyncio.wait_for(self._connected.wait(), timeout=self.connect_timeout)
            except asyncio.TimeoutError as exc:
                await self._cleanup_connection()
                raise SoundbarConnectionError(
                    "soundbar did not send ms.channel.connect (invalid/missing token?)"
                ) from exc
            if self._connect_error is not None:
                err = self._connect_error
                await self._cleanup_connection()
                raise SoundbarConnectionError(f"soundbar rejected connection: {err}") from err

    def _fail_pending(self, reason: str) -> None:
        for fut in list(self._pending_seq.values()):
            if not fut.done():
                fut.set_exception(SoundbarConnectionError(reason))
        self._pending_seq.clear()
        for futs in self._pending_feature.values():
            for fut in futs:
                if not fut.done():
                    fut.set_exception(SoundbarConnectionError(reason))
        self._pending_feature.clear()

    async def _cleanup_connection(self) -> None:
        self._connected.clear()
        for task in (self._ping_task, self._reader_task):
            if task and not task.done():
                task.cancel()
        self._ping_task = None
        self._reader_task = None
        if self._ws is not None:
            try:
                await self._ws.close()
            except Exception:
                pass
            self._ws = None
        self._fail_pending("connection closed")

    async def close(self) -> None:
        """Close the WebSocket and cancel background tasks."""
        self._closing = True
        await self._cleanup_connection()

    async def _send(self, obj: Dict[str, Any]) -> None:
        if self._ws is None:
            raise SoundbarConnectionError("not connected")
        try:
            await self._ws.send(json.dumps(obj, separators=(",", ":")))
        except Exception as exc:
            raise SoundbarConnectionError(f"send failed: {exc}") from exc

    async def _emit(self, event: str, data: Any, to: str = TARGET_BROADCAST) -> None:
        await self._send(
            {
                "method": EMIT_METHOD,
                "params": {"event": event, "data": data, "to": to},
            }
        )

    async def _reader_loop(self, ws: Any) -> None:
        try:
            async for raw in ws:
                try:
                    await self._handle_frame(raw)
                except Exception as exc:
                    _LOGGER.debug("error handling MSF frame: %s", exc)
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            if not self._closing:
                _LOGGER.debug("MSF WebSocket closed (%s): %s", self.host, exc)
        finally:
            # Only tear down state if this reader still owns the active socket
            if self._ws is ws:
                was_connected = self._connected.is_set()
                self._connected.clear()
                self._ws = None
                if self._ping_task and not self._ping_task.done():
                    self._ping_task.cancel()
                    self._ping_task = None
                self._fail_pending("connection closed")
                if was_connected and not self._closing:
                    await self._dispatch_event(EVT_DISCONNECT, {"reason": "closed"})

    async def _ping_loop(self) -> None:
        try:
            while not self._closing and self._connected.is_set():
                await asyncio.sleep(PING_INTERVAL)
                if not self._connected.is_set():
                    break
                if time.monotonic() - self._last_ping_seen > PING_TIMEOUT:
                    _LOGGER.warning("MSF keepalive timeout on %s; closing socket", self.host)
                    if self._ws is not None:
                        await self._ws.close()
                    break
                target = self._client_id or TARGET_BROADCAST
                try:
                    await self._emit(PING_EVENT, PONG_DATA, to=target)
                except Exception:
                    break
        except asyncio.CancelledError:
            pass

    async def _handle_frame(self, raw: Union[str, bytes]) -> None:
        if isinstance(raw, bytes):
            try:
                json_len = int.from_bytes(raw[:2], "big")
                envelope = json.loads(raw[2 : 2 + json_len])
            except Exception:
                _LOGGER.debug("unparseable binary MSF frame")
                return
        else:
            try:
                envelope = json.loads(raw)
            except ValueError:
                _LOGGER.debug("non-JSON MSF frame: %r", raw[:120])
                return

        if not isinstance(envelope, dict):
            return

        event = envelope.get("event") or ""
        params = envelope.get("params") if isinstance(envelope.get("params"), dict) else {}
        data = envelope.get("data", params.get("data"))

        if event == EVT_CONNECT:
            if isinstance(data, dict):
                self.device_info = data
                self._client_id = data.get("id") or data.get("messageId")
                if not self._client_id and isinstance(data.get("clients"), list):
                    for c in data["clients"]:
                        if isinstance(c, dict) and c.get("id"):
                            self._client_id = c["id"]
                            break
                if data.get("token"):
                    self.token = str(data["token"])
            self._last_ping_seen = time.monotonic()
            self._connected.set()
            # SDK handshake + keepalive
            try:
                await self._emit(
                    LIBVERSION_EVENT,
                    LIBVERSION_EVENT,
                    to=self._client_id or TARGET_BROADCAST,
                )
            except Exception:
                pass
            if self._ping_task is None or self._ping_task.done():
                self._ping_task = asyncio.create_task(self._ping_loop())
            await self._dispatch_event(EVT_CONNECT, data if isinstance(data, dict) else {})
            return

        if event == EVT_CHANNEL_PING:
            self._last_ping_seen = time.monotonic()
            return

        if event in (EVT_ERROR, EVT_TIMEOUT, EVT_UNAUTHORIZED):
            _LOGGER.warning("MSF %s: %s", event, data)
            if event in (EVT_TIMEOUT, EVT_UNAUTHORIZED):
                self._connect_error = SoundbarConnectionError(f"{event}: {data}")
                self._fail_pending(f"{event}")
                if self._ws is not None:
                    try:
                        await self._ws.close()
                    except Exception:
                        pass
                self._connected.set()  # wake connect() waiter immediately to raise _connect_error
            await self._dispatch_event(event, data if isinstance(data, dict) else {"raw": data})
            return

        if event == EVT_DISCONNECT:
            self._connected.clear()
            self._fail_pending("ms.channel.disconnect")
            if self._ws is not None:
                try:
                    await self._ws.close()
                except Exception:
                    pass
            await self._dispatch_event(EVT_DISCONNECT, data if isinstance(data, dict) else {})
            return

        if event.startswith(EVT_PREFIX):
            feature = event[len(EVT_PREFIX) :]
            parsed = self._parse_event_data(data)
            self._resolve_pending(feature, parsed)
            await self._dispatch_event(event, parsed)

    @staticmethod
    def _parse_event_data(data: Any) -> Dict[str, Any]:
        if data is None:
            return {}
        if isinstance(data, str):
            try:
                obj = json.loads(data)
                if isinstance(obj, dict):
                    return obj
                return {}
            except ValueError:
                return {}
        if isinstance(data, dict):
            return data
        return {}

    def _resolve_pending(self, feature: str, parsed: Dict[str, Any]) -> None:
        if not parsed:
            return
        seq = parsed.get("seqId")
        if seq is not None:
            fut = self._pending_seq.pop((feature, str(seq)), None)
            if fut is not None and not fut.done():
                fut.set_result(parsed)
            return
        # Only fall back to per-feature queue when seqId is absent AND it's not an unsolicited event.* push
        msg_type = str(parsed.get("type") or "")
        if msg_type.startswith("event."):
            return
        futs = self._pending_feature.get(feature)
        if futs:
            while futs:
                fut = futs.pop(0)
                if not fut.done():
                    fut.set_result(parsed)
                    break

    async def _dispatch_event(self, event: str, payload: Dict[str, Any]) -> None:
        for cb in list(self._event_callbacks):
            try:
                res = cb(event, payload)
                if asyncio.iscoroutine(res):
                    await res
            except Exception as exc:
                _LOGGER.debug("MSF event callback error for %s: %s", event, exc)

    async def request(
        self,
        feature: str,
        command_type: str,
        payload: Optional[Dict[str, Any]] = None,
        *,
        expect_payload: bool = True,
        timeout: Optional[float] = None,
    ) -> Dict[str, Any]:
        """Send m2s.av.<feature> and optionally await the matching s2m.av.<feature> reply."""
        if not self.is_connected:
            raise SoundbarConnectionError("not connected")
        self._seq += 1
        seq_str = str(self._seq)
        body = {
            "type": command_type,
            "seqId": seq_str,
            "payload": payload if payload is not None else {},
        }
        event_uri = f"{CMD_PREFIX}{feature}"

        if not expect_payload:
            await self._emit(event_uri, json.dumps(body, separators=(",", ":")))
            return {}

        loop = asyncio.get_running_loop()
        fut: asyncio.Future = loop.create_future()
        self._pending_seq[(feature, seq_str)] = fut
        self._pending_feature.setdefault(feature, []).append(fut)
        try:
            await self._emit(event_uri, json.dumps(body, separators=(",", ":")))
            return await asyncio.wait_for(fut, timeout=timeout or self.request_timeout)
        except asyncio.TimeoutError as exc:
            raise TimeoutError(
                f"timeout waiting for {EVT_PREFIX}{feature} reply (type={command_type})"
            ) from exc
        finally:
            self._pending_seq.pop((feature, seq_str), None)
            futs = self._pending_feature.get(feature)
            if futs and fut in futs:
                futs.remove(fut)

    async def send_raw(
        self,
        feature: str,
        command_type: str,
        payload: Optional[Dict[str, Any]] = None,
        *,
        expect_payload: bool = False,
    ) -> Dict[str, Any]:
        """Send an arbitrary m2s.av.<feature> command."""
        return await self.request(
            feature, command_type, payload or {}, expect_payload=expect_payload
        )
