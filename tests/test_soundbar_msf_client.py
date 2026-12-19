"""Tests for Samsung Soundbar local MSF client and command facade."""

from __future__ import annotations

import asyncio
import json
import sys
import unittest
from pathlib import Path
from typing import Any, List

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from custom_components.samsung_soundbar_local.const import Attr, DOMAIN, Feature
from custom_components.samsung_soundbar_local.msf_client import SamsungSoundbarClient
from custom_components.samsung_soundbar_local.commands import Soundbar


class _FakeWS:
    def __init__(self) -> None:
        self.sent: List[dict[str, Any]] = []
        self.closed = False

    async def send(self, raw: str) -> None:
        self.sent.append(json.loads(raw))

    async def close(self) -> None:
        self.closed = True


class TestMsfClientAndCommands(unittest.IsolatedAsyncioTestCase):
    def test_build_uri_plain_name_not_base64(self) -> None:
        client = SamsungSoundbarClient(
            "192.168.1.144",
            token="12345678",
            name="Home Assistant",
            uuid="u-123",
        )
        uri = client.build_uri()
        self.assertEqual(
            uri,
            "wss://192.168.1.144:8002/api/v2/channels/com.samsung.av.devicecontrol"
            "?name=Home%20Assistant&uuid=u-123&token=12345678",
        )
        self.assertEqual(DOMAIN, "samsung_soundbar_local")

    async def test_connect_captures_token_and_sends_msf_version2(self) -> None:
        client = SamsungSoundbarClient("192.168.1.144", name="HomeAssistant", uuid="u-1")
        ws = _FakeWS()
        client._ws = ws

        await client._handle_frame(
            json.dumps(
                {
                    "event": "ms.channel.connect",
                    "data": {
                        "id": "client-42",
                        "token": "issued-tok",
                        "clients": [{"id": "client-42"}],
                    },
                }
            )
        )

        self.assertTrue(client.is_connected)
        self.assertEqual(client.client_id, "client-42")
        self.assertEqual(client.token, "issued-tok")
        self.assertTrue(
            any(
                m.get("method") == "ms.channel.emit"
                and m.get("params", {}).get("event") == "msfVersion2"
                for m in ws.sent
            )
        )
        await client.close()

    async def test_request_matches_seqid_while_push_interleaves(self) -> None:
        client = SamsungSoundbarClient("192.168.1.144", token="tok", uuid="u-1")
        ws = _FakeWS()
        client._ws = ws
        client._connected.set()

        pushes: List[tuple[str, Any]] = []
        client.on_event(lambda ev, payload: pushes.append((ev, payload)))

        req_task = asyncio.create_task(client.request(Feature.AUDIO, "get.audio", timeout=2.0))
        await asyncio.sleep(0.02)

        # Verify request was sent with seqId "1"
        self.assertEqual(len(ws.sent), 1)
        sent_data = json.loads(ws.sent[0]["params"]["data"])
        self.assertEqual(sent_data["type"], "get.audio")
        seq = sent_data["seqId"]

        # Unsolicited push for another feature arrives first
        await client._handle_frame(
            json.dumps(
                {
                    "event": "s2m.av.soundmode",
                    "data": json.dumps(
                        {
                            "type": "event.soundmode",
                            "payload": {Attr.SOUNDMODE: "surround"},
                        }
                    ),
                }
            )
        )

        # Matching audio reply arrives second
        await client._handle_frame(
            json.dumps(
                {
                    "event": "s2m.av.audio",
                    "data": json.dumps(
                        {
                            "type": "response.audio",
                            "seqId": seq,
                            "payload": {"volume": 15, "mute": False},
                        }
                    ),
                }
            )
        )

        reply = await req_task
        self.assertEqual(reply["payload"]["volume"], 15)
        self.assertFalse(reply["payload"]["mute"])
        self.assertTrue(
            any(ev == "s2m.av.soundmode" and p["payload"][Attr.SOUNDMODE] == "surround" for ev, p in pushes)
        )
        await client.close()

    async def test_stringified_and_dict_payloads_and_malformed_frame_resilience(self) -> None:
        client = SamsungSoundbarClient("192.168.1.144", token="tok", uuid="u-1")
        client._ws = _FakeWS()
        client._connected.set()

        seen: List[tuple[str, Any]] = []
        client.on_event(lambda ev, payload: seen.append((ev, payload)))

        # Malformed JSON must not raise
        await client._handle_frame("not-valid-json{{{")
        # ms.error must not raise
        await client._handle_frame(json.dumps({"event": "ms.error", "data": {"message": "busy"}}))
        # Dict data payload (not stringified)
        await client._handle_frame(
            json.dumps({"event": "s2m.av.audio", "data": {"payload": {"volume": 20, "mute": True}}})
        )
        # Stringified data payload
        await client._handle_frame(
            json.dumps(
                {
                    "event": "s2m.av.woofer",
                    "data": json.dumps({"payload": {Attr.WOOFER: 4}}),
                }
            )
        )

        self.assertTrue(any(ev == "s2m.av.audio" and p["payload"]["volume"] == 20 for ev, p in seen))
        self.assertTrue(any(ev == "s2m.av.woofer" and p["payload"][Attr.WOOFER] == 4 for ev, p in seen))
        await client.close()

    async def test_soundbar_commands_emit_expected_envelopes(self) -> None:
        client = SamsungSoundbarClient("192.168.1.144", token="tok", uuid="u-1")
        ws = _FakeWS()
        client._ws = ws
        client._connected.set()
        sb = Soundbar(client)

        await sb.set_power(True)
        await sb.set_volume(25)
        await sb.set_woofer(-3)
        await sb.set_tone_bass(2)
        await sb.set_tone_treble(-1)
        await sb.set_eq_mode("POP")
        await sb.set_eq_bands(["1", "0", "-1", "0", "2", "1", "0"])
        await sb.set_channel_volume("Spk_Center", 3)
        await sb.reset_channel_volumes()
        await sb.set_space_fit(True)
        await sb.set_night_mode(True)
        await sb.set_moderate_bass(True)
        await sb.set_audio_sync(125)
        await sb.set_voice_guide_language("DEU")
        await sb.set_device_name("Living Room Q990F")

        events = [(m["params"]["event"], json.loads(m["params"]["data"])) for m in ws.sent]
        by_type = {d["type"]: (ev, d["payload"]) for ev, d in events}

        self.assertEqual(by_type["set.switch.binary"], ("m2s.av.switch.binary", {"value": True}))
        self.assertEqual(by_type["set.audio"], ("m2s.av.audio", {"volume": 25}))
        self.assertEqual(by_type["set.woofer"], ("m2s.av.woofer", {Attr.WOOFER: -3}))
        self.assertEqual(by_type["set.tone.bass"], ("m2s.av.tone", {Attr.BASS: 2}))
        self.assertEqual(by_type["set.tone.treble"], ("m2s.av.tone", {Attr.TREBLE: -1}))
        self.assertEqual(
            by_type["set.channelVolume.channelVolume"],
            ("m2s.av.channelVolume", {Attr.CHANNEL_VOLUME: {"name": "Spk_Center", "value": 3}}),
        )
        self.assertEqual(
            by_type["set.channelVolume.channelReset"],
            ("m2s.av.channelVolume", {Attr.CHANNEL_RESET: True}),
        )
        self.assertEqual(
            by_type["set.advancedaudio.nightmode"],
            ("m2s.av.advancedaudio", {Attr.NIGHTMODE: 1}),
        )
        self.assertEqual(
            by_type["set.advancedaudio.moderatebass"],
            ("m2s.av.advancedaudio", {Attr.MODERATEBASS: 1}),
        )
        self.assertEqual(
            by_type["set.audiosync.audiosync"],
            ("m2s.av.audiosync", {Attr.AUDIOSYNC: 125}),
        )
        self.assertEqual(
            by_type["set.audioPrompt.language"],
            ("m2s.av.audioPrompt", {Attr.LANGUAGE: "DEU"}),
        )
        self.assertEqual(
            by_type["set.devicedetail.devicename"],
            ("m2s.av.devicedetail", {"devicename": "Living Room Q990F"}),
        )
        await client.close()


