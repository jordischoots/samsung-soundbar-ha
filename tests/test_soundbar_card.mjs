/**
 * Smoke test for samsung-soundbar-card.js (zero-dependency ES Module Web Component).
 * Exercises rendering, all 4 tabs, debounced sliders, double-tap confirmation, and unavailable degradation.
 */
import assert from "node:assert/strict";

// Minimal DOM shim for Node.js
class FakeElement {
  constructor(tag) {
    this.tagName = tag.toUpperCase();
    this.children = [];
    this.attributes = {};
    this.dataset = {};
    this.listeners = {};
    this._innerHTML = "";
    this.value = "";
    this.className = "";
    this.classList = {
      add: () => {},
      remove: () => {},
      toggle: () => {},
      contains: () => false,
    };
  }
  set innerHTML(html) {
    this._innerHTML = String(html);
  }
  get innerHTML() {
    return this._innerHTML;
  }
  setAttribute(k, v) {
    this.attributes[k] = String(v);
  }
  getAttribute(k) {
    return this.attributes[k] ?? null;
  }
  addEventListener(type, fn) {
    (this.listeners[type] ||= []).push(fn);
  }
  querySelector() {
    return null;
  }
  querySelectorAll() {
    return [];
  }
}

class FakeShadowRoot extends FakeElement {
  constructor() {
    super("#shadow-root");
  }
}

globalThis.HTMLElement = class HTMLElement {
  constructor() {
    this.shadowRoot = null;
  }
  attachShadow() {
    this.shadowRoot = new FakeShadowRoot();
    return this.shadowRoot;
  }
};

const registry = new Map();
globalThis.customElements = {
  define(name, cls) {
    registry.set(name, cls);
  },
  get(name) {
    return registry.get(name);
  },
};
globalThis.window = globalThis;
globalThis.window.customCards = [];

const { SamsungSoundbarCard } = await import("../samsung-soundbar-card.js");
assert.ok(registry.get("samsung-soundbar-card"), "custom element should be registered");

function makeHass(overrides = {}) {
  const calls = [];
  const states = {
    "media_player.samsung_q990f": {
      state: "on",
      last_updated: "2026-12-13T09:15:00Z",
      attributes: {
        friendly_name: "Samsung Q990F",
        volume_level: 0.24,
        is_volume_muted: false,
        source: "HDMI 1",
        source_list: ["TV ARC/eARC", "HDMI 1", "HDMI 2", "D-IN", "WIFI", "BT"],
        sound_mode: "adaptive sound",
        sound_mode_list: ["standard", "surround", "game pro", "adaptive sound"],
        codec: "DOLBY ATMOS",
        device_name: "Q-Series Soundbar",
      },
    },
    "number.samsung_q990f_subwoofer_level": { state: "4.0", last_updated: "1", attributes: { min: -12, max: 6, step: 1 } },
    "number.samsung_q990f_bass": { state: "0.0", last_updated: "1", attributes: { min: -6, max: 6, step: 1 } },
    "number.samsung_q990f_treble": { state: "0.0", last_updated: "1", attributes: { min: -6, max: 6, step: 1 } },
    "number.samsung_q990f_audio_sync": { state: "100.0", last_updated: "1", attributes: { min: 0, max: 300, step: 25 } },
    "number.samsung_q990f_eq_150_hz": { state: "1.0", last_updated: "1", attributes: { min: -6, max: 6, step: 1 } },
    "number.samsung_q990f_channel_center": { state: "2.0", last_updated: "1", attributes: { min: -6, max: 6, step: 1 } },
    "switch.samsung_q990f_night_mode": { state: "off", last_updated: "1", attributes: {} },
    "switch.samsung_q990f_bass_boost": { state: "on", last_updated: "1", attributes: {} },
    "switch.samsung_q990f_moderate_bass": { state: "off", last_updated: "1", attributes: {} },
    "switch.samsung_q990f_spacefit_sound_pro": { state: "on", last_updated: "1", attributes: {} },
    "select.samsung_q990f_eq_preset": { state: "NONE", last_updated: "1", attributes: { options: ["NONE", "POP", "JAZZ", "CLASSIC", "CUSTOM"] } },
    "select.samsung_q990f_voice_guide_language": { state: "ENG", last_updated: "1", attributes: { options: ["ENG", "DEU", "FRA"] } },
    "sensor.samsung_q990f_audio_codec": { state: "DOLBY ATMOS", last_updated: "1", attributes: {} },
    "sensor.samsung_q990f_q_symphony": { state: "Supported (Off)", last_updated: "1", attributes: {} },
    "sensor.samsung_q990f_firmware": { state: "1103.1", last_updated: "1", attributes: { micom_version: "16", update_available: "available" } },
    "sensor.samsung_q990f_network_info": { state: "192.168.1.144", last_updated: "1", attributes: { ble_mac: "00:7D:3B:EE:2D:FF" } },
    "sensor.samsung_q990f_active_inputs": { state: "HDMI 1, WIFI", last_updated: "1", attributes: {} },
    ...overrides,
  };
  return {
    states,
    calls,
    callService(domain, service, data) {
      calls.push({ domain, service, data });
      return Promise.resolve();
    },
  };
}

