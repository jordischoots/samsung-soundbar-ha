# Samsung Soundbar (Local MSF) for Home Assistant

Full local LAN control for Samsung Q-series soundbars (tested on **HW-Q990F**) over Samsung's **MultiScreen Framework (MSF)** WebSocket protocol (`wss://<ip>:8002/api/v2/channels/com.samsung.av.devicecontrol`), paired with a zero-dependency custom Lovelace card.

- **100% local LAN** after a one-time BLE token fetch — no Samsung cloud account required.
- **Real-time push updates** (`s2m.av.*`) with 30 s fallback polling, automatic reconnect, and standby grace handling.
- **Clean-room open source**: zero vendor-owned certificates or keys are bundled in this repository.

<img width="519" height="739" alt="Samsung Soundbar Lovelace Card" src="https://github.com/user-attachments/assets/bd69527d-a80d-4946-8b7c-7f11fbe0d9c0" />

---

## Features

- **Media Player**: Power, volume (`0–100`), mute, input source (`TV ARC/eARC`, `HDMI 1`, `HDMI 2`, `D-IN`, `WIFI`, `BT`), sound mode (`Standard`, `Surround`, `Game Pro`, `Adaptive Sound`), audio codec (`DOLBY ATMOS`, `STEREO PCM`, etc.), playback transport, and track metadata.
- **Audio Switches**: Night Mode, Bass Boost, Moderate Bass, Voice Enhancement, Virtual Surround, SpaceFit Sound Pro, Active Voice Amplifier (AVA), Bluetooth Pairing Mode.
- **Tone & Sync Sliders**: Subwoofer Level (`-12..+6 dB`), Bass (`-6..+6 dB`), Treble (`-6..+6 dB`), Audio Sync (`0..300 ms`).
- **7-Band Equalizer**: Preset selector (`NONE`, `POP`, `JAZZ`, `CLASSIC`, `CUSTOM`) + individual sliders (`150 Hz`, `300 Hz`, `600 Hz`, `1.2 kHz`, `2.5 kHz`, `5 kHz`, `10 kHz`).
- **11.1.4 Channel Mixer**: Per-speaker levels (`Center`, `Side`, `Wide`, `Front Top`, `Rear`, `Rear Top`, `Rear Side`, `-6..+6 dB`) + Reset button.
- **System & Diagnostics**: Voice Guide toggle + language selector, Auto Update, Firmware check/start, Q-Symphony status, Subwoofer link, Active Inputs, Network Info, Speaker Group, Built-in Mic, Chromecast agreement/usage toggles, plus domain services (`set_device_name`, `set_channel_volume`, `set_eq_band`, `set_group_config`, `send_raw_command`).
- **Custom Lovelace UI**: [samsung-soundbar-card.js](samsung-soundbar-card.js) — zero-dependency Shadow DOM Web Component exposing every feature in a compact 4-tab console.

---

## Step 1 — Get Your Permanent MSF Token (One-Time Setup)

### Why is a token needed?
Samsung Q-series soundbars (`TokenAuthSupport: true`) reject unauthenticated connections on port `8002` with `ms.error: "No Authorized"`, and they do **not** accept tokens from the older port `1516` JSON-RPC API. Because a soundbar has no on-screen "Allow" popup like a Samsung TV, the soundbar mints its LAN MSF token **exclusively over BLE (`reqMSFToken`)** using a zero-interaction hashed-serial handshake.

> **Good to know:** Fetching the token does **not** reset or touch your Wi-Fi configuration, and the token is permanent once issued.

### What if Home Assistant does NOT have Bluetooth (or is far from the soundbar)?
**Your Home Assistant server does NOT need Bluetooth at all!**

Once you fetch the token once, Home Assistant communicates with the soundbar **100% over Wi-Fi/LAN (port `8002`)**. You only need Bluetooth for ~5 seconds during initial setup on **any device that can walk near the soundbar**:

1. **Any laptop (Linux, macOS, or Windows)** with Bluetooth — bring it within ~5 meters of the soundbar and run `tools/fetch_token.py`.
2. **A Raspberry Pi / mini-PC** temporarily placed near the soundbar.
3. **Fallback (no Bluetooth computer available):** If you have a rooted Android phone with the official **Samsung Sound** app paired to the soundbar, the issued MSF token is stored in the app's Flutter preferences (`deviceTokenRepository`).

### 1A. Extract `public_key.pem` from the official Samsung Sound APK
Because this repository does not redistribute vendor-owned files, `tools/fetch_token.py` requires the RSA-3072 public key that the soundbar firmware expects during the encrypted BLE `sendKey` handshake. You only need this file once to fetch your token (Home Assistant never uses it).

