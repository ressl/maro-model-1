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
"""
    proc = subprocess.run(
        ["node", "-e", node_script, str(CARD_JS_PATH), fixture_json],
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0, f"Node test failed:\nSTDOUT: {proc.stdout}\nSTDERR: {proc.stderr}"
