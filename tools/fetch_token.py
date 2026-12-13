#!/usr/bin/env python3
"""One-time BLE MSF-token fetcher for Samsung Q-series soundbars (e.g. HW-Q990F).

Run this on ANY Linux/macOS/Windows laptop with Bluetooth within range of the
soundbar (your Home Assistant server does NOT need Bluetooth). No Wi-Fi settings
are touched.

Usage:
    uv run --with bleak --with cryptography --with dbus-fast \
        python3 tools/fetch_token.py \
        --serial "YOUR_SERIAL_NUMBER" \
        --pubkey /path/to/public_key.pem

Where to get public_key.pem:
    Extract assets/flutter_assets/assets/keys/public_key.pem from your own copy
    of the official Samsung Sound Android app (com.sec.android.av.samsungsound).

Optional:
    --address AA:BB:CC:DD:EE:FF   Skip BLE auto-scan and connect directly
    --uuid <uuid4>                Use a specific persistent client UUID
"""

from __future__ import annotations

import argparse
import asyncio
import base64
import hashlib
import json
import logging
import secrets
import sys
import time
import uuid as uuid_lib
from pathlib import Path
from typing import Any, Dict, Optional

from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec, padding, rsa
from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC

_LOGGER = logging.getLogger("fetch_token")

GATT_SERVICE_UUID = "2c6dec8b-6f7e-4808-83cd-ac50369a0f1a"
GATT_CHAR_WRITE_UUID = "7046f515-e786-453f-89bb-4d359420adf8"
GATT_CHAR_NOTIFY_UUID = "a0f6b4c1-c8de-472e-9346-4bbf2891e319"

OP_CODES = {
    "reqProvInfo": "pi",
    "reqStartAuth": "sa",
    "sendHashSn": "hs",
    "reqStartSec": "ss",
    "sendKey": "sk",
    "reqKey": "rk",
    "reqDevConf": "dc",
    "reqMSFToken": "mt",
    "reqEasysetupStop": "es",
}
PLAINTEXT_OPS = {
    "reqProvInfo",
    "reqStartAuth",
    "sendHashSn",
    "reqStartSec",
    "sendKey",
    "reqKey",
}
TYPE_REQUEST, TYPE_NOTIFY, TYPE_ACK = 0, 1, 2


def _msg_id(op: str) -> str:
    return f"{OP_CODES.get(op, 'xx')}.{str(int(time.time() * 1000))[-7:]}"


def _pkcs7_pad(data: bytes) -> bytes:
    pad = 16 - (len(data) % 16)
    return data + bytes([pad]) * pad


def _pkcs7_unpad(data: bytes) -> bytes:
    return data[: -data[-1]]


def _is_error(data: Optional[Dict[str, Any]]) -> Optional[str]:
    if not isinstance(data, dict):
        return None
    code = data.get("errCode")
    if isinstance(code, str) and code and not code.endswith("-000"):
        return code
    return None


class SecureChannel:
    """RSA-3072-OAEP-SHA1 wrapped ECDH P-256 + PBKDF2-HMAC-SHA256 / AES-256-CBC."""

    def __init__(self, rsa_pubkey_path: Path) -> None:
        self._rsa_pubkey_path = rsa_pubkey_path
        self._priv: Optional[ec.EllipticCurvePrivateKey] = None
        self._secret: Optional[bytes] = None

    @property
    def established(self) -> bool:
        return self._secret is not None

    def generate_keypair(self) -> None:
        self._priv = ec.generate_private_key(ec.SECP256R1())

    def encrypted_pubkey_b64(self) -> str:
        assert self._priv is not None
        if not self._rsa_pubkey_path.exists():
            raise FileNotFoundError(
                f"RSA public key not found at {self._rsa_pubkey_path}. "
                "Extract assets/flutter_assets/assets/keys/public_key.pem from the "
                "Samsung Sound APK (com.sec.android.av.samsungsound) and pass --pubkey."
            )
        pub_bytes = self._priv.public_key().public_bytes(
            serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint
        )
        rsa_pub = serialization.load_pem_public_key(self._rsa_pubkey_path.read_bytes())
        if not isinstance(rsa_pub, rsa.RSAPublicKey):
            raise RuntimeError("Provided provisioning key is not an RSA public key")
        wrapped = rsa_pub.encrypt(
            pub_bytes,
            padding.OAEP(mgf=padding.MGF1(hashes.SHA1()), algorithm=hashes.SHA1(), label=None),
        )
        return base64.b64encode(wrapped).decode("ascii")

    def set_device_pubkey_b64(self, b64: str) -> None:
        assert self._priv is not None
        raw = base64.b64decode(b64)
        if len(raw) != 65 or raw[0] != 4:
            raise ValueError(f"Invalid device ECDH public key ({len(raw)} bytes)")
        dev_pub = ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), raw)
        self._secret = self._priv.exchange(ec.ECDH(), dev_pub)

    def encrypt(self, plaintext: str) -> str:
        assert self._secret is not None
        salt, iv = secrets.token_bytes(16), secrets.token_bytes(16)
        key = PBKDF2HMAC(
            algorithm=hashes.SHA256(), length=32, salt=salt, iterations=10000
        ).derive(self._secret)
        enc = Cipher(algorithms.AES(key), modes.CBC(iv)).encryptor()
        ct = enc.update(_pkcs7_pad(plaintext.encode("utf-8"))) + enc.finalize()
        return base64.b64encode(salt + iv + ct).decode("ascii")

    def decrypt(self, b64_text: str) -> str:
        assert self._secret is not None
        frame = base64.b64decode(b64_text)
        salt, iv, ct = frame[0:16], frame[16:32], frame[32:]
        key = PBKDF2HMAC(
            algorithm=hashes.SHA256(), length=32, salt=salt, iterations=10000
        ).derive(self._secret)
        dec = Cipher(algorithms.AES(key), modes.CBC(iv)).decryptor()
        return _pkcs7_unpad(dec.update(ct) + dec.finalize()).decode("utf-8")


