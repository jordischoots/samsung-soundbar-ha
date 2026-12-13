"""Constants for Samsung Soundbar (Local MSF) integration."""

from __future__ import annotations

import pathlib

DOMAIN = "samsung_soundbar_local"

CONF_TOKEN = "token"
CONF_UUID = "uuid"
CONF_INSECURE_SSL = "insecure_ssl"
CONF_CA_CERT = "ca_cert"
CONF_POLL_INTERVAL = "poll_interval"

DEFAULT_NAME = "Samsung Q990F"
DEFAULT_POLL_INTERVAL = 30
STANDBY_GRACE_SECONDS = 90

SECURE_PORT = 8002
API_PATH = "/api/v2/"
ROUTE = "channels"
CHANNEL_NAME = "com.samsung.av.devicecontrol"

PING_EVENT = "channel.ping"
PONG_DATA = "pong"
LIBVERSION_EVENT = "msfVersion2"
PING_INTERVAL = 5.0
PING_TIMEOUT = 15.0

EVT_CONNECT = "ms.channel.connect"
EVT_READY = "ms.channel.ready"
EVT_CLIENT_CONNECT = "ms.channel.clientConnect"
EVT_CLIENT_DISCONNECT = "ms.channel.clientDisconnect"
EVT_DISCONNECT = "ms.channel.disconnect"
EVT_ERROR = "ms.error"
EVT_TIMEOUT = "ms.channel.timeOut"
EVT_UNAUTHORIZED = "ms.channel.unauthorized"
EVT_CHANNEL_PING = "channel.ping"

TARGET_BROADCAST = "broadcast"
EMIT_METHOD = "ms.channel.emit"

CMD_PREFIX = "m2s.av."
EVT_PREFIX = "s2m.av."

# 7-band EQ frequencies on Samsung Q-series soundbars (index 0..6)
EQ_BAND_LABELS = [
    ("150hz", "EQ 150 Hz"),
    ("300hz", "EQ 300 Hz"),
    ("600hz", "EQ 600 Hz"),
    ("1200hz", "EQ 1.2 kHz"),
    ("2500hz", "EQ 2.5 kHz"),
    ("5000hz", "EQ 5 kHz"),
    ("10000hz", "EQ 10 kHz"),
]

# Friendly labels for HW-Q990F speaker channels
CHANNEL_LABELS = {
    "Spk_Center": "Center",
    "Spk_Side": "Side",
    "Spk_Wide": "Wide",
    "Spk_Front_Top": "Front Top",
    "Spk_Rear": "Rear",
    "Spk_Rear_Top": "Rear Top",
    "Spk_Rear_Side": "Rear Side",
}

# Mapping between soundFrom connectionType labels and set.soundFrom values
SOURCE_LABEL_TO_CMD = {
    "TV ARC/eARC": "digital",
    "D-IN": "digital",
    "HDMI 1": "hdmi1",
    "HDMI 2": "hdmi2",
    "WIFI": "wifi",
    "BT": "bluetooth",
}


class Feature:
    """Feature names == event URI suffix (m2s.av.<feature> / s2m.av.<feature>)."""

    AUDIO = "audio"
    SWITCH_BINARY = "switch.binary"
    SOUNDMODE = "soundmode"
    SOUNDFROM = "soundFrom"
    LAST_CONNECTIONS = "lastConnections"
    WOOFER = "woofer"
    TONE = "tone"
    EQ = "eq"
    CHANNEL_VOLUME = "channelVolume"
    SOUNDSETTING = "soundsetting"
    SPACEFIT_SOUND = "spacefitSound"
    SYMPHONY = "symphony"
    ADVANCEDAUDIO = "advancedaudio"
    AUDIOSYNC = "audiosync"
    MIC = "mic"
    ACTIVE_VOICE_AMPLIFIER = "activeVoiceAmplifier"
    AUDIO_PROMPT = "audioPrompt"
    BT_PAIRING_MODE = "btPairingMode"
    DEVICE_DETAIL = "devicedetail"
    DEVICE_INFO = "deviceinfo"
    VERSION_INFO = "versionInfo"
    NETWORK_INFO = "networkInfo"
    AUTO_UPDATE = "autoUpdate"
    SW_UPDATE = "swUpdate"
    MEDIA_PLAYBACK = "mediaPlayback"
    MEDIA_TRACK_CONTROL = "mediaTrackControl"
    MUSIC_INFO = "musicInfo"
    AUDIO_TRACK_DATA = "audioTrackData"
    PLAYER_INFO = "playerinfo"
    GOOGLE_SUPPORT = "googlesupport"
    VA_SUPPORT = "vasupport"
    GROUP_INFO = "groupinfo"
    GROUP_CONF = "groupconf"
    AUDIO_FEEDBACK = "audiofeedback"