// 1. Render hero, volume, subwoofer, sources, sound modes
const card = new SamsungSoundbarCard();
card.setConfig({ entity: "media_player.samsung_q990f" });
const hass = makeHass();
card.hass = hass;

const htmlAudio = card.shadowRoot.innerHTML;
assert.match(htmlAudio, /HW-Q990F/);
assert.match(htmlAudio, /DOLBY ATMOS/);
assert.match(htmlAudio, /HDMI 1/);
assert.match(htmlAudio, /adaptive sound/i);
assert.match(htmlAudio, /Night Mode/);
assert.match(htmlAudio, /Moderate Bass/);

// 2. Switch across all 4 tabs
for (const [tab, expected] of [
  ["eq", /EQ Preset|150 Hz/],
  ["speakers", /Center|Reset Channels/],
  ["system", /1103\.1|Voice Guide/],
]) {
  card._setTab(tab);
  assert.match(card.shadowRoot.innerHTML, expected, `tab ${tab} should render expected content`);
}

// 3. Debounced slider commit + active-drag guard
card._setTab("audio");
card._onSliderInput("volume", 30);
card._onSliderInput("volume", 35);
assert.equal(hass.calls.length, 0, "rapid slider inputs must debounce");
await new Promise((r) => setTimeout(r, 180));
assert.equal(hass.calls.length, 1);
assert.equal(hass.calls[0].service, "volume_set");
assert.equal(hass.calls[0].data.volume_level, 0.35);

// 4. Double-tap confirmation for destructive buttons
const before = hass.calls.length;
card._confirmAndPress("reset_channel_levels", "Reset Channel Levels");
assert.equal(hass.calls.length, before, "first tap must only arm confirmation");
card._confirmAndPress("reset_channel_levels", "Reset Channel Levels");
assert.equal(hass.calls.length, before + 1, "second tap must invoke button.press");
assert.equal(hass.calls.at(-1).service, "press");

// 5. Unavailable / missing entities degrade gracefully
const emptyCard = new SamsungSoundbarCard();
emptyCard.setConfig({ entity: "media_player.samsung_q990f" });
emptyCard.hass = { states: {}, callService: () => Promise.resolve() };
assert.match(emptyCard.shadowRoot.innerHTML, /Unavailable|Offline|HW-Q990F/i);

console.log("ALL CARD SMOKE TESTS PASSED");

// 6. Regression test: hass updates during active slider drag must NOT wipe DOM or snap back
{
  const dragCard = new SamsungSoundbarCard();
  dragCard.setConfig({ entity: "media_player.samsung_q990f" });
  const dragHass = makeHass();
  dragCard.hass = dragHass;
  const htmlBeforeDrag = dragCard.shadowRoot.innerHTML;
  dragCard._beginDrag("volume");
  dragCard._onSliderInput("volume", 42);
  // Simulate an external hass state update arriving mid-drag
  dragHass.states["media_player.samsung_q990f"].last_updated = "2026-12-13T09:16:00Z";
  dragCard.hass = dragHass;
  assert.equal(dragCard.shadowRoot.innerHTML, htmlBeforeDrag, "DOM must not be overwritten while dragging");
  dragCard._endDrag("volume");
  await new Promise((r) => setTimeout(r, 180));
  assert.equal(dragHass.calls.at(-1).service, "volume_set");
  assert.equal(dragHass.calls.at(-1).data.volume_level, 0.42);
}

// 7. Regression test: rapid + volume step clicks accumulate instead of sending duplicates
{
  const stepCard = new SamsungSoundbarCard();
  stepCard.setConfig({ entity: "media_player.samsung_q990f" });
  const stepHass = makeHass(); // initial volume_level = 0.24 (24)
  stepCard.hass = stepHass;
  stepCard._stepVolume(1);
  stepCard._stepVolume(1);
  assert.equal(stepHass.calls.length, 2);
  assert.equal(stepHass.calls[0].data.volume_level, 0.25);
  assert.equal(stepHass.calls[1].data.volume_level, 0.26);
}
