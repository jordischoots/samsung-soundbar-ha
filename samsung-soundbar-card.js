/**
 * Samsung Soundbar (HW-Q990F) — Local MSF Cinema Console Lovelace Card
 * Zero external dependencies — native ES Module Web Component with Shadow DOM.
 */

const AUDIO_SWITCHES = [
  { slug: "night_mode", label: "Night Mode", icon: "🌙" },
  { slug: "bass_boost", label: "Bass Boost", icon: "🔊" },
  { slug: "moderate_bass", label: "Moderate Bass", icon: "🔉" },
  { slug: "voice_enhancement", label: "Voice Enhance", icon: "🗣" },
  { slug: "virtual_surround", label: "Virtual", icon: "🌐" },
  { slug: "spacefit_sound_pro", label: "SpaceFit Pro", icon: "✨" },
  { slug: "active_voice_amplifier", label: "AVA Pro", icon: "🎙" },
  { slug: "bluetooth_pairing", label: "BT Pairing", icon: "📶" },
];

const SYSTEM_SWITCHES = [
  { slug: "voice_guide", label: "Voice Guide" },
  { slug: "auto_update", label: "Auto Update" },
  { slug: "chromecast_agreement", label: "Chromecast ToS" },
  { slug: "chromecast_usage_report", label: "Cast Usage Report" },
];

const EQ_BANDS = [
  { slug: "eq_150_hz", label: "150 Hz" },
  { slug: "eq_300_hz", label: "300 Hz" },
  { slug: "eq_600_hz", label: "600 Hz" },
  { slug: "eq_1_2_khz", label: "1.2 kHz" },
  { slug: "eq_2_5_khz", label: "2.5 kHz" },
  { slug: "eq_5_khz", label: "5 kHz" },
  { slug: "eq_10_khz", label: "10 kHz" },
];

const SPEAKER_CHANNELS = [
  { slug: "channel_center", label: "Center" },
  { slug: "channel_side", label: "Side" },
  { slug: "channel_wide", label: "Wide" },
  { slug: "channel_front_top", label: "Front Top" },
  { slug: "channel_rear", label: "Rear" },
  { slug: "channel_rear_top", label: "Rear Top" },
  { slug: "channel_rear_side", label: "Rear Side" },
];