async def _bluez_connect_le(device: Any) -> None:
    """On Linux BlueZ 5.7x+, force LE bearer connect for dual-mode soundbars."""
    if not sys.platform.startswith("linux"):
        return
    path = (getattr(device, "details", None) or {}).get("path")
    if not path:
        return
    try:
        from dbus_fast import BusType, Message  # type: ignore
        from dbus_fast.aio import MessageBus  # type: ignore

        bus = await MessageBus(bus_type=BusType.SYSTEM).connect()
        try:
            await bus.call(
                Message(
                    destination="org.bluez",
                    path=path,
                    interface="org.bluez.Bearer.LE1",
                    member="Connect",
                )
            )
        finally:
            bus.disconnect()
    except Exception as exc:
        _LOGGER.debug("BlueZ Bearer.LE1 connect skipped/ignored: %s", exc)


async def _find_soundbar(address: Optional[str]) -> Any:
    from bleak import BleakScanner  # type: ignore

    kw: Dict[str, Any] = {}
    if sys.platform.startswith("linux"):
        kw["bluez"] = {"filters": {"Transport": "le"}}

    if address:
        dev = await BleakScanner.find_device_by_address(address, timeout=15.0, **kw)
        if dev is None:
            raise RuntimeError(f"BLE device {address} not found (is the soundbar nearby and powered on?)")
        return dev

    _LOGGER.info("Scanning BLE for Samsung Soundbar (10 s)...")
    devs = await BleakScanner.discover(timeout=10.0, return_adv=True, **kw)
    for _addr, (d, adv) in devs.items():
        uuids = [u.lower() for u in (adv.service_uuids or [])]
        name = (d.name or "").lower()
        if GATT_SERVICE_UUID in uuids or any(k in name for k in ("q-series", "soundbar", "q990", "q930", "q800")):
            _LOGGER.info("Found soundbar: %s (%s)", d.address, d.name)
            return d
    raise RuntimeError(
        "No Samsung Soundbar found over BLE. Move closer, ensure the soundbar is powered on, or pass --address."
    )


