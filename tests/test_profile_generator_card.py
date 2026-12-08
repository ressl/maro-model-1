"""Tests for the bundled MARO Profile Generator custom card and version parity."""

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


@pytest.mark.skipif(shutil.which("node") is None, reason="Node.js not installed")
def test_profile_generator_card_js_engine_and_rendering() -> None:
    """Execute the real Lovelace card bundle in a Node VM and verify rules, DE/EN, and SVG."""
    node_script = r"""
const fs = require("fs");
const vm = require("vm");

const code = fs.readFileSync(process.argv[1], "utf8");
const registry = new Map();
const storage = new Map();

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
  navigator: { clipboard: { writeText: async () => {} } },
  setTimeout,
  clearTimeout,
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
card.setConfig({ dose_entity: "sensor.grinder_dose" });
card.hass = {
  locale: { language: "de" },
  states: { "sensor.grinder_dose": { state: "19.0", last_updated: "2026-12-08T23:00:00Z" } },
  callWS: async () => ({ ready: true }),
};

const htmlDe = card.shadowRoot.innerHTML;
for (const needle of [
  "Profil-Generator",
  "19.0 g",
  "Pre-Infusion",
  "Sättigung",
  "Haupt-Extraktion",
  "Decline",
  "mit einem Limit von",
  "Verlauf von letztem Wert zu",
  "<svg viewBox=",
  "ElFerminador/maro-profile-generator",
]) {
  if (!htmlDe.includes(needle)) throw new Error("Missing DE token: " + needle);
}

// Verify extreme rule permutations in both DE and EN never produce NaN/undefined
const combos = [
  { roast: "light", quality: "under", blend: "100a", highlight: "floral", avoid: "sour", intensity: "allonge", dose: 7, puck: "bad", freshness: "fresh" },
  { roast: "fullcity", quality: "smoky", blend: "0a", highlight: "body", avoid: "bitter", intensity: "ristretto", dose: 28, puck: "excellent", freshness: "old" },
  { roast: "unknown", quality: "unknown", blend: "50a", highlight: "unknown", avoid: "none", intensity: "medium", dose: 18, puck: "ok", freshness: "tired" },
  { roast: "city", quality: "outstanding", blend: "70a", highlight: "choco", avoid: "none", intensity: "high", dose: 20, puck: "ok", freshness: "optimal" },
];

for (const lang of ["de", "en"]) {
  for (const combo of combos) {
    card._hass.locale.language = lang;
    card._pg = { ...combo };
    card._render();
    const out = card.shadowRoot.innerHTML;
    if (out.includes("NaN") || out.includes("undefined")) {
      throw new Error("NaN/undefined in output for " + lang + " " + JSON.stringify(combo));
    }
    if ((out.match(/class="pg-stage"/g) || []).length !== 4) {
      throw new Error("Expected 4 stages");
    }
  }
}

// Verify light roast is hotter than dark roast
card._hass.locale.language = "en";
card._pg = { roast: "light", quality: "unknown", blend: "100a", highlight: "unknown", avoid: "none", intensity: "medium", dose: 18, puck: "ok", freshness: "optimal" };
card._render();
const lightTemp = parseFloat(card.shadowRoot.innerHTML.match(/([0-9.]+)\s*°C/)[1]);
card._pg.roast = "fullcity";
card._render();
const darkTemp = parseFloat(card.shadowRoot.innerHTML.match(/([0-9.]+)\s*°C/)[1]);
if (!(lightTemp > darkTemp + 3.5)) {
  throw new Error("Expected lightTemp (" + lightTemp + ") > darkTemp (" + darkTemp + ") + 3.5");
}
"""
    proc = subprocess.run(
        ["node", "-e", node_script, str(CARD_JS_PATH)],
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0, f"Node test failed:\nSTDOUT: {proc.stdout}\nSTDERR: {proc.stderr}"