1. Download the official **Samsung Sound** Android app (`com.sec.android.av.samsungsound`, e.g. from Google Play via ADB pull or an APK mirror such as APKMirror / APKPure).
2. Extract `public_key.pem`:
   - **If you have a `.apk` file:**
     ```bash
     unzip -j samsung_sound.apk "assets/flutter_assets/assets/keys/public_key.pem" -d .
     ```
   - **If you have a `.xapk` bundle:**
     ```bash
     unzip -j samsung_sound.xapk "com.sec.android.av.samsungsound.apk" -d /tmp/sb_apk
     unzip -j /tmp/sb_apk/com.sec.android.av.samsungsound.apk "assets/flutter_assets/assets/keys/public_key.pem" -d .
     ```
   You should now have `public_key.pem` in your current directory.

### 1B. Run `tools/fetch_token.py`

1. **Find your soundbar's Serial Number** (14–15 characters, e.g. `0A1B2C3D4E5678F`):
   - In the **SmartThings** or **Samsung Sound** app: open your soundbar → menu → **Information** → **Serial number**, **or**
   - Read the sticker on the underside/back of the soundbar.

2. **Make sure the soundbar is powered on** and your computer is within Bluetooth range.

   *Linux note:* make sure Bluetooth is enabled and unblocked:
   ```bash
   sudo systemctl start bluetooth
   rfkill unblock bluetooth
   bluetoothctl power on
   ```

3. **Run the token fetcher** (auto-scans for the soundbar over BLE):

   With [`uv`](https://docs.astral.sh/uv/) (recommended — installs dependencies automatically in an ephemeral env):
   ```bash
   uv run --with bleak --with cryptography --with dbus-fast \
     python3 tools/fetch_token.py \
     --serial "YOUR_SERIAL_NUMBER" \
     --pubkey ./public_key.pem
   ```

   Or with standard `pip`:
   ```bash
   pip install bleak cryptography dbus-fast
   python3 tools/fetch_token.py \
     --serial "YOUR_SERIAL_NUMBER" \
     --pubkey ./public_key.pem
   ```

   *(If auto-scan doesn't pick up your model automatically, pass `--address AA:BB:CC:DD:EE:FF` with the soundbar's Bluetooth MAC — typically Wi-Fi MAC + 1.)*

4. **Save the output:**
   ```text
   === SUCCESS ===
   MSF Token : 12345678
   Client UUID: 8e84531c-b7fd-4886-b4fc-5f6fe9cdb5f6
   ```
   Copy both values — you will paste them into Home Assistant in Step 2. (You can delete `public_key.pem` and the APK afterwards.)

---

## Step 2 — Install the Home Assistant Integration

### Option A: HACS (Custom Repository)
1. Open **HACS → Integrations → ⋮ → Custom repositories**.
2. Add this repository URL with category **Integration**, then install **Samsung Soundbar (Local MSF)**.
3. Restart Home Assistant.

### Option B: Manual Install
1. Copy `custom_components/samsung_soundbar_local/` into your Home Assistant `/config/custom_components/` folder.
2. Restart Home Assistant.

### Configure the Integration
1. Go to **Settings → Devices & Services → Add Integration**.
2. Search for **Samsung Soundbar (Local MSF)**.
3. Enter:
   - **Host / IP Address**: your soundbar's LAN IP (e.g. `192.168.1.144`)
   - **Display Name**: e.g. `Samsung Q990F`
   - **MSF Token**: the token printed by `tools/fetch_token.py`
   - **Client UUID**: the UUID printed by `tools/fetch_token.py`
   - **Skip Samsung CA verification**: leave **checked** (uses TLS over local LAN without requiring bundled Samsung CA certificates)

All entities will populate automatically under a single Home Assistant device.

---

## Step 3 — Install the Custom Lovelace UI Card

1. Copy `samsung-soundbar-card.js` to `/config/www/samsung-soundbar-card.js`.
2. In Home Assistant, go to **Settings → Dashboards → ⋮ → Resources → Add Resource**:
   - **URL**: `/local/samsung-soundbar-card.js?v=1`
   - **Resource type**: `JavaScript Module`
3. Add the card to your dashboard (YAML / Manual card):
   ```yaml
   type: custom:samsung-soundbar-card
   entity: media_player.samsung_q990f
   title: Samsung HW-Q990F
   ```

---

## Development & Tests

```bash
# Python unit tests (MSF protocol, push coordinator, all 6 entity platforms)
uv run --with pytest --with websockets --with voluptuous pytest -v

# Lovelace card Shadow DOM smoke tests
node tests/test_soundbar_card.mjs
```

## License

MIT — see [LICENSE](LICENSE). This project is an independent, clean-room interoperability integration and is not affiliated with or endorsed by Samsung Electronics.