function esc(str) {
  return String(str ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

function fmtDb(val) {
  const n = Number(val);
  if (Number.isNaN(n)) return "—";
  return `${n > 0 ? "+" : ""}${n} dB`;
}

function pct(val, min, max) {
  const n = Number(val);
  if (Number.isNaN(n) || max === min) return 0;
  return Math.max(0, Math.min(100, ((n - min) / (max - min)) * 100));
}

export class SamsungSoundbarCard extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({ mode: "open" });
    this._config = { entity: "media_player.samsung_q990f", title: "Samsung HW-Q990F" };
    this._hass = null;
    this._activeTab = "audio";
    this._toast = "";
    this._toastTimer = null;
    this._confirmKey = null;
    this._confirmTimer = null;
    this._dragTimers = new Map();
    this._activeDrag = new Map();
    this._draggingKeys = new Set();
    this._pendingRender = false;
    this._pendingVol = null;
    this._pendingVolTimer = null;
    this._lastSig = "";
  }

  static getStubConfig() {
    return { entity: "media_player.samsung_q990f" };
  }

  setConfig(config) {
    if (!config || !config.entity) {
      throw new Error("Please specify a soundbar media_player entity");
    }
    this._config = {
      title: "Samsung HW-Q990F",
      ...config,
    };
    this._prefix = this._config.entity.replace(/^media_player\./, "");
    this._render();
  }

  _isInteracting() {
    if (this._draggingKeys.size > 0) return true;
    const active = this.shadowRoot?.activeElement;
    if (active && active.id === "sb-device-name") return true;
    return false;
  }

  _beginDrag(key) {
    this._draggingKeys.add(key);
  }

  _endDrag(key) {
    this._draggingKeys.delete(key);
    if (this._pendingRender && !this._isInteracting()) {
      this._pendingRender = false;
      this._render();
    }
  }

  set hass(hass) {
    this._hass = hass;
    const sig = this._computeSignature();
    if (sig !== this._lastSig) {
      this._lastSig = sig;
      if (this._isInteracting()) {
        this._pendingRender = true;
        return;
      }
      this._render();
    }
  }

  getCardSize() {
    return 8;
  }

  _eid(domain, slug) {
    return `${domain}.${this._prefix}_${slug}`;
  }

  _stateObj(entityId) {
    return this._hass?.states?.[entityId] || null;
  }

  _stateVal(entityId, fallback = null) {
    const s = this._stateObj(entityId);
    if (!s || s.state === "unavailable" || s.state === "unknown") return fallback;
    return s.state;
  }

  _numVal(entityId, fallback = 0) {
    if (this._activeDrag.has(entityId)) return this._activeDrag.get(entityId);
    const v = this._stateVal(entityId, null);
    if (v === null) return fallback;
    const n = Number(v);
    return Number.isNaN(n) ? fallback : n;
  }

  _computeSignature() {
    if (!this._hass?.states) return `${this._activeTab}|empty`;
    const parts = [this._activeTab, this._toast, this._confirmKey || ""];
    for (const [eid, st] of Object.entries(this._hass.states)) {
      if (eid === this._config.entity || eid.includes(this._prefix)) {
        parts.push(`${eid}=${st.state}:${st.last_updated}`);
      }
    }
    return parts.join("|");
  }

  _showToast(msg) {
    this._toast = msg;
    clearTimeout(this._toastTimer);
    this._toastTimer = setTimeout(() => {
      this._toast = "";
      this._render();
    }, 3200);
    this._render();
  }

  _call(domain, service, data = {}) {
    if (!this._hass) return;
    this._hass.callService(domain, service, data).catch((err) => {
      this._showToast(`Error: ${err?.message || err}`);
    });
  }

  _setTab(tab) {
    this._activeTab = tab;
    this._render();
  }

  _stepVolume(delta) {
    const mp = this._stateObj(this._config.entity);
    if (!mp || mp.state === "unavailable") return;
    const base =
      this._pendingVol !== null
        ? this._pendingVol
        : Math.round(Number(mp.attributes?.volume_level ?? 0) * 100);
    const next = Math.max(0, Math.min(100, base + delta));
    this._pendingVol = next;
    clearTimeout(this._pendingVolTimer);
    this._pendingVolTimer = setTimeout(() => {
      this._pendingVol = null;
    }, 1200);
    this._call("media_player", "volume_set", {
      entity_id: this._config.entity,
      volume_level: next / 100,
    });
  }

  _onSliderInput(key, rawValue) {
    const val = Number(rawValue);
    if (Number.isNaN(val)) return;
    this._activeDrag.set(key, val);
    clearTimeout(this._dragTimers.get(key));
    const timer = setTimeout(() => {
      this._dragTimers.delete(key);
      if (key === "volume") {
        this._call("media_player", "volume_set", {
          entity_id: this._config.entity,
          volume_level: Math.max(0, Math.min(1, val / 100)),
        });
      } else {
        this._call("number", "set_value", {
          entity_id: key,
          value: val,
        });
      }
      // Keep _activeDrag briefly until HA state reflects the write to avoid snap-back
      setTimeout(() => {
        if (!this._draggingKeys.has(key)) {
          this._activeDrag.delete(key);
        }
      }, 450);
    }, 120);
    this._dragTimers.set(key, timer);
  }

  _confirmAndPress(slug, label) {
    if (this._confirmKey !== slug) {
      this._confirmKey = slug;
      clearTimeout(this._confirmTimer);
      this._confirmTimer = setTimeout(() => {
        this._confirmKey = null;
        this._render();
      }, 4500);
      this._showToast(`Tap again to confirm: ${label}`);
      return;
    }
    this._confirmKey = null;
    clearTimeout(this._confirmTimer);
    this._call("button", "press", { entity_id: this._eid("button", slug) });
    this._showToast(`Executed: ${label}`);
  }

  _renderSliderRow(key, label, value, min, max, step, displayText, extraClass = "", disabled = false) {
    const p = pct(value, min, max);
    return `
      <div class="slider-row ${extraClass} ${disabled ? "dim" : ""}">
        <div class="slider-meta">
          <span class="slider-label">${esc(label)}</span>
          <span class="slider-val" data-val-for="${esc(key)}">${esc(disabled ? "N/A" : displayText)}</span>
        </div>
        <input
          type="range"
          class="sb-range"
          data-slider="${esc(key)}"
          min="${min}"
          max="${max}"
          step="${step}"
          value="${value}"
          ${disabled ? "disabled" : ""}
          aria-label="${esc(label)}"
          aria-valuetext="${esc(disabled ? "Unavailable" : displayText)}"
          style="--slider-progress: ${disabled ? 0 : p}%"
        />
      </div>
    `;
  }

  _renderTabContent(mp) {
    const attrs = mp?.attributes || {};

    if (this._activeTab === "audio") {
      const toggles = AUDIO_SWITCHES.map((sw) => {
        const eid = this._eid("switch", sw.slug);
        const st = this._stateVal(eid, null);
        const on = st === "on";
        const unavailable = st === null;
        return `
          <button
            type="button"
            class="toggle-chip ${on ? "active" : ""} ${unavailable ? "dim" : ""}"
            data-toggle="${esc(eid)}"
            ${unavailable ? "disabled" : ""}
            aria-pressed="${on ? "true" : "false"}"
          >
            <span class="chip-icon">${sw.icon}</span>
            <span class="chip-label">${esc(sw.label)}</span>
            <span class="chip-state">${unavailable ? "N/A" : on ? "ON" : "OFF"}</span>
          </button>
        `;
      }).join("");

      const bassEid = this._eid("number", "bass");
      const trebleEid = this._eid("number", "treble");
      const syncEid = this._eid("number", "audio_sync");
      const bassVal = this._numVal(bassEid, 0);
      const trebleVal = this._numVal(trebleEid, 0);
      const syncVal = this._numVal(syncEid, 0);

      return `
        <div class="toggle-grid">${toggles}</div>
        <div class="sub-sliders">
          ${this._renderSliderRow(bassEid, "Bass", bassVal, -6, 6, 1, fmtDb(bassVal), "", this._stateVal(bassEid) === null)}
          ${this._renderSliderRow(trebleEid, "Treble", trebleVal, -6, 6, 1, fmtDb(trebleVal), "", this._stateVal(trebleEid) === null)}
          ${this._renderSliderRow(syncEid, "Audio Sync", syncVal, 0, 300, 25, `${syncVal} ms`, "", this._stateVal(syncEid) === null)}
        </div>
      `;
    }

    if (this._activeTab === "eq") {
      const eqSelEid = this._eid("select", "eq_preset");
      const eqObj = this._stateObj(eqSelEid);
      const curEq = eqObj?.state || "NONE";
      const eqOpts = eqObj?.attributes?.options || ["NONE", "POP", "JAZZ", "CLASSIC", "CUSTOM"];
      const presetPills = eqOpts
        .map(
          (opt) => `
          <button
            type="button"
            class="pill ${curEq === opt ? "active" : ""}"
            data-select="${esc(eqSelEid)}"
            data-option="${esc(opt)}"
          >${esc(opt)}</button>
        `
        )
        .join("");

      const bandSliders = EQ_BANDS.map((b) => {
        const eid = this._eid("number", b.slug);
        const val = this._numVal(eid, 0);
        return this._renderSliderRow(eid, b.label, val, -6, 6, 1, fmtDb(val), "compact", this._stateVal(eid) === null);
      }).join("");

      return `
        <div class="section-label">EQ Preset</div>
        <div class="pill-row">${presetPills}</div>
        <div class="section-label" style="margin-top:12px">7-Band Equalizer</div>
        <div class="eq-grid">${bandSliders}</div>
      `;
    }

    if (this._activeTab === "speakers") {
      const chSliders = SPEAKER_CHANNELS.map((ch) => {
        const eid = this._eid("number", ch.slug);
        const val = this._numVal(eid, 0);
        return this._renderSliderRow(eid, ch.label, val, -6, 6, 1, fmtDb(val), "compact", this._stateVal(eid) === null);
      }).join("");

      const armed = this._confirmKey === "reset_channel_levels";
      return `
        <div class="section-label">11.1.4 Channel Levels</div>
        <div class="eq-grid">${chSliders}</div>
        <div class="action-row">
          <button
            type="button"
            class="action-btn ${armed ? "danger" : ""}"
            data-confirm-btn="reset_channel_levels"
            data-confirm-label="Reset Channel Levels"
          >${armed ? "Tap Again to Reset All Channels to 0 dB" : "↺ Reset Channels"}</button>
        </div>
      `;
    }

    // System tab
    const langEid = this._eid("select", "voice_guide_language");
    const langObj = this._stateObj(langEid);
    const curLang = langObj?.state || "ENG";
    const langOpts = langObj?.attributes?.options || ["ENG", "DEU", "FRA", "KOR", "SPA", "ENG_UK", "ITA"];

    const sysToggles = SYSTEM_SWITCHES.map((sw) => {
      const eid = this._eid("switch", sw.slug);
      const st = this._stateVal(eid, null);
      const on = st === "on";
      return `
        <button
          type="button"
          class="toggle-chip ${on ? "active" : ""}"
          data-toggle="${esc(eid)}"
          aria-pressed="${on ? "true" : "false"}"
        >
          <span class="chip-label">${esc(sw.label)}</span>
          <span class="chip-state">${st === null ? "N/A" : on ? "ON" : "OFF"}</span>
        </button>
      `;
    }).join("");

    const langPills = langOpts
      .map(
        (opt) => `
        <button
          type="button"
          class="pill ${curLang === opt ? "active" : ""}"
          data-select="${esc(langEid)}"
          data-option="${esc(opt)}"
        >${esc(opt)}</button>
      `
      )
      .join("");

    const fwObj = this._stateObj(this._eid("sensor", "firmware"));
    const netObj = this._stateObj(this._eid("sensor", "network_info"));
    const qsym = this._stateVal(this._eid("sensor", "q_symphony"), "—");
    const subConn = this._stateVal(this._eid("sensor", "subwoofer_connection"), "—");
    const activeInputs = this._stateVal(this._eid("sensor", "active_inputs"), "—");
    const groupCfg = this._stateVal(this._eid("sensor", "speaker_group"), "—");
    const micSt = this._stateVal(this._eid("sensor", "built_in_mic"), "—");
    const devName = attrs.device_name || "Q-Series Soundbar";
    const updArmed = this._confirmKey === "start_firmware_update";

    return `
      <div class="toggle-grid">${sysToggles}</div>
      <div class="section-label" style="margin-top:12px">Voice Guide Language</div>
      <div class="pill-row">${langPills}</div>
      <div class="section-label" style="margin-top:12px">Device Name</div>
      <div class="rename-row">
        <input type="text" class="text-input" id="sb-device-name" value="${esc(devName)}" aria-label="Device Name" />
        <button type="button" class="action-btn" data-rename="1">Save</button>
      </div>
      <div class="info-grid">
        <div class="info-item"><span>Firmware</span><strong>${esc(fwObj?.state || "—")}</strong></div>
        <div class="info-item"><span>Micom</span><strong>${esc(fwObj?.attributes?.micom_version || "—")}</strong></div>
        <div class="info-item"><span>Q-Symphony</span><strong>${esc(qsym)}</strong></div>
        <div class="info-item"><span>Subwoofer Link</span><strong>${esc(subConn)}</strong></div>
        <div class="info-item"><span>Active Inputs</span><strong>${esc(activeInputs)}</strong></div>
        <div class="info-item"><span>Network</span><strong>${esc(netObj?.state || "—")}</strong></div>
        <div class="info-item"><span>Group</span><strong>${esc(groupCfg)}</strong></div>
        <div class="info-item"><span>Built-in Mic</span><strong>${esc(micSt)}</strong></div>
      </div>
      <div class="action-row">
        <button type="button" class="action-btn" data-press-btn="check_firmware_update">Check Update</button>
        <button type="button" class="action-btn" data-press-btn="refresh_network_info">Refresh Network</button>
        <button
          type="button"
          class="action-btn ${updArmed ? "danger" : ""}"
          data-confirm-btn="start_firmware_update"
          data-confirm-label="Start Firmware Update"
        >${updArmed ? "Tap Again to Start Update" : "Start Update"}</button>
      </div>
    `;
  }

  _render() {
    if (!this.shadowRoot) return;
    const mp = this._stateObj(this._config.entity);
    const state = mp?.state || "unavailable";
    const isOn = state !== "off" && state !== "unavailable" && state !== "unknown";
    const attrs = mp?.attributes || {};

    const volPct = this._activeDrag.has("volume")
      ? this._activeDrag.get("volume")
      : Math.round((Number(attrs.volume_level ?? 0)) * 100);
    const muted = Boolean(attrs.is_volume_muted);
    const source = attrs.source || "—";
    const sourceList = attrs.source_list || [];
    const soundMode = attrs.sound_mode || "—";
    const soundModeList = attrs.sound_mode_list || [];
    const codec = this._stateVal(this._eid("sensor", "audio_codec"), attrs.codec || "—");
    const qsym = this._stateVal(this._eid("sensor", "q_symphony"), "");
    const title = attrs.media_title || "";
    const artist = attrs.media_artist || "";

    const wooferEid = this._eid("number", "subwoofer_level");
    const wooferVal = this._numVal(wooferEid, 0);

    const sourcePills = sourceList
      .map(
        (s) => `
        <button type="button" class="pill ${source === s ? "active" : ""}" data-source="${esc(s)}">
          ${esc(s)}
        </button>
      `
      )
      .join("");

    const modePills = soundModeList
      .map(
        (m) => `
        <button type="button" class="pill ${soundMode.toLowerCase() === m.toLowerCase() ? "active" : ""}" data-mode="${esc(m)}">
          ${esc(m)}
        </button>
      `
      )
      .join("");

    const tabs = [
      { id: "audio", label: "Audio" },
      { id: "eq", label: "EQ" },
      { id: "speakers", label: "Speakers" },
      { id: "system", label: "System" },
    ];

    this.shadowRoot.innerHTML = `
      <style>
        :host {
          display: block;
          --sb-bg: var(--ha-card-background, var(--card-background-color, #141820));
          --sb-surface: rgba(255, 255, 255, 0.045);
          --sb-surface-hi: rgba(255, 255, 255, 0.09);
          --sb-border: rgba(255, 255, 255, 0.09);
          --sb-text: var(--primary-text-color, #eef2f7);
          --sb-muted: var(--secondary-text-color, #8e99ab);
          --sb-accent: var(--primary-color, #38bdf8);
          --sb-accent-soft: rgba(56, 189, 248, 0.16);
          --sb-danger: #ef4444;
          --sb-radius: 16px;
        }
        ha-card {
          background: var(--sb-bg);
          color: var(--sb-text);
          border-radius: var(--sb-radius);
          padding: 16px;
          border: 1px solid var(--sb-border);
          box-sizing: border-box;
          font-family: var(--paper-font-body1_-_font-family, system-ui, -apple-system, sans-serif);
        }
        .hero {
          display: flex;
          align-items: center;
          justify-content: space-between;
          gap: 12px;
          margin-bottom: 14px;
        }
        .hero-left {
          min-width: 0;
        }
        .hero-title {
          display: flex;
          align-items: center;
          gap: 8px;
          font-size: 1.05rem;
          font-weight: 700;
          letter-spacing: 0.01em;
        }
        .model-tag {
          font-size: 0.7rem;
          font-weight: 700;
          padding: 2px 7px;
          border-radius: 999px;
          background: var(--sb-accent-soft);
          color: var(--sb-accent);
          letter-spacing: 0.05em;
        }
        .badges {
          display: flex;
          flex-wrap: wrap;
          gap: 6px;
          margin-top: 6px;
        }
        .badge {
          font-size: 0.72rem;
          padding: 2px 8px;
          border-radius: 999px;
          background: var(--sb-surface);
          border: 1px solid var(--sb-border);
          color: var(--sb-muted);
          text-transform: uppercase;
          letter-spacing: 0.03em;
        }
        .badge.codec {
          color: #a7f3d0;
          border-color: rgba(167, 243, 208, 0.28);
          background: rgba(16, 185, 129, 0.12);
        }
        .power-btn {
          width: 44px;
          height: 44px;
          border-radius: 50%;
          border: 1px solid var(--sb-border);
          background: var(--sb-surface);
          color: var(--sb-muted);
          font-size: 1.15rem;
          cursor: pointer;
          flex-shrink: 0;
          transition: background 0.15s, color 0.15s, border-color 0.15s;
        }
        .power-btn.on {
          background: var(--sb-accent-soft);
          color: var(--sb-accent);
          border-color: var(--sb-accent);
        }
        .power-btn:focus-visible,
        .icon-btn:focus-visible,
        .pill:focus-visible,
        .tab-btn:focus-visible,
        .toggle-chip:focus-visible,
        .action-btn:focus-visible {
          outline: 2px solid var(--sb-accent);
          outline-offset: 2px;
        }
        .now-playing {
          display: flex;
          align-items: center;
          justify-content: space-between;
          gap: 10px;
          padding: 8px 12px;
          margin-bottom: 12px;
          border-radius: 12px;
          background: var(--sb-surface);
          border: 1px solid var(--sb-border);
        }
        .np-text {
          min-width: 0;
          overflow: hidden;
          text-overflow: ellipsis;
          white-space: nowrap;
          font-size: 0.85rem;
        }
        .np-sub {
          color: var(--sb-muted);
          font-size: 0.76rem;
        }
        .transport {
          display: flex;
          gap: 4px;
          flex-shrink: 0;
        }
        .icon-btn {
          width: 34px;
          height: 34px;
          border-radius: 10px;
          border: 1px solid var(--sb-border);
          background: var(--sb-surface);
          color: var(--sb-text);
          cursor: pointer;
          font-size: 0.9rem;
        }
        .icon-btn.muted {
          background: rgba(239, 68, 68, 0.18);
          border-color: var(--sb-danger);
          color: #fca5a5;
        }
        .vol-row {
          display: grid;
          grid-template-columns: auto auto 1fr auto auto;
          align-items: center;
          gap: 8px;
          margin-bottom: 10px;
        }
        .vol-num {
          min-width: 34px;
          text-align: right;
          font-weight: 700;
          font-variant-numeric: tabular-nums;
        }
        .slider-row {
          margin-bottom: 10px;
        }
        .slider-row.compact {
          margin-bottom: 6px;
        }
        .slider-meta {
          display: flex;
          justify-content: space-between;
          align-items: center;
          font-size: 0.78rem;
          margin-bottom: 2px;
        }
        .slider-label {
          color: var(--sb-muted);
        }
        .slider-val {
          font-weight: 600;
          font-variant-numeric: tabular-nums;
        }
        /* Accessible native range slider (separate WebKit and Firefox rules) */
        input[type="range"].sb-range {
          --slider-track-size: 6px;
          --slider-thumb-size: 16px;
          --slider-track-color: rgba(255, 255, 255, 0.16);
          --slider-fill-color: var(--sb-accent);
          --slider-thumb-color: #ffffff;
          appearance: none;
          width: 100%;
          height: 28px;
          margin: 0;
          padding: 0;
          border: 0;
          background: transparent;
          cursor: pointer;
        }
        input[type="range"].sb-range::-webkit-slider-runnable-track {
          height: var(--slider-track-size);
          border-radius: 999px;
          background: linear-gradient(
            to right,
            var(--slider-fill-color) var(--slider-progress, 0%),
            var(--slider-track-color) var(--slider-progress, 0%)
          );
        }
        input[type="range"].sb-range::-webkit-slider-thumb {
          -webkit-appearance: none;
          appearance: none;
          width: var(--slider-thumb-size);
          height: var(--slider-thumb-size);
          margin-top: calc((var(--slider-track-size) - var(--slider-thumb-size)) / 2);
          border-radius: 50%;
          border: 2px solid var(--slider-fill-color);
          background: var(--slider-thumb-color);
        }
        input[type="range"].sb-range::-moz-range-track {
          height: var(--slider-track-size);
          border-radius: 999px;
          background: var(--slider-track-color);
        }
        input[type="range"].sb-range::-moz-range-progress {
          height: var(--slider-track-size);
          border-radius: 999px;
          background: var(--slider-fill-color);
        }
        input[type="range"].sb-range::-moz-range-thumb {
          width: var(--slider-thumb-size);
          height: var(--slider-thumb-size);
          border-radius: 50%;
          border: 2px solid var(--slider-fill-color);
          background: var(--slider-thumb-color);
        }
        input[type="range"].sb-range:focus-visible {
          outline: 2px solid var(--sb-accent);
          outline-offset: 4px;
        }
        .section-label {
          font-size: 0.72rem;
          text-transform: uppercase;
          letter-spacing: 0.06em;
          color: var(--sb-muted);
          margin-bottom: 6px;
        }
        .pill-row {
          display: flex;
          flex-wrap: wrap;
          gap: 6px;
          margin-bottom: 10px;
        }
        .pill {
          padding: 6px 11px;
          border-radius: 999px;
          border: 1px solid var(--sb-border);
          background: var(--sb-surface);
          color: var(--sb-text);
          font-size: 0.78rem;
          cursor: pointer;
          text-transform: capitalize;
        }
        .pill.active {
          background: var(--sb-accent-soft);
          border-color: var(--sb-accent);
          color: var(--sb-accent);
          font-weight: 600;
        }
        .tabs {
          display: grid;
          grid-template-columns: repeat(4, 1fr);
          gap: 4px;
          padding: 4px;
          border-radius: 12px;
          background: var(--sb-surface);
          margin: 12px 0;
        }
        .tab-btn {
          padding: 7px 4px;
          border-radius: 9px;
          border: none;
          background: transparent;
          color: var(--sb-muted);
          font-size: 0.8rem;
          font-weight: 600;
          cursor: pointer;
        }
        .tab-btn[aria-selected="true"] {
          background: var(--sb-surface-hi);
          color: var(--sb-text);
        }
        .toggle-grid {
          display: grid;
          grid-template-columns: repeat(auto-fill, minmax(128px, 1fr));
          gap: 8px;
          margin-bottom: 12px;
        }
        .toggle-chip {
          display: flex;
          flex-direction: column;
          align-items: flex-start;
          gap: 4px;
          padding: 9px 10px;
          border-radius: 12px;
          border: 1px solid var(--sb-border);
          background: var(--sb-surface);
          color: var(--sb-text);
          cursor: pointer;
          text-align: left;
        }
        .toggle-chip.active {
          background: var(--sb-accent-soft);
          border-color: var(--sb-accent);
        }
        .toggle-chip.dim {
          opacity: 0.6;
        }
        .chip-icon {
          font-size: 0.95rem;
        }
        .chip-label {
          font-size: 0.78rem;
          font-weight: 600;
        }
        .chip-state {
          font-size: 0.68rem;
          color: var(--sb-muted);
        }
        .toggle-chip.active .chip-state {
          color: var(--sb-accent);
        }
        .eq-grid, .sub-sliders {
          display: grid;
          grid-template-columns: repeat(auto-fill, minmax(150px, 1fr));
          gap: 6px 14px;
        }
        .info-grid {
          display: grid;
          grid-template-columns: repeat(auto-fill, minmax(135px, 1fr));
          gap: 8px;
          margin-top: 12px;
        }
        .info-item {
          padding: 8px 10px;
          border-radius: 10px;
          background: var(--sb-surface);
          border: 1px solid var(--sb-border);
          display: flex;
          flex-direction: column;
          gap: 2px;
        }
        .info-item span {
          font-size: 0.68rem;
          color: var(--sb-muted);
          text-transform: uppercase;
        }
        .info-item strong {
          font-size: 0.8rem;
          word-break: break-word;
        }
        .rename-row {
          display: flex;
          gap: 8px;
        }
        .text-input {
          flex: 1;
          padding: 7px 10px;
          border-radius: 10px;
          border: 1px solid var(--sb-border);
          background: var(--sb-surface);
          color: var(--sb-text);
          font-size: 0.82rem;
        }
        .action-row {
          display: flex;
          flex-wrap: wrap;
          gap: 8px;
          margin-top: 12px;
        }
        .action-btn {
          padding: 8px 12px;
          border-radius: 10px;
          border: 1px solid var(--sb-border);
          background: var(--sb-surface-hi);
          color: var(--sb-text);
          font-size: 0.78rem;
          font-weight: 600;
          cursor: pointer;
        }
        .action-btn.danger {
          background: rgba(239, 68, 68, 0.22);
          border-color: var(--sb-danger);
          color: #fecaca;
        }
        .toast {
          margin-top: 10px;
          padding: 8px 12px;
          border-radius: 10px;
          background: var(--sb-accent-soft);
          border: 1px solid var(--sb-accent);
          font-size: 0.78rem;
          text-align: center;
        }
      </style>
      <ha-card>
        <div class="hero">
          <div class="hero-left">
            <div class="hero-title">
              <span>${esc(this._config.title)}</span>
              <span class="model-tag">HW-Q990F</span>
            </div>
            <div class="badges">
              <span class="badge">${esc(state === "unavailable" ? "Offline" : state)}</span>
              <span class="badge">${esc(source)}</span>
              <span class="badge">${esc(soundMode)}</span>
              ${codec && codec !== "—" ? `<span class="badge codec">${esc(codec)}</span>` : ""}
              ${qsym && qsym.startsWith("Active") ? `<span class="badge codec">${esc(qsym)}</span>` : ""}
            </div>
          </div>
          <button
            type="button"
            class="power-btn ${isOn ? "on" : ""}"
            data-power="1"
            aria-label="Toggle Power"
            title="Power"
          >⏻</button>
        </div>

        ${
          title || state === "playing" || state === "paused"
            ? `
          <div class="now-playing">
            <div class="np-text">
              <div>${esc(title || "Playing")}</div>
              ${artist ? `<div class="np-sub">${esc(artist)}</div>` : ""}
            </div>
            <div class="transport">
              <button type="button" class="icon-btn" data-media="media_previous_track" aria-label="Previous">⏮</button>
              <button type="button" class="icon-btn" data-media="${state === "playing" ? "media_pause" : "media_play"}" aria-label="Play/Pause">${state === "playing" ? "⏸" : "▶"}</button>
              <button type="button" class="icon-btn" data-media="media_next_track" aria-label="Next">⏭</button>
            </div>
          </div>
        `
            : ""
        }

        <div class="vol-row">
          <button type="button" class="icon-btn ${muted ? "muted" : ""}" data-mute="${muted ? "0" : "1"}" aria-label="Mute">
            ${muted ? "🔇" : "🔊"}
          </button>
          <button type="button" class="icon-btn" data-vol-step="-1" aria-label="Volume Down">−</button>
          <input
            type="range"
            class="sb-range"
            data-slider="volume"
            min="0"
            max="100"
            step="1"
            value="${volPct}"
            aria-label="Volume"
            aria-valuetext="${volPct}%"
            style="--slider-progress: ${volPct}%"
          />
          <button type="button" class="icon-btn" data-vol-step="1" aria-label="Volume Up">+</button>
          <span class="vol-num" data-val-for="volume">${volPct}</span>
        </div>

        ${this._renderSliderRow(wooferEid, "Subwoofer", wooferVal, -12, 6, 1, fmtDb(wooferVal), "compact")}

        ${
          sourceList.length
            ? `<div class="section-label">Input Source</div><div class="pill-row">${sourcePills}</div>`
            : ""
        }
        ${
          soundModeList.length
            ? `<div class="section-label">Sound Mode</div><div class="pill-row">${modePills}</div>`
            : ""
        }

        <div class="tabs" role="tablist" aria-label="Soundbar Settings">
          ${tabs
            .map(
              (t) => `
            <button
              type="button"
              class="tab-btn"
              role="tab"
              aria-selected="${this._activeTab === t.id ? "true" : "false"}"
              data-tab="${t.id}"
            >${t.label}</button>
          `
            )
            .join("")}
        </div>

        <div role="tabpanel">
          ${this._renderTabContent(mp)}
        </div>

        ${this._toast ? `<div class="toast" role="status">${esc(this._toast)}</div>` : ""}
      </ha-card>
    `;

    this._bindEvents(isOn, volPct);
  }

  _bindEvents(isOn, volPct) {
    const root = this.shadowRoot;
    if (!root) return;

    root.querySelector("[data-power]")?.addEventListener("click", () => {
      this._call("media_player", isOn ? "turn_off" : "turn_on", {
        entity_id: this._config.entity,
      });
    });

    root.querySelector("[data-mute]")?.addEventListener("click", (e) => {
      const mute = e.currentTarget.dataset.mute === "1";
      this._call("media_player", "volume_mute", {
        entity_id: this._config.entity,
        is_volume_muted: mute,
      });
    });

    root.querySelectorAll("[data-vol-step]").forEach((btn) => {
      btn.addEventListener("click", () => {
        this._stepVolume(Number(btn.dataset.volStep));
      });
    });

    root.querySelectorAll("[data-media]").forEach((btn) => {
      btn.addEventListener("click", () => {
        this._call("media_player", btn.dataset.media, {
          entity_id: this._config.entity,
        });
      });
    });

    root.querySelectorAll("[data-source]").forEach((btn) => {
      btn.addEventListener("click", () => {
        this._call("media_player", "select_source", {
          entity_id: this._config.entity,
          source: btn.dataset.source,
        });
      });
    });

    root.querySelectorAll("[data-mode]").forEach((btn) => {
      btn.addEventListener("click", () => {
        this._call("media_player", "select_sound_mode", {
          entity_id: this._config.entity,
          sound_mode: btn.dataset.mode,
        });
      });
    });

    root.querySelectorAll("[data-tab]").forEach((btn) => {
      btn.addEventListener("click", () => this._setTab(btn.dataset.tab));
    });

    root.querySelectorAll("[data-toggle]").forEach((btn) => {
      btn.addEventListener("click", () => {
        this._call("switch", "toggle", { entity_id: btn.dataset.toggle });
      });
    });

    root.querySelectorAll("[data-select]").forEach((btn) => {
      btn.addEventListener("click", () => {
        this._call("select", "select_option", {
          entity_id: btn.dataset.select,
          option: btn.dataset.option,
        });
      });
    });

    root.querySelectorAll("[data-slider]").forEach((input) => {
      const key = input.dataset.slider;
      input.addEventListener("pointerdown", () => this._beginDrag(key));
      input.addEventListener("pointerup", () => this._endDrag(key));
      input.addEventListener("pointercancel", () => this._endDrag(key));
      input.addEventListener("change", () => this._endDrag(key));
      input.addEventListener("input", () => {
        if (input.disabled) return;
        const val = Number(input.value);
        const min = Number(input.min);
        const max = Number(input.max);
        input.style.setProperty("--slider-progress", `${pct(val, min, max)}%`);
        const readout = root.querySelector(`[data-val-for="${key}"]`);
        if (readout) {
          readout.textContent =
            key === "volume"
              ? String(val)
              : key.includes("audio_sync")
                ? `${val} ms`
                : fmtDb(val);
        }
        this._onSliderInput(key, val);
      });
    });

    root.querySelectorAll("[data-press-btn]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const slug = btn.dataset.pressBtn;
        this._call("button", "press", { entity_id: this._eid("button", slug) });
        this._showToast(`Triggered: ${btn.textContent.trim()}`);
      });
    });

    root.querySelectorAll("[data-confirm-btn]").forEach((btn) => {
      btn.addEventListener("click", () => {
        this._confirmAndPress(btn.dataset.confirmBtn, btn.dataset.confirmLabel);
      });
    });

    root.querySelector("[data-rename]")?.addEventListener("click", () => {
      const inp = root.querySelector("#sb-device-name");
      const name = inp?.value?.trim();
      if (!name) return;
      this._call("samsung_soundbar_local", "set_device_name", { name });
      this._showToast(`Renamed to: ${name}`);
    });
  }
}

if (!customElements.get("samsung-soundbar-card")) {
  customElements.define("samsung-soundbar-card", SamsungSoundbarCard);
}

window.customCards = window.customCards || [];
if (!window.customCards.some((c) => c.type === "samsung-soundbar-card")) {
  window.customCards.push({
    type: "samsung-soundbar-card",
    name: "Samsung Soundbar (Local MSF)",
    description: "Full cinema-console control card for Samsung Q-series soundbars.",
  });
}