async def fetch_token(
    serial: str,
    pubkey_path: Path,
    address: Optional[str] = None,
    client_uuid: Optional[str] = None,
) -> tuple[str, str]:
    from bleak import BleakClient  # type: ignore

    phone_uuid = client_uuid or str(uuid_lib.uuid4())
    device = await _find_soundbar(address)
    await _bluez_connect_le(device)

    secure = SecureChannel(pubkey_path)
    pending: Dict[str, asyncio.Future] = {}

    def on_notify(_handle: int, data: bytearray) -> None:
        text = bytes(data).decode("ascii", errors="replace")
        try:
            obj = json.loads(text)
        except ValueError:
            if not secure.established:
                return
            obj = json.loads(secure.decrypt(text))
        fut = pending.get(obj.get("id", ""))
        if fut is not None and not fut.done():
            fut.set_result(obj)

    client = BleakClient(device)
    await client.connect()
    try:
        try:
            await client.exchange_mtu(512)
        except Exception:
            pass
        await client.start_notify(GATT_CHAR_NOTIFY_UUID, on_notify)

        async def request(op: str, payload: Optional[Dict[str, Any]] = None, timeout: float = 30.0) -> Dict[str, Any]:
            mid = _msg_id(op)
            fut = asyncio.get_running_loop().create_future()
            pending[mid] = fut
            try:
                env: Dict[str, Any] = {"type": TYPE_REQUEST, "name": op, "id": mid}
                if payload is not None:
                    env["data"] = payload
                raw = json.dumps(env, separators=(",", ":"))
                wire = raw if (op in PLAINTEXT_OPS or not secure.established) else secure.encrypt(raw)
                await client.write_gatt_char(GATT_CHAR_WRITE_UUID, wire.encode("ascii"), response=True)
                return await asyncio.wait_for(fut, timeout=timeout)
            finally:
                pending.pop(mid, None)

        def check_ok(reply: Dict[str, Any], op: str) -> None:
            err = _is_error(reply.get("data"))
            if err:
                raise RuntimeError(f"{op} failed: errCode={err} ({reply})")

        # 1. reqProvInfo
        r = await request("reqProvInfo", {"action": "msftoken"})
        nonce = (r.get("data") or {}).get("nonce")
        if not nonce:
            raise RuntimeError(f"reqProvInfo returned no nonce: {r}")

        # 2. reqStartAuth (conType=4 hashed serial)
        check_ok(await request("reqStartAuth", {"conType": 4}), "reqStartAuth")

        # 3. sendHashSn
        h1 = hashlib.sha512(serial[:14].encode("utf-8")).hexdigest()
        val = hashlib.sha256(h1.encode("ascii") + bytes.fromhex(nonce)).hexdigest()
        check_ok(await request("sendHashSn", {"val": val}, timeout=60.0), "sendHashSn")
        _LOGGER.info("Hashed-serial authentication accepted")

        # 4. Secure channel (RSA-3072-OAEP + ECDH P-256)
        check_ok(await request("reqStartSec"), "reqStartSec")
        secure.generate_keypair()
        enc_b64 = secure.encrypted_pubkey_b64()
        c1, c2 = enc_b64[:256], enc_b64[256:512]
        check_ok(await request("sendKey", {"tSz": len(enc_b64), "sz": len(c1), "val1": c1}), "sendKey(1)")
        check_ok(await request("sendKey", {"tSz": len(enc_b64), "sz": len(c2), "val2": c2}), "sendKey(2)")
        rk = await request("reqKey")
        dev_pub = (rk.get("data") or {}).get("val")
        if not dev_pub:
            raise RuntimeError(f"reqKey returned no public key: {rk}")
        secure.set_device_pubkey_b64(dev_pub)
        _LOGGER.info("Encrypted BLE channel established")

        # 5. reqDevConf + reqMSFToken (encrypted)
        check_ok(await request("reqDevConf"), "reqDevConf")
        mt = await request("reqMSFToken", {"UUID": phone_uuid})
        check_ok(mt, "reqMSFToken")
        token = (mt.get("data") or {}).get("token")
        if not token:
            raise RuntimeError(f"reqMSFToken returned no token: {mt}")
        return str(token), phone_uuid
    finally:
        try:
            await client.stop_notify(GATT_CHAR_NOTIFY_UUID)
            await client.disconnect()
        except Exception:
            pass


def main() -> int:
    parser = argparse.ArgumentParser(description="Fetch permanent MSF LAN token from a Samsung soundbar over BLE.")
    parser.add_argument("--serial", required=True, help="Soundbar serial number (from label or SmartThings/Samsung Sound app)")
    parser.add_argument(
        "--pubkey",
        required=True,
        type=Path,
        help="Path to public_key.pem extracted from Samsung Sound APK (assets/flutter_assets/assets/keys/public_key.pem)",
    )
    parser.add_argument("--address", default=None, help="Optional BLE MAC address (auto-scanned if omitted)")
    parser.add_argument("--uuid", default=None, help="Optional persistent client UUID (generated if omitted)")
    args = parser.parse_args()

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s: %(message)s")
    token, phone_uuid = asyncio.run(fetch_token(args.serial.strip(), args.pubkey, args.address, args.uuid))
    print("\n=== SUCCESS ===")
    print(f"MSF Token : {token}")
    print(f"Client UUID: {phone_uuid}")
    print("\nPaste both values into Home Assistant -> Settings -> Devices & Services -> Add Integration -> Samsung Soundbar (Local MSF).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