if __name__ == "__main__":
    unittest.main()


class TestReviewFindingsMsfClient(unittest.IsolatedAsyncioTestCase):
    async def test_mismatched_seqid_and_event_push_do_not_hijack_pending_request(self) -> None:
        client = SamsungSoundbarClient("192.168.1.144", token="tok", uuid="u-1")
        ws = _FakeWS()
        client._ws = ws
        client._connected.set()

        req_task = asyncio.create_task(client.request(Feature.AUDIO, "get.audio", timeout=1.0))
        await asyncio.sleep(0.02)
        sent_seq = json.loads(ws.sent[0]["params"]["data"])["seqId"]

        # Unsolicited same-feature event push (no seqId) must NOT resolve get.audio
        await client._handle_frame(
            json.dumps(
                {
                    "event": "s2m.av.audio",
                    "data": json.dumps({"type": "event.audio", "payload": {"volume": 99}}),
                }
            )
        )
        # Mismatched seqId reply must NOT resolve get.audio
        await client._handle_frame(
            json.dumps(
                {
                    "event": "s2m.av.audio",
                    "data": json.dumps({"type": "response.audio", "seqId": "999", "payload": {"volume": 88}}),
                }
            )
        )
        self.assertFalse(req_task.done())

        # Matching seqId resolves it
        await client._handle_frame(
            json.dumps(
                {
                    "event": "s2m.av.audio",
                    "data": json.dumps({"type": "response.audio", "seqId": sent_seq, "payload": {"volume": 12}}),
                }
            )
        )
        reply = await req_task
        self.assertEqual(reply["payload"]["volume"], 12)
        await client.close()

    async def test_unauthorized_fails_connect_fast_and_disconnect_fails_pending(self) -> None:
        from custom_components.samsung_soundbar_local.msf_client import SoundbarConnectionError

        client = SamsungSoundbarClient("192.168.1.144", token="bad", uuid="u-1")
        ws = _FakeWS()
        client._ws = ws
        client._connected.set()

        req_task = asyncio.create_task(client.request(Feature.AUDIO, "get.audio", timeout=5.0))
        await asyncio.sleep(0.02)
        await client._handle_frame(json.dumps({"event": "ms.channel.unauthorized"}))

        with self.assertRaises(SoundbarConnectionError):
            await asyncio.wait_for(req_task, timeout=0.5)
        self.assertTrue(ws.closed)

    async def test_nested_stringified_payload_and_null_data_handling(self) -> None:
        from custom_components.samsung_soundbar_local.commands import extract_payload

        client = SamsungSoundbarClient("192.168.1.144", token="tok", uuid="u-1")
        seen = []
        client.on_event(lambda ev, p: seen.append((ev, p)))

        # Null / unparseable data produces empty dict, not synthetic keys
        await client._handle_frame(json.dumps({"event": "s2m.av.audio", "data": None}))
        await client._handle_frame(json.dumps({"event": "s2m.av.audio", "data": "not-json"}))
        self.assertEqual(seen[0][1], {})
        self.assertEqual(seen[1][1], {})

        # Nested stringified payload unwraps cleanly
        self.assertEqual(
            extract_payload({"type": "response.audio", "payload": '{"volume": 18}'}),
            {"volume": 18},
        )

    async def test_poll_all_propagates_connection_error_immediately(self) -> None:
        from custom_components.samsung_soundbar_local.msf_client import SoundbarConnectionError

        client = SamsungSoundbarClient("192.168.1.144", token="tok", uuid="u-1")
        sb = Soundbar(client)
        with self.assertRaises(SoundbarConnectionError):
            await sb.poll_all()

    async def test_sound_mode_and_media_track_control_payloads(self) -> None:
        client = SamsungSoundbarClient("192.168.1.144", token="tok", uuid="u-1")
        ws = _FakeWS()
        client._ws = ws
        client._connected.set()
        sb = Soundbar(client)

        await sb.set_sound_mode("surround")
        await sb.media_next()
        await sb.media_previous()

        sent = [(m["params"]["event"], json.loads(m["params"]["data"])) for m in ws.sent]
        self.assertEqual(sent[0], ("m2s.av.soundmode", {"type": "set.soundmode", "seqId": "1", "payload": {Attr.SOUNDMODE: "surround"}}))
        self.assertEqual(sent[1][0], "m2s.av.mediaTrackControl")
        self.assertEqual(sent[2][0], "m2s.av.mediaTrackControl")
        await client.close()
