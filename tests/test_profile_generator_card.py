"""Tests for the bundled MARO Profile Studio card (v2.4.0) and version parity."""

from __future__ import annotations

import json
from pathlib import Path
import re
import shutil
import subprocess

import pytest
import yaml

from custom_components.maro_model_1.const import (
    FRONTEND_CARD_URL,
    INTEGRATION_VERSION,
)

REPO_ROOT = Path(__file__).resolve().parents[1]
CARD_JS_PATH = REPO_ROOT / "custom_components" / "maro_model_1" / "frontend" / "maro-model-1-cards.js"
MANIFEST_PATH = REPO_ROOT / "custom_components" / "maro_model_1" / "manifest.json"
PYPROJECT_PATH = REPO_ROOT / "pyproject.toml"
DASHBOARDS_DIR = REPO_ROOT / "dashboards"


def test_version_consistency_across_files() -> None:
    """Ensure manifest.json, const.py, pyproject.toml, and frontend JS agree on version."""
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
def test_profile_generator_card_v240_studio_features() -> None:
    """Execute the real Lovelace card bundle in a Node VM and verify all v2.4.0 upgrades."""
    node_script = r"""
const fs = require("fs");
const vm = require("vm");

const code = fs.readFileSync(process.argv[1], "utf8");
const registry = new Map();
const storage = new Map();
let lastClipboard = "";

class MockShadowRoot {
  constructor() { this.innerHTML = ""; }
  getElementById() { return null; }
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
  document: { createElement: (tag) => ({ tag }) },
  navigator: { clipboard: { writeText: async (txt) => { lastClipboard = txt; } } },
  setTimeout: () => 1,
  clearTimeout: () => {},
  TextEncoder,
  URL,
};

vm.runInNewContext(code, sandbox);

const expectedCards = [
  "maro-shot-card",
  "maro-stats-card",
  "maro-maintenance-card",
  "maro-explore-card",
  "maro-profile-generator-card",
];
for (const tag of expectedCards) {
  if (!registry.has(tag)) throw new Error("Missing card: " + tag);
  if (!registry.has(tag + "-editor")) throw new Error("Missing editor: " + tag + "-editor");
}
if (sandbox.window.customCards.length !== expectedCards.length) {
  throw new Error("Expected " + expectedCards.length + " customCards");
}

const CardCls = registry.get("maro-profile-generator-card");
const card = new CardCls();
card.setConfig({
  dose_entity: "sensor.mahlkonig_e64_ws_dose_target",
  grinder_entity: "sensor.mahlkonig_e64_ws_grind_setting_live_wss",
});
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

// Inject live WS state (local active profile + real 10-Hz last shot + analytics)
card._state = {
  ready: true,
  local: { active_profile: { roaster: "MARO", coffee: "MIX MIX", name: "KARACHO" } },
  latest_shot: {
    dose: 18.0,
    yield: 38.1,
    roaster: { name: "MARO" },
    coffee: { name: "MIX MIX" },
    profile: { name: "KARACHO" },
    time: [0, 2, 5, 10, 15, 20, 25, 30],
    pressure: [0.2, 1.5, 8.7, 8.6, 8.4, 8.1, 7.8, 7.2],
    flow: [4.8, 3.2, 1.0, 1.4, 1.8, 2.0, 2.2, 2.4],
  },
  latest_analytics: {
    brew_ratio: 2.12,
    duration_seconds: 30.0,
    peak_pressure: 8.7,
    grind_feedback_label: "finer",
    channeling_level: "low",
    flow_category: "typical",
    summary_de: "Abfallendes Profil 30.0 s, 38.1 g.",
    summary_en: "Declining profile 30.0 s, 38.1 g.",
  },
};
card._showOverlay = true;
card._render();

const htmlDe = card.shadowRoot.innerHTML;
for (const needle of [
  "MARO · MIX MIX",
  "18.5 g",
  "Dial-In-Coach",
  "109.8 µm",
  "99.8 µm",
  "stroke=\"#ffffff\"",
  "ElFerminador/maro-profile-generator",
  "1. Tropfen",
]) {
  if (!htmlDe.includes(needle)) throw new Error("Missing DE Studio token: " + needle);
}

// 1. Verify Stop-Weight bugfix: Pressure-bias (body) + Allongé MUST end Stage 4 on exact Stop Weight (90g), NOT 5s!
card._pg = {
  archetype: "rules",
  roast: "city",
  process: "washed",
  quality: "outstanding",
  blend: "100a",
  highlight: "body",
  avoid: "none",
  intensity: "allonge",
  dose: 18,
  puck: "ok",
  freshness: "optimal",
};
card._render();
if (!card._lastProfile || card._lastProfile.stopWeight !== 90) {
  throw new Error("Expected stopWeight 90, got " + card._lastProfile?.stopWeight);
}
const st4 = card._lastProfile.stages[3];
if (st4.stop.type !== "weight" || st4.stop.value !== 90) {
  throw new Error("Stop-Weight bug! Stage 4 stop was " + JSON.stringify(st4.stop));
}

// 2. Verify all 5 archetypes + all 6 processing methods in DE & EN with zero NaN/undefined
for (const arch of ["rules", "blooming", "turbo", "lever", "slayer"]) {
  for (const proc of ["washed", "natural", "honey", "anaerobic", "decaf", "unknown"]) {
    for (const lang of ["de", "en"]) {
      card._hass.locale.language = lang;
      card._pg = {
        archetype: arch,
        roast: arch === "blooming" ? "light" : "city",
        process: proc,
        quality: "outstanding",
        blend: "100a",
        highlight: "floral",
        avoid: "bitter",
        intensity: "medium",
        dose: 18,
        puck: "ok",
        freshness: "optimal",
      };
      card._render();
      const out = card.shadowRoot.innerHTML;
      if (out.includes("NaN") || out.includes("undefined")) {
        throw new Error("NaN/undefined for arch=" + arch + " proc=" + proc + " lang=" + lang);
      }
      if ((out.match(/class="pg-stage(?:\s+done)?"/g) || []).length !== 4) {
        throw new Error("Expected 4 stages for arch=" + arch);
      }
      if (card._lastProfile.stages[3].stop.type !== "weight") {
        throw new Error("Final stage must end on weight for arch=" + arch);
      }
    }
  }
}

// 3. Verify Live Fine-Tuning modifies temp & stage target
card._hass.locale.language = "de";
card._pg = { archetype: "lever", roast: "city", process: "unknown", quality: "outstanding", blend: "100a", highlight: "body", avoid: "none", intensity: "medium", dose: 18, puck: "ok", freshness: "optimal" };
card._tweaks = {};
card._render();
const baseTemp = card._lastProfile.temp;
const baseTarget = card._lastProfile.stages[2].target.value;
card._applyTweak(null, "tempDelta", 1.5);
card._applyTweak(2, "targetDelta", 0.6);
if (card._lastProfile.temp !== baseTemp + 1.5) {
  throw new Error("Temp tweak failed: " + baseTemp + " -> " + card._lastProfile.temp);
}
if (Math.abs(card._lastProfile.stages[2].target.value - (baseTarget + 0.6)) > 0.05) {
  throw new Error("Stage target tweak failed");
}

// 4. Verify Expert view mode & Stage checklist & Discourse Markdown export
card._checkedStages.add(0);
card._viewMode = "expert";
card._render();
if (!card.shadowRoot.innerHTML.includes("pg-expert-grid")) {
  throw new Error("Expert mode grid missing");
}
card._viewMode = "extreme";
card._render();
if (!card.shadowRoot.innerHTML.includes("pg-stage done")) {
  throw new Error("Checked stage class missing");
}
const L = {
  sentence_first: (t, tr, l) => `${t} in ${tr} mit einem Limit von ${l}`,
  sentence_next: (t, tr, l) => `Verlauf von letztem Wert zu ${t} in ${tr} mit einem Limit von ${l}`,
  stop_labels: { time: "Stop-Zeit", weight: "Stop-Gewicht" },
  grind_title: "Mahlgrad-Hinweis",
  copied: "Kopiert!",
  copy_profile: "Text",
  copy_forum: "Forum-MD",
};
card._copyProfileToClipboard(card._lastProfile, card._lastSim, L, "markdown");
if (!lastClipboard.includes("| # | Stage |") || !lastClipboard.includes("MARO Model 1 Profil")) {
  throw new Error("Forum Markdown clipboard format invalid: " + lastClipboard);
}

// 5. Verify Adapt-from-Last-Shot updates dose & enables overlay
card._showOverlay = false;
card._pg.dose = 22;
card._adaptFromLastShot({ coach_adapted_toast: "Adapted" });
if (card._pg.dose !== 18 || !card._showOverlay) {
  throw new Error("Adapt from last shot failed");
}
"""
    proc = subprocess.run(
        ["node", "-e", node_script, str(CARD_JS_PATH)],
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0, f"Node test failed:\nSTDOUT: {proc.stdout}\nSTDERR: {proc.stderr}"