class Attr:
    """SmartThings-style attribute keys used inside MSF payloads."""

    SOUNDMODE = "x.com.samsung.networkaudio.soundmode"
    SUPPORTED_SOUNDMODE = "x.com.samsung.networkaudio.supportedSoundmode"
    DISPLAY_STATUS = "x.com.samsung.networkaudio.displayStatus"
    SOUNDFROM = "x.com.samsung.networkaudio.soundFrom"
    SB_MODE = "x.com.samsung.networkaudio.sbMode"
    NAME = "x.com.samsung.networkaudio.name"
    WOOFER = "x.com.samsung.networkaudio.woofer"
    WOOFER_CONNECTION = "x.com.samsung.networkaudio.connection"
    WOOFER_IDSET = "x.com.samsung.networkaudio.idset"
    BASS = "x.com.samsung.networkaudio.bass"
    TREBLE = "x.com.samsung.networkaudio.treble"
    EQ_NAME = "x.com.samsung.networkaudio.EQname"
    EQ_BAND = "x.com.samsung.networkaudio.EQband"
    ACTION = "x.com.samsung.networkaudio.action"
    CHANNEL_VOLUME = "x.com.samsung.networkaudio.channelVolume"
    CHANNEL_RESET = "x.com.samsung.networkaudio.channelReset"
    SPACEFIT_SOUND = "x.com.samsung.networkaudio.spacefitSound"
    SYMPHONY_STATUS = "x.com.samsung.networkaudio.symphonyStatus"
    SYMPHONY_CONFIG = "x.com.samsung.networkaudio.symphonyConfiguration"
    BASSBOOST = "x.com.samsung.networkaudio.bassboost"
    MODERATEBASS = "x.com.samsung.networkaudio.moderatebass"
    NIGHTMODE = "x.com.samsung.networkaudio.nightmode"
    SOUNDELEVATION = "x.com.samsung.networkaudio.soundelevation"
    VIRTUAL = "x.com.samsung.networkaudio.virtual"
    VOICE_AMPLIFIER = "x.com.samsung.networkaudio.voiceamplifier"
    ACTIVE_VOICE_AMPLIFIER = "x.com.samsung.networkaudio.activeVoiceAmplifier"
    AUDIOSYNC = "x.com.samsung.networkaudio.audiosync"
    AUDIO_PROMPT = "x.com.samsung.networkaudio.audioPrompt"
    LANGUAGE = "x.com.samsung.networkaudio.language"
    SUPPORTED_LIST = "x.com.samsung.networkaudio.supportedList"
    PAIRING_MODE = "x.com.samsung.networkaudio.pairingMode"
    BT_APP_READY = "x.com.samsung.networkaudio.btAppReady"
    AUTO_UPDATE = "x.com.samsung.networkaudio.autoUpdate"
    UPDATE_AVAILABLE = "x.com.samsung.networkaudio.updateAvailable"
    UPDATE_VERSION = "x.com.samsung.networkaudio.updateVersion"
    UPDATE_STATUS = "x.com.samsung.networkaudio.updateStatus"
    UPDATE_PROGRESS = "x.com.samsung.networkaudio.updateProgress"
    UPDATE_ERROR = "x.com.samsung.networkaudio.updateErrorEvent"
    NETWORK_INFO = "x.com.samsung.networkaudio.networkInfo"
    REQUEST_NW_INFO = "x.com.samsung.networkaudio.requestNwInfo"
    MIC_SUPPORT = "x.com.samsung.networkaudio.micsupport"
    SERIAL = "x.com.samsung.networkaudio.serialnumber"
    HW_DUID = "x.com.samsung.networkaudio.hwduid"
    WIFI_MAC = "x.com.samsung.networkaudio.wifimac"
    BT_MAC = "x.com.samsung.networkaudio.bluetoothmac"
    BLE_MAC = "x.com.samsung.networkaudio.blemac"
    P2P_MAC = "x.com.samsung.networkaudio.ptopmac"
    MICOM_VERSION = "x.com.samsung.networkaudio.micomVersion"
    DIAL_VERSION = "x.com.samsung.networkaudio.dialVersion"
    BUYER_CODE = "x.com.samsung.networkaudio.buyercode"
    GOOGLE_TOS = "x.com.samsung.networkaudio.googletosagreement"
    GOOGLE_USAGE = "x.com.samsung.networkaudio.googleusagereport"
    CHROMECAST_SUPPORT = "x.com.samsung.networkaudio.chromecastsupport"
    CHROMECAST_VERSION = "x.com.samsung.networkaudio.chromecastversion"
    DEFAULT_VA = "x.com.samsung.networkaudio.defaultVA"
    SUPPORTED_VA = "x.com.samsung.networkaudio.supportedVA"
    VA_SUPPORT = "x.com.samsung.networkaudio.vasupport"
    LAST_CONNECTIONS = "x.com.samsung.networkaudio.lastConnections"
    MEDIA_MODES = "x.com.st.mediaPlayback.modes"
    MEDIA_SUPPORTED_MODES = "x.com.st.mediaPlayback.supportedModes"
    MEDIA_POSITION = "x.com.st.mediaPlayback.position"
    TRACK_CONTROL_MODES = "x.com.st.mediaTrackControl.modes"
    MUSIC_INFO_PROVIDER = "x.com.samsung.networkaudio.musicInfo.contentProviderName"
    TRACK_TITLE = "x.com.st.audioTrackData.title"
    TRACK_ARTIST = "x.com.st.audioTrackData.artist"
    TRACK_ALBUM = "x.com.st.audioTrackData.album"
    TRACK_THUMBNAIL = "x.com.st.audioTrackData.thumbnail"
    TRACK_DURATION = "x.com.st.audioTrackData.duration"
    IS_SUPPORTED = "x.com.samsung.networkaudio.isSupported"
