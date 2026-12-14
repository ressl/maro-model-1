"""Tests for the bundled MARO Profile Studio card (v2.4.1) and version parity."""

from __future__ import annotations

import json
from pathlib import Path
import re
import shutil
import subprocess

import pytest
import yaml

from custom_components.maro_model_1.analytics import analyze_shot
from custom_components.maro_model_1.const import (
    FRONTEND_CARD_URL,
    INTEGRATION_VERSION,
)
from tests.conftest import build_sample_shot

REPO_ROOT = Path(__file__).resolve().parents[1]
CARD_JS_PATH = REPO_ROOT / "custom_components" / "maro_model_1" / "frontend" / "maro-model-1-cards.js"
MANIFEST_PATH = REPO_ROOT / "custom_components" / "maro_model_1" / "manifest.json"
PYPROJECT_PATH = REPO_ROOT / "pyproject.toml"
DASHBOARDS_DIR = REPO_ROOT / "dashboards"


def test_version_consistency_and_mit_notices() -> None:
    """Ensure versions align across all files and MIT third-party notices are bundled."""
    manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    assert manifest["version"] == INTEGRATION_VERSION
    assert f"?v={INTEGRATION_VERSION}" in FRONTEND_CARD_URL

    pyproject_text = PYPROJECT_PATH.read_text(encoding="utf-8")
    match_py = re.search(r'^version\s*=\s*"([^"]+)"', pyproject_text, re.MULTILINE)
    assert match_py is not None
    assert match_py.group(1) == INTEGRATION_VERSION

    js_text = CARD_JS_PATH.read_text(encoding="utf-8")
    match_js = re.search(r'const VERSION = "([^"]+)";', js_text)
    assert match_js is not None
    assert match_js.group(1) == INTEGRATION_VERSION
    assert "Copyright (c) 2026 ElFerminador" in js_text
    assert "Permission is hereby granted, free of charge" in js_text

    for notice_path in (
        REPO_ROOT / "THIRD_PARTY_NOTICES.md",
        REPO_ROOT / "custom_components" / "maro_model_1" / "THIRD_PARTY_NOTICES.md",
    ):
        assert notice_path.exists(), f"Missing {notice_path}"
        notice_txt = notice_path.read_text(encoding="utf-8")
        assert "Copyright (c) 2026 ElFerminador" in notice_txt
        assert "Permission is hereby granted, free of charge" in notice_txt


def test_dashboards_yaml_valid_and_include_profile_generator() -> None:
    """All bundled dashboard YAML templates parse cleanly and include the generator card."""
    for name in (
        "maro_model_1_local_dashboard.yaml",
        "maro_model_1_dashboard.yaml",
        "maro_model_1_with_mahlkoenig_dashboard.yaml",
    ):
        data = yaml.safe_load((DASHBOARDS_DIR / name).read_text(encoding="utf-8"))
        views = data.get("views", [])
        assert any(v.get("path") == "generator" for v in views), f"{name} missing generator view"
        rendered = yaml.safe_dump(data)
        assert "custom:maro-profile-generator-card" in rendered
        if "mahlkoenig" in name:
            assert "grinder_entity:" in rendered


def test_espresso_bar_uses_one_shot_source_and_separates_gbs_controls() -> None:
    """Historical shot data belongs to the viewer. Bridge switches are manual inputs."""
    path = DASHBOARDS_DIR / "maro_model_1_with_mahlkoenig_dashboard.yaml"
    cockpit = yaml.safe_load(path.read_text(encoding="utf-8"))["views"][0]
    cards = [card for section in cockpit["sections"] for card in section["cards"]]
    assert cards[1]["type"] == "custom:maro-shot-card"
    assert cards[1]["language"] == "de"
    assert cards[1]["grind_unit"] == "µm"
    assert all(badge["show_name"] for badge in cockpit["badges"])
    for duplicate in ("_inspected_shot", "_last_shot_", "_active_brew_profile", "_preheat"):
        assert duplicate not in str(cockpit)
    manual = next(i for i, card in enumerate(cards) if "Manuelle GbS" in card.get("heading", ""))
    assert all(cards[i]["entity"].startswith("switch.mahlkonig_e64_ws_gbs_")
               for i in (manual + 1, manual + 2))
    buttons = [card for card in cards if card.get("entity", "").startswith("button.")]
    assert len(buttons) == 2
    for card in buttons:
        assert card["hide_state"]
        assert card["tap_action"]["target"]["entity_id"] == card["entity"]


@pytest.mark.skipif(shutil.which("node") is None, reason="Node.js not installed")
def test_profile_generator_card_v241_hardened_audit_regressions() -> None:
    """Execute the real Lovelace card bundle against real ShotAnalytics.to_dict() payload."""
    sample_shot = build_sample_shot(feedback_grind=1.22)
    real_analytics = analyze_shot(sample_shot).to_dict()
    fixture_json = json.dumps(
        {
            "shot": sample_shot,
            "analytics": real_analytics,
        }
    )

    node_script = r"""
const fs = require("fs");
const vm = require("vm");

const code = fs.readFileSync(process.argv[1], "utf8");
const fixture = JSON.parse(process.argv[2]);
const registry = new Map();
const storage = new Map();
let lastClipboard = "";
let allowClipboard = true;

class MockEl {
  constructor(id = "") {
    this.id = id;
    this.value = "";
    this.textContent = "";
    this.innerHTML = "";
    this.listeners = {};
    this.style = {};
    this.classList = { toggle: () => {} };
  }
  addEventListener(ev, fn) {
    this.listeners[ev] = this.listeners[ev] || [];
    this.listeners[ev].push(fn);
  }
  trigger(ev, payload = {}) {
    for (const fn of this.listeners[ev] || []) fn({ target: this, ...payload });
  }
  setAttribute() {}
  select() {}
}

class MockShadowRoot {
  constructor() {
    this.innerHTML = "";
    this.activeElement = null;
    this._els = {};
  }
  getElementById(id) {
    if (!this._els[id]) this._els[id] = new MockEl(id);
    return this._els[id];
  }
  querySelectorAll() { return []; }
}

class MockHTMLElement {
  attachShadow() {
    this.shadowRoot = new MockShadowRoot();
    return this.shadowRoot;
  }
}

const sandbox = {
  console: { info: () => {}, warn: () => {}, error: () => {} },
  HTMLElement: MockHTMLElement,
  customElements: {
    define: (tag, cls) => registry.set(tag, cls),
    get: (tag) => registry.get(tag),
  },
  window: {
    customCards: [],
    localStorage: {
      getItem: (k) => storage.get(k) ?? null,
      setItem: (k, v) => storage.set(k, String(v)),
      removeItem: (k) => storage.delete(k),
    },
    addEventListener: () => {},
    removeEventListener: () => {},
  },
  document: {
    createElement: (tag) => new MockEl(tag),
    body: null,
  },
  navigator: {
    clipboard: {
      writeText: async (txt) => {
        if (!allowClipboard) throw new Error("NotAllowedError");
        lastClipboard = txt;
      },
    },
  },
  setTimeout: () => 1,
  requestAnimationFrame: () => 1,
  clearTimeout: () => {},
  TextEncoder,
  URL,
};

vm.runInNewContext(code, sandbox);

// Test legacy v1 migration + corrupt presets resilience before instantiation
storage.set("maro_model_1_profile_generator_v1", JSON.stringify({ roast: "light", dose: 19.5 }));
storage.set("maro_model_1_profile_presets_v1", JSON.stringify([null, {}, { name: "Saved | Bean\nX", pg: { dose: 999 } }]));

const CardCls = registry.get("maro-profile-generator-card");
const card = new CardCls();
if (card._pg.roast !== "light" || card._pg.dose !== 19.5) {
  throw new Error("v1 migration failed: " + JSON.stringify(card._pg));
}
if (card._presets.length !== 1 || card._presets[0].pg.dose !== 28) {
  throw new Error("Corrupt preset sanitization failed: " + JSON.stringify(card._presets));
}

card.setConfig({
  dose_entity: "sensor.mahlkonig_e64_ws_dose_target",
  grinder_entity: "sensor.mahlkonig_e64_ws_grind_setting_live_wss",
});

// Reset to default for physics & studio checks
card._pg = {
  archetype: "rules",
  roast: "city",
  process: "unknown",
  quality: "outstanding",
  blend: "100a",
  highlight: "floral",
  avoid: "bitter",
  intensity: "medium",
  dose: 18,
  puck: "ok",
  freshness: "optimal",
};

card.hass = {
  locale: { language: "de" },
  states: {
    "sensor.mahlkonig_e64_ws_dose_target": { state: "18.5", last_updated: "2026-12-08T23:00:00Z" },
    "sensor.mahlkonig_e64_ws_grind_setting_live_wss": {
      state: "109.8",
      attributes: { unit_of_measurement: "µm" },
      last_updated: "2026-12-08T23:00:00Z",
    },
  },
  callWS: async () => ({ ready: true }),
};

// Inject REAL Python ShotAnalytics.to_dict() payload (verifies duration_s & peak_pressure_bar!)
card._state = {
  ready: true,
  local: { active_profile: { roaster: "MARO | Test", coffee: "MIX\nMIX", name: "KARACHO" } },
  latest_shot: fixture.shot,
  latest_analytics: fixture.analytics,
};
card._showOverlay = true;
card._render();

const htmlDe = card.shadowRoot.innerHTML;
// 1. Real analytics keys must render real numbers, NOT "– s" or "– bar"!
const expectedDur = fixture.analytics.duration_s.toFixed(1) + " s";
const expectedPeak = fixture.analytics.peak_pressure_bar.toFixed(1) + " bar";
if (!htmlDe.includes(expectedDur) || !htmlDe.includes(expectedPeak)) {
  throw new Error(`Coach badge missing real analytics (${expectedDur}, ${expectedPeak})`);
}
if (htmlDe.includes("– s ·") || htmlDe.includes("· – bar")) {
  throw new Error("Coach badge rendered placeholder dashes!");
}

// 2. Regression: _draggingDose must clear on pointerup/pointercancel without firing change!
const rng = card.shadowRoot.getElementById("rng-dose");
rng.value = "18";
rng.trigger("pointerdown");
if (!card._draggingDose) throw new Error("Expected _draggingDose true on pointerdown");
rng.trigger("pointercancel");
if (card._draggingDose) throw new Error("Stuck _draggingDose after pointercancel!");

// 3. Regression: Physics — no early pressure spike during headspace fill & realistic First Drip (<16s) and shot time (<40s)!
const earlyPts = card._lastSim.points.filter((p) => p.t <= 2.0);
const maxEarlyP = Math.max(...earlyPts.map((p) => p.p));
if (maxEarlyP > 1.5) {
  throw new Error("Artificial early headspace pressure spike: " + maxEarlyP + " bar");
}
if (card._lastSim.firstDrip > 16 || card._lastSim.totalTime > 42) {
  throw new Error(`Unrealistic physics timing: firstDrip=${card._lastSim.firstDrip}s total=${card._lastSim.totalTime}s`);
}

// 4. Regression: Fine-tuning Stage 3 stop weight can NEVER invert past Stage 4 stop weight, and clamping doesn't accumulate!
for (let i = 0; i < 20; i++) card._applyTweak(2, "stopDelta", 1);
if (!(card._lastProfile.stages[2].stop.value <= card._lastProfile.stages[3].stop.value - 1.0)) {
  throw new Error("Stage 3 stop inverted past Stage 4!");
}
// Clicking minus once immediately decreases by 1g (no accumulated past-clamp overshoot!)
const peakSt3 = card._lastProfile.stages[2].stop.value;
card._applyTweak(2, "stopDelta", -1);
if (card._lastProfile.stages[2].stop.value !== peakSt3 - 1) {
  throw new Error("Accumulated delta overshoot blocked immediate reverse click!");
}

// 5. Regression: Unit-mismatched tweaks drop when switching flow <-> pressure highlight
card._tweaks = {};
card._pg.highlight = "floral"; // Stage 3 is flow (limit unit = bar)
card._applyTweak(2, "limitDelta", -2.0);
card._pg.highlight = "body"; // Stage 3 flips to pressure (limit unit = ml/s)
card._render();
if (card._lastProfile.stages[2].limit.value !== 5.0) {
  throw new Error("Unit-mismatched limit tweak leaked across flow->pressure flip: " + card._lastProfile.stages[2].limit.value);
}

// 6. Regression: Live grinder sensor change updates rendered µm immediately
card.hass = {
  ...card._hass,
  states: {
    ...card._hass.states,
    "sensor.mahlkonig_e64_ws_grind_setting_live_wss": {
      state: "95.2",
      attributes: { unit_of_measurement: "µm" },
      last_updated: "2026-12-08T23:05:00Z",
    },
  },
};
if (!card.shadowRoot.innerHTML.includes("95.2 µm")) {
  throw new Error("Grinder dial live update did not re-render µm badge!");
}

// 7. Regression: Forum Markdown escapes | and newlines cleanly, and failed clipboard does not claim success
(async () => {
  const L = {
    export_title: "MARO Model 1 Profil",
    export_cols: ["#", "Stage", "Modus", "Verlauf & Limit", "Stop"],
    export_meta: (p, s) => `Dosis: ${p.dose} g`,
    mode_pressure: "Druck",
    mode_flow: "Fluss",
    sentence_first: (t, tr, l) => `${t} in ${tr} mit einem Limit von ${l}`,
    sentence_next: (t, tr, l) => `Verlauf von letztem Wert zu ${t} in ${tr} mit einem Limit von ${l}`,
    stop_labels: { time: "Stop-Zeit", weight: "Stop-Gewicht" },
    grind_title: "Mahlgrad-Hinweis",
    copied: "Kopiert!",
    copy_failed: "Kopieren blockiert",
    copy_profile: "Text",
    copy_forum: "Forum-MD",
  };
  await card._copyProfileToClipboard(card._lastProfile, card._lastSim, L, "markdown");
  if (!lastClipboard.includes("MARO \\| Test · MIX MIX")) {
    throw new Error("Markdown did not escape pipe/newline in bean name: " + lastClipboard);
  }
  allowClipboard = false;
  await card._copyProfileToClipboard(card._lastProfile, card._lastSim, L, "text");
  if (card._copiedMode !== null || !card._copyFailed) {
    throw new Error("Failed clipboard falsely reported success!");
  }
})().catch((e) => {
  console.error(e);
  process.exit(1);
});

// 8. Verify all 5 archetypes x 6 processes x 2 langs render cleanly with exact weight stops
for (const arch of ["rules", "blooming", "turbo", "lever", "slayer"]) {
  for (const proc of ["washed", "natural", "honey", "anaerobic", "decaf", "unknown"]) {
    for (const lang of ["de", "en"]) {
      card._hass.locale.language = lang;
      card._tweaks = {};
      card._pg = {
        archetype: arch,
        roast: arch === "blooming" ? "light" : "city",
        process: proc,
        quality: "outstanding",
        blend: "100a",
        highlight: "body",
        avoid: "bitter",
        intensity: "allonge",
        dose: 24,
        puck: "ok",
        freshness: "optimal",
      };
      card._render();
      const { points, totalTime, finalWeight } = card._lastSim;
      if (points.some((p, i) => i > 0 && p.t <= points[i - 1].t)) {
        throw new Error("Time did not advance at a stage boundary for " + arch);
      }
      if (points.at(-1).t !== totalTime || points.at(-1).w !== finalWeight) {
        throw new Error("Last sample disagrees with totals for " + arch);
      }
      const initial = card._lastProfile.stages[0];
      const second = points.find((p) => p.stage !== initial.name);
      if (initial.stop.type === "time" && second?.t !== initial.stop.value) {
        throw new Error("Wrong stage duration for " + arch);
      }
      const out = card.shadowRoot.innerHTML;
      if (out.includes("NaN") || out.includes("undefined")) {
        throw new Error(`NaN/undefined for ${arch}/${proc}/${lang}`);
      }
      if ((out.match(/class="pg-stage(?:\s+done)?"/g) || []).length !== 4) {
        throw new Error(`Expected 4 stages for ${arch}`);
      }
      if (card._lastProfile.stages[3].stop.type !== "weight" || card._lastProfile.stages[3].stop.value !== 120) {
        throw new Error(`Allongé 24g must finish on 120g stop weight for ${arch}`);
      }
    }
  }
}

// 9. Two stale cards share the persisted list, including same-name conflicts.
(async () => {
  const assert = require("node:assert/strict");
  const key = "maro_model_1_profile_presets_v1";
  storage.delete(key);
  let lock = Promise.resolve();
  sandbox.navigator.locks = {
    request: (name, fn) => {
      assert.equal(name, key);
      lock = lock.then(fn);
      return lock;
    },
  };
  const a = new CardCls();
  const b = new CardCls();
  a._render = b._render = () => {};
  const preset = (name, dose) => ({ name, pg: { ...a._pg, dose }, tweaks: {} });
  await Promise.all([
    a._updatePreset("A", preset("A", 17)),
    b._updatePreset("B", preset("B", 18)),
  ]);
  const saved = () => JSON.parse(storage.get(key));
  assert.deepEqual(saved().map(p => p.name), ["B", "A"]);
  await a._updatePreset("A", null, a._presets[0]);
  assert.deepEqual(saved().map(p => p.name), ["B"]);
  await a._updatePreset("B", preset("B", 20), a._presets[0]);
  await b._updatePreset("B", null, b._presets[0]);
  assert.equal(b._presetError, "preset_conflict");
  assert.equal(saved()[0].pg.dose, 20);
  storage.set(key, JSON.stringify(Array.from({ length: 12 }, (_, i) => preset(String(i), 18))));
  const full = storage.get(key);
  await a._updatePreset("extra", preset("extra", 19));
  assert.equal(a._presetError, "preset_full");
  assert.equal(storage.get(key), full);
  storage.set(key, "invalid json");
  await a._updatePreset("new", preset("new", 18));
  assert.equal(a._presetError, "preset_error");
  assert.equal(storage.get(key), "invalid json");

  // 10. Resolve requests in reverse order, without relying on timer delays.
  const requests = [];
  const setup = (tag) => {
    const view = new (registry.get(tag))();
    view._render = () => {};
    view._state = { entry_id: "machine-A", ready: true };
    view._hass = {
      callWS: msg => new Promise(resolve => requests.push({ msg, resolve })),
      callService: (_, service, msg) => new Promise(resolve => requests.push({ msg, resolve })),
    };
    return view;
  };
  const shot = setup("maro-shot-card");
  const old = shot._loadShotById("old");
  const latest = shot._loadShotById("latest");
  assert.equal(requests[0].msg.entry_id, "machine-A");
  requests.pop().resolve({ shot: { shotId: "latest" } });
  await latest;
  requests.pop().resolve({ shot: { shotId: "old" } });
  await old;
  assert.equal(shot._shot.shotId, "latest");
  const compare = shot._loadCompareShot("old");
  await shot._loadCompareShot("");
  requests.pop().resolve({ shot: { shotId: "old" } });
  await compare;
  assert.equal(shot._compareShot, null);
  const stages = shot._toggleStages();
  const write = shot._toggleShare();
  assert.equal(requests.at(-1).msg.entry_id, "machine-A");
  const next = shot._loadShotById("B");
  requests.pop().resolve({ shot: { shotId: "B", shared: false } });
  await next;
  requests.pop().resolve();
  requests.pop().resolve({ profile: { name: "old" } });
  await Promise.all([stages, write]);
  assert.equal(shot._shot.shared, false);
  assert.equal(shot._profileTemplate, null);
  shot._shot.time = [0, 1, 9, 10];
  shot._compareShot = { time: [0, 20] };
  assert.equal(shot._sampleAtX(38 + 45, 178), 2);
  assert.equal(shot._sampleAtX(38 + 75, 178), null);

  // Render the actual card with a pinned historical shot outside the recent list.
  const viewer = setup("maro-shot-card");
  viewer.setConfig({ language: "de", grind_unit: "µm" });
  viewer._hass.locale = { language: "en" };
  const brew = (shotId, yieldG) => ({ ...fixture.shot, shotId, yield: yieldG });
  const publish = async (latest, selected = latest.shotId) => {
    viewer._state.latest_shot = latest;
    viewer._state.recent_shots = [latest];
    viewer._state.selected_shot_id = selected;
    await viewer._onStateLoaded();
  };
  const html = () => {
    Object.getPrototypeOf(viewer)._render.call(viewer);
    return viewer.shadowRoot.innerHTML;
  };
  await publish(brew("A", 38.1));
  await publish(brew("B", 38.2));
  assert.equal(viewer._shot.shotId, "B");
  const inspect = viewer._loadShotById("A");
  requests.pop().resolve({ shot: brew("A", 38.1) });
  await inspect;
  await publish({ ...brew("C", 38.3), date: "11.12.26 16:49" });
  assert.equal(viewer._shot.shotId, "A");
  assert.match(html(), /value="A" selected/);
  assert.match(html(), /Früherer Bezug/);
  assert.match(html(), /Sensoren für den letzten Bezug .*11\.12\.26 16:49/);
  assert.match(html(), /Zum letzten Bezug/);
  assert.match(html(), /38\.1 g/);
  assert.match(html(), /95\.0 µm/);
  assert.doesNotMatch(html(), /38\.3 g/);
  const pending = viewer._loadShotById("B");
  await viewer._loadShotById("C");
  requests.pop().resolve({ shot: brew("B", 38.2) });
  await pending;
  assert.equal(viewer._shot.shotId, "C");
  assert.doesNotMatch(html(), /Zum letzten Bezug/);
  assert.doesNotMatch(html(), /Sensoren für den letzten Bezug/);
  // Explicit HA selections override the local view. Repeated refreshes do not refetch.
  const fromHA = publish(brew("C", 38.3), "A");
  requests.pop().resolve({ shot: brew("A", 38.1) });
  await fromHA;
  await publish(brew("C", 38.3), "A");
  assert.equal(viewer._shot.shotId, "A");
  assert.equal(requests.length, 0);
  viewer._showStages = true;
  viewer._profileTemplate = { stages: [
    { flow_target: [[0, 6], [0, 6]], pressure_target: [[0, -1]] },
    { flow_target: [[0, -1]], pressure_target: [[0, -1]] },
    { flow_target: [[0, null]], pressure_target: [[0, 0], [0, 9]] },
    { pressure_target: [[0, -1], [0, 5]] },
  ] };
  assert.match(html(), /Durchfluss · 6\.0 ml\/s/);
  assert.match(html(), /Kein aktiver Sollwert/);
  assert.match(html(), /Druck · 0\.0 → 9\.0 bar/);
  assert.match(html(), /Druck · 5\.0 bar/);
  assert.doesNotMatch(html(), /-1\.0 (ml\/s|bar)/);
  await publish(brew("C", 38.3));
  assert.equal(viewer._profileTemplate, null);
  assert.match(html(), /Letzter Bezug/);
  viewer.setConfig({ language: "auto" });
  assert.match(html(), /Latest shot/);
  viewer._state = { recent_shots: [], latest_shot: null };
  await viewer._onStateLoaded();
  assert.equal(viewer._shot, null);
  const maintenance = setup("maro-maintenance-card");
  maintenance.setConfig({ language: "de" });
  maintenance._state.machines = [{ machine_id: "one", version: "2.1" }];
  Object.getPrototypeOf(maintenance)._render.call(maintenance);
  assert.match(maintenance.shadowRoot.innerHTML, /Update-Status unbekannt/);
  assert.match(maintenance.shadowRoot.innerHTML, /Rückspülen/);
  maintenance._state.local_enabled = true;
  maintenance._state.local = {
    available: true, status: "unknown", profiles_available: false,
    profiles: [{ id: "1/2/3", label: "Cached" }], is_awake: null
  };
  Object.getPrototypeOf(maintenance)._render.call(maintenance);
  assert.match(maintenance.shadowRoot.innerHTML, /Status unbekannt/);
  assert.match(maintenance.shadowRoot.innerHTML, /Profile vorübergehend nicht verfügbar/);
  assert.match(maintenance.shadowRoot.innerHTML, /id="btn-preheat"\s+disabled/);
  assert.doesNotMatch(maintenance.shadowRoot.innerHTML, /id="sel-local-profile"/);
  maintenance._state.local.status = "idle";
  maintenance.setConfig({ language: "en" });
  Object.getPrototypeOf(maintenance)._render.call(maintenance);
  assert.match(maintenance.shadowRoot.innerHTML, /Profiles are temporarily unavailable/);
  assert.doesNotMatch(maintenance.shadowRoot.innerHTML, /id="btn-preheat"\s+disabled/);
  maintenance._state.local.profiles_available = true;
  Object.getPrototypeOf(maintenance)._render.call(maintenance);
  assert.match(maintenance.shadowRoot.innerHTML, /id="sel-local-profile"/);

  const stats = setup("maro-stats-card");
  const week = stats._loadRange(7);
  const quarter = stats._loadRange(90);
  requests.pop().resolve({ stats: { id: 90 }, end_date: "2026-03-29" });
  await quarter;
  requests.pop().resolve({ stats: { id: 7 }, end_date: "2026-03-30" });
  await week;
  assert.equal(stats._stats.id, 90);
  const daily = stats._fillDaily([]);
  assert.equal(daily.length, 90);
  assert.equal(daily.at(-1).date, "2026-03-29");
  assert.equal(daily.at(-2).date, "2026-03-28");

  const explore = setup("maro-explore-card");
  explore._state.recent_shots = [];
  await explore._onStateLoaded();
  explore._state.recent_shots = [{ shotId: "fresh" }];
  await explore._onStateLoaded();
  assert.equal(explore._shotsData.shots[0].shotId, "fresh");
  const page2 = explore._loadShots(2);
  const page3 = explore._loadShots(3);
  requests.pop().resolve({ page: 3, shots: [] });
  await page3;
  requests.pop().resolve({ page: 2, shots: [] });
  await page2;
  await explore._onStateLoaded();
  assert.equal(explore._shotsData.page, 3);
  const firstSearch = explore._searchProfiles();
  explore._profQuery = "second";
  const secondSearch = explore._searchProfiles();
  requests.pop().resolve({ shots: [{ shotId: "second" }] });
  await secondSearch;
  requests.pop().resolve({ shots: [{ shotId: "first" }] });
  await firstSearch;
  assert.equal(explore._profResults.shots[0].shotId, "second");
})().catch((err) => {
  console.error(err);
  process.exit(1);
});
"""
    proc = subprocess.run(
        ["node", "-e", node_script, str(CARD_JS_PATH), fixture_json],
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0, f"Node test failed:\nSTDOUT: {proc.stdout}\nSTDERR: {proc.stderr}"
