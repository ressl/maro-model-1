/**
 * MARO Model 1 — Custom Lovelace Cards Suite (Zero Dependencies)
 *
 * Cards included:
 *  - custom:maro-shot-card         (10 Hz Shotviewer, Comparison, Playback, Analytics, QR Share, Write Actions)
 *  - custom:maro-stats-card        (7/30/90d Consumption Chart + Top Roasters, Coffees & Profiles)
 *  - custom:maro-maintenance-card  (Machine Cockpit, Maintenance Rings, Energy/Water, Optional Smart Plug)
 *  - custom:maro-explore-card      (Shot Library, Community Profile Search + QR, Roasters & Create Coffee)
 */

(() => {
  "use strict";

  const DOMAIN = "maro_model_1";
  const VERSION = "2.2.0";
  const SHARE_BASE = "https://share.maro.coffee";

  // ---------------------------------------------------------------------------
  // Localization (DE / EN automatic from hass.locale)
  // ---------------------------------------------------------------------------
  const I18N = {
    de: {
      pressure: "Druck (bar)",
      flow: "Flow (g/s)",
      pressure_target: "Druckziel",
      flow_target: "Flowziel",
      scale: "Waage (g)",
      virtual_scale: "Virt. Waage (ml)",
      puck_resistance: "Puck-Widerstand",
      stages: "Stages",
      compare: "Vergleich",
      none: "Keiner",
      dose: "Dosis",
      yield: "Ertrag",
      ratio: "Verhältnis",
      duration: "Dauer",
      temp: "Temp",
      grind: "Mahlgrad",
      peak_pressure: "Max Druck",
      peak_flow: "Max Flow",
      first_drip: "1. Tropfen",
      grind_feedback: "Mahlgrad-Feedback",
      channeling: "Channeling",
      target_match: "Profil-Treue",
      share: "Teilen",
      unshare: "Freigabe aus",
      recipe: "Rezept",
      stages_btn: "Profil-Stages",
      refresh: "Sync",
      play: "Abspielen",
      pause: "Pause",
      copy: "Kopieren",
      copied: "Kopiert!",
      open_link: "Öffnen",
      loading: "Lade MARO Daten…",
      no_shots: "Noch keine Bezüge vorhanden.",
      shots: "Bezüge",
      coffee_used: "Kaffee",
      output_yield: "Ertrag",
      avg_day: "Ø / Tag",
      top_roasters: "Top Röster",
      top_coffees: "Top Kaffees",
      top_profiles: "Top Profile",
      backflush: "Rückspülen",
      descale: "Entkalken",
      water_total: "Wasser gesamt",
      water_descale: "Seit Entkalk.",
      energy_total: "Energie gesamt",
      on_time: "Betriebszeit",
      cockpit_title: "Maschinen-Cockpit",
      coffees_label: "Kaffees",
      firmware_ok: "Aktuell",
      firmware_update: "Update",
      power_on: "Eingeschaltet",
      power_off: "Ausgeschaltet",
      preheat: "Vorheizen",
      sleep: "Standby",
      active_profile: "Aktives Brühprofil",
      local_api: "Lokal",
      local_offline: "Offline",
      cloud_not_connected: "MARO Home Cloud ist nicht verbunden (optional über „Neu konfigurieren“ aktivierbar).",
      status_map: {
        sleeping: "Standby",
        starting: "Startet",
        idle: "Bereit",
        circulating: "Vorwärmen",
        brewing: "Bezug läuft",
        cleaning: "Reinigung",
        hotwater: "Heißwasser",
        steaming: "Dampf",
        cooling: "Kühlt ab",
        flushing: "Spülen",
        water_empty: "Wassertank leer",
        water_full: "Tank bestätigen",
        preheating: "Heizt vor",
        preheated: "Vorgeheizt",
        panic: "Störung",
        shutting_down: "Fährt herunter",
        service: "Servicemodus",
        offline: "Offline",
      },
      tab_library: "Bezugsdatenbank",
      tab_profiles: "Profilsuche",
      tab_roasters: "Kaffees & Röster",
      search_shots_ph: "Suche Röster, Kaffee, Profil…",
      search_profiles_ph: "z. B. Blooming, Espresso, MARO…",
      recipes_only: "Nur Rezepte",
      curated_only: "Nur MARO / Röster",
      search_btn: "Suchen",
      add_coffee: "+ Kaffee anlegen",
      coffee_name: "Kaffeename",
      roaster_name: "Röster",
      origin: "Herkunft",
      description: "Notizen / Beschreibung",
      coffee_url: "Shop-URL (optional)",
      save_coffee: "Kaffee speichern",
      saved: "Gespeichert!",
      qr_scan_hint: "QR-Code für Share-Link / Model 1",
      template_code: "Vorlagen-Code",
      sync_claims: "Claims Sync",
      gf: {
        coarser: "gröber",
        ok_coarser: "etwas gröber",
        perfect: "perfekt",
        ok_finer: "etwas feiner",
        finer: "feiner",
      },
      ch: { low: "Niedrig", moderate: "Mittel", high: "Hoch", severe: "Stark" },
      tm: { close: "Sehr genau", slightly_off: "Leicht abw.", far_off: "Stark abw." },
      mode: { 0: "Explorer", 1: "Expert", 2: "Extreme" },
    },
    en: {
      pressure: "Pressure (bar)",
      flow: "Flow (g/s)",
      pressure_target: "Pressure target",
      flow_target: "Flow target",
      scale: "Scale (g)",
      virtual_scale: "Virt. Scale (ml)",
      puck_resistance: "Puck Resistance",
      stages: "Stages",
      compare: "Compare",
      none: "None",
      dose: "Dose",
      yield: "Yield",
      ratio: "Ratio",
      duration: "Duration",
      temp: "Temp",
      grind: "Grind",
      peak_pressure: "Peak Bar",
      peak_flow: "Peak Flow",
      first_drip: "First Drip",
      grind_feedback: "Grind Feedback",
      channeling: "Channeling",
      target_match: "Target Match",
      share: "Share",
      unshare: "Unshare",
      recipe: "Recipe",
      stages_btn: "Profile Stages",
      refresh: "Sync",
      play: "Replay",
      pause: "Pause",
      copy: "Copy",
      copied: "Copied!",
      open_link: "Open",
      loading: "Loading MARO data…",
      no_shots: "No shots recorded yet.",
      shots: "Shots",
      coffee_used: "Coffee",
      output_yield: "Yield",
      avg_day: "Avg / Day",
      top_roasters: "Top Roasters",
      top_coffees: "Top Coffees",
      top_profiles: "Top Profiles",
      backflush: "Backflush",
      descale: "Descale",
      water_total: "Total Water",
      water_descale: "Since Descale",
      energy_total: "Total Energy",
      on_time: "On-Time",
      cockpit_title: "Machine Cockpit",
      coffees_label: "Coffees",
      firmware_ok: "Up to date",
      firmware_update: "Update",
      power_on: "Powered On",
      power_off: "Powered Off",
      preheat: "Preheat",
      sleep: "Sleep",
      active_profile: "Active Brew Profile",
      local_api: "Local",
      local_offline: "Offline",
      cloud_not_connected: "MARO Home Cloud is not connected (optionally enable via Reconfigure).",
      status_map: {
        sleeping: "Sleeping",
        starting: "Starting",
        idle: "Idle",
        circulating: "Circulating",
        brewing: "Brewing",
        cleaning: "Cleaning",
        hotwater: "Hot water",
        steaming: "Steaming",
        cooling: "Cooling down",
        flushing: "Flushing",
        water_empty: "Water tank empty",
        water_full: "Confirm water tank",
        preheating: "Preheating",
        preheated: "Preheated",
        panic: "Fault",
        shutting_down: "Shutting down",
        service: "Service mode",
        offline: "Offline",
      },
      tab_library: "Shot Library",
      tab_profiles: "Profile Search",
      tab_roasters: "Coffees & Roasters",
      search_shots_ph: "Search roaster, coffee, profile…",
      search_profiles_ph: "e.g. Blooming, Espresso, MARO…",
      recipes_only: "Recipes only",
      curated_only: "MARO / Roasters only",
      search_btn: "Search",
      add_coffee: "+ Add Coffee",
      coffee_name: "Coffee name",
      roaster_name: "Roaster",
      origin: "Origin",
      description: "Tasting notes / description",
      coffee_url: "Shop URL (optional)",
      save_coffee: "Save Coffee",
      saved: "Saved!",
      qr_scan_hint: "QR code for Share link / Model 1",
      template_code: "Template code",
      sync_claims: "Sync Claims",
      gf: {
        coarser: "coarser",
        ok_coarser: "slightly coarser",
        perfect: "perfect",
        ok_finer: "slightly finer",
        finer: "finer",
      },
      ch: { low: "Low", moderate: "Moderate", high: "High", severe: "Severe" },
      tm: { close: "Close", slightly_off: "Slightly off", far_off: "Far off" },
      mode: { 0: "Explorer", 1: "Expert", 2: "Extreme" },
    },
  };

  function getLang(hass) {
    const lang = hass?.locale?.language || hass?.language || "en";
    return String(lang).toLowerCase().startsWith("de") ? "de" : "en";
  }

  function t(hass, key) {
    const lang = getLang(hass);
    return I18N[lang]?.[key] ?? I18N.en[key] ?? key;
  }

  function esc(str) {
    return String(str ?? "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#39;");
  }

  function safeHttpUrl(raw) {
    if (!raw) return null;
    try {
      const parsed = new URL(String(raw));
      if (parsed.protocol === "http:" || parsed.protocol === "https:") {
        return parsed.href;
      }
    } catch {
      return null;
    }
    return null;
  }

  function fmtNum(v, digits = 1) {
    return Number.isFinite(Number(v)) ? Number(v).toFixed(digits) : "–";
  }

  function fmtDurationHuman(sec) {
    const s = Math.max(0, Math.floor(Number(sec) || 0));
    const d = Math.floor(s / 86400);
    const h = Math.floor((s % 86400) / 3600);
    const m = Math.floor((s % 3600) / 60);
    if (d > 0) return `${d}d ${h}h`;
    if (h > 0) return `${h}h ${m}m`;
    return `${m}m`;
  }

  function nestedName(obj) {
    if (!obj) return "";
    return typeof obj === "string" ? obj : obj.name || "";
  }

  // ---------------------------------------------------------------------------
  // Self-Contained ISO-18004 QR Code SVG Generator (Byte Mode, ECC-L, V1–V4)
  // Generates crisp offline SVG QR codes for share.maro.coffee URLs & codes
  // ---------------------------------------------------------------------------
  const QR = (() => {
    const EXP = new Uint8Array(512);
    const LOG = new Uint8Array(256);
    let x = 1;
    for (let i = 0; i < 255; i++) {
      EXP[i] = x;
      LOG[x] = i;
      x = (x << 1) ^ (x & 0x80 ? 0x11d : 0);
    }
    for (let i = 255; i < 512; i++) EXP[i] = EXP[i - 255];

    function gfMul(a, b) {
      return a === 0 || b === 0 ? 0 : EXP[LOG[a] + LOG[b]];
    }

    function rsGenPoly(deg) {
      let poly = [1];
      for (let i = 0; i < deg; i++) {
        const next = new Array(poly.length + 1).fill(0);
        for (let j = 0; j < poly.length; j++) {
          next[j] ^= poly[j];
          next[j + 1] ^= gfMul(poly[j], EXP[i]);
        }
        poly = next;
      }
      return poly;
    }

    function rsEncode(data, ecCount) {
      const gen = rsGenPoly(ecCount);
      const res = new Uint8Array(ecCount);
      for (let i = 0; i < data.length; i++) {
        const factor = data[i] ^ res[0];
        for (let j = 0; j < ecCount - 1; j++) res[j] = res[j + 1];
        res[ecCount - 1] = 0;
        for (let j = 0; j < ecCount; j++) res[j] ^= gfMul(gen[j + 1], factor);
      }
      return res;
    }

    // Version table for ECC-L (single block for V1..V4): [size, dataBytes, ecBytes, alignPos]
    const VERSIONS = [
      null,
      [21, 19, 7, []],
      [25, 34, 10, [18]],
      [29, 55, 15, [22]],
      [33, 80, 20, [26]],
    ];
    // Precomputed 15-bit format strings for ECC-L (01) and Mask 0..7 (with BCH & XOR 0x5412)
    const FORMAT_BITS = [
      0x77c4, 0x72f3, 0x7daa, 0x789d, 0x662f, 0x6318, 0x6c41, 0x6976,
    ];

    function buildMatrix(text) {
      const bytes = new TextEncoder().encode(text);
      let ver = 1;
      while (ver < VERSIONS.length && bytes.length + 2 > VERSIONS[ver][1]) ver++;
      if (ver >= VERSIONS.length) return null;

      const [size, dataBytes, ecBytes, aligns] = VERSIONS[ver];
      const bits = [];
      const pushBits = (val, len) => {
        for (let i = len - 1; i >= 0; i--) bits.push((val >> i) & 1);
      };
      // Byte mode (0100), 8-bit length, payload, terminator
      pushBits(0b0100, 4);
      pushBits(bytes.length, 8);
      for (const b of bytes) pushBits(b, 8);
      for (let i = 0; i < 4 && bits.length < dataBytes * 8; i++) bits.push(0);
      while (bits.length % 8 !== 0) bits.push(0);

      const codewords = [];
      for (let i = 0; i < bits.length; i += 8) {
        let v = 0;
        for (let j = 0; j < 8; j++) v = (v << 1) | bits[i + j];
        codewords.push(v);
      }
      const padBytes = [0xec, 0x11];
      let pi = 0;
      while (codewords.length < dataBytes) {
        codewords.push(padBytes[pi % 2]);
        pi++;
      }
      const ec = rsEncode(codewords, ecBytes);
      const all = [...codewords, ...ec];
      const stream = [];
      for (const b of all) {
        for (let i = 7; i >= 0; i--) stream.push((b >> i) & 1);
      }

      const mat = Array.from({ length: size }, () => new Int8Array(size).fill(-1));
      const func = Array.from({ length: size }, () => new Uint8Array(size));

      const setFunc = (r, c, val) => {
        if (r >= 0 && r < size && c >= 0 && c < size) {
          mat[r][c] = val;
          func[r][c] = 1;
        }
      };

      const drawFinder = (r0, c0) => {
        for (let dr = -1; dr <= 7; dr++) {
          for (let dc = -1; dc <= 7; dc++) {
            const inside = dr >= 0 && dr <= 6 && dc >= 0 && dc <= 6;
            const dark =
              inside &&
              (dr === 0 ||
                dr === 6 ||
                dc === 0 ||
                dc === 6 ||
                (dr >= 2 && dr <= 4 && dc >= 2 && dc <= 4));
            setFunc(r0 + dr, c0 + dc, dark ? 1 : 0);
          }
        }
      };
      drawFinder(0, 0);
      drawFinder(0, size - 7);
      drawFinder(size - 7, 0);

      for (const pos of aligns) {
        for (let dr = -2; dr <= 2; dr++) {
          for (let dc = -2; dc <= 2; dc++) {
            const dark = Math.max(Math.abs(dr), Math.abs(dc)) !== 1;
            setFunc(pos + dr, pos + dc, dark ? 1 : 0);
          }
        }
      }

      for (let i = 8; i < size - 8; i++) {
        setFunc(6, i, i % 2 === 0 ? 1 : 0);
        setFunc(i, 6, i % 2 === 0 ? 1 : 0);
      }
      setFunc(size - 8, 8, 1);

      // Reserve format info areas
      for (let i = 0; i < 9; i++) {
        if (!func[8][i]) setFunc(8, i, 0);
        if (!func[i][8]) setFunc(i, 8, 0);
      }
      for (let i = 0; i < 8; i++) {
        setFunc(8, size - 1 - i, 0);
        setFunc(size - 1 - i, 8, 0);
      }

      // Place data bits (mask 0: (r + c) % 2 === 0)
      let idx = 0;
      let upward = true;
      for (let col = size - 1; col >= 1; col -= 2) {
        if (col === 6) col = 5;
        for (let step = 0; step < size; step++) {
          const r = upward ? size - 1 - step : step;
          for (let dc = 0; dc < 2; dc++) {
            const c = col - dc;
            if (!func[r][c]) {
              const bit = idx < stream.length ? stream[idx++] : 0;
              mat[r][c] = bit ^ ((r + c) % 2 === 0 ? 1 : 0);
            }
          }
        }
        upward = !upward;
      }

      // Write format bits for ECC-L, Mask 0
      const fmt = FORMAT_BITS[0];
      const fbit = (i) => (fmt >> i) & 1;
      for (let i = 0; i <= 5; i++) mat[8][i] = fbit(14 - i);
      mat[8][7] = fbit(8);
      mat[8][8] = fbit(7);
      mat[7][8] = fbit(6);
      for (let i = 0; i <= 5; i++) mat[5 - i][8] = fbit(5 - i);
      for (let i = 0; i <= 6; i++) mat[size - 1 - i][8] = fbit(14 - i);
      for (let i = 0; i <= 7; i++) mat[8][size - 8 + i] = fbit(7 - i);

      return mat;
    }

    function toSvg(text, px = 148) {
      const mat = buildMatrix(text);
      if (!mat) return "";
      const n = mat.length;
      const quiet = 3;
      const total = n + quiet * 2;
      let rects = "";
      for (let r = 0; r < n; r++) {
        for (let c = 0; c < n; c++) {
          if (mat[r][c] === 1) {
            rects += `<rect x="${c + quiet}" y="${r + quiet}" width="1" height="1"/>`;
          }
        }
      }
      return `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 ${total} ${total}" width="${px}" height="${px}" shape-rendering="crispEdges" role="img" aria-label="QR Code"><rect width="${total}" height="${total}" fill="#ffffff" rx="2"/><g fill="#18121b">${rects}</g></svg>`;
    }

    return { buildMatrix, toSvg };
  })();

  // ---------------------------------------------------------------------------
  // Shared Styles for all MARO Cards
  // ---------------------------------------------------------------------------
  const BASE_STYLES = `
    :host {
      display: block;
      --maro-accent: #90218A;
      --maro-accent-bright: #c55bc5;
      --maro-gold: #ffc452;
      --maro-flow: #5ea3f7;
      --maro-teal: #14b8a6;
      --maro-danger: #ef4444;
      --maro-ok: #22c55e;
      --maro-warn: #f59e0b;
      --maro-surface: var(--ha-card-background, var(--card-background-color, #1e1a22));
      --maro-surface-alt: rgba(144, 33, 138, 0.08);
      --maro-border: var(--divider-color, rgba(255, 255, 255, 0.1));
      --maro-text: var(--primary-text-color, #f4eef6);
      --maro-muted: var(--secondary-text-color, #a89eb0);
      font-family: var(--paper-font-body1_-_font-family, -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif);
    }
    ha-card {
      display: block;
      background: var(--maro-surface);
      border-radius: var(--ha-card-border-radius, 16px);
      border: 1px solid var(--maro-border);
      overflow: hidden;
      padding: 18px;
      color: var(--maro-text);
      box-sizing: border-box;
    }
    .header-row {
      display: flex;
      justify-content: space-between;
      align-items: flex-start;
      gap: 12px;
      flex-wrap: wrap;
      margin-bottom: 14px;
    }
    .kicker {
      font-size: 0.72rem;
      font-weight: 700;
      letter-spacing: 0.12em;
      text-transform: uppercase;
      color: var(--maro-accent-bright);
      display: flex;
      align-items: center;
      gap: 8px;
      margin-bottom: 4px;
    }
    .title {
      font-size: 1.32rem;
      font-weight: 700;
      line-height: 1.2;
      margin: 0;
    }
    .subtitle {
      font-size: 0.85rem;
      color: var(--maro-muted);
      margin-top: 3px;
    }
    .badge {
      display: inline-flex;
      align-items: center;
      gap: 4px;
      padding: 2px 9px;
      border-radius: 999px;
      font-size: 0.72rem;
      font-weight: 700;
      letter-spacing: 0.04em;
      background: rgba(144, 33, 138, 0.18);
      color: var(--maro-accent-bright);
      border: 1px solid rgba(197, 91, 197, 0.35);
    }
    .badge.ok { background: rgba(34, 197, 94, 0.16); color: #4ade80; border-color: rgba(74, 222, 128, 0.35); }
    .badge.warn { background: rgba(245, 158, 11, 0.16); color: #fbbf24; border-color: rgba(251, 191, 36, 0.35); }
    .badge.danger { background: rgba(239, 68, 68, 0.16); color: #f87171; border-color: rgba(248, 113, 113, 0.35); }
    .badge.gold { background: rgba(255, 196, 82, 0.16); color: #ffc452; border-color: rgba(255, 196, 82, 0.35); }
    .kpi-grid {
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(96px, 1fr));
      gap: 8px;
      margin-bottom: 14px;
    }
    .kpi {
      background: rgba(127, 127, 127, 0.07);
      border: 1px solid var(--maro-border);
      border-radius: 12px;
      padding: 9px 11px;
      min-width: 0;
    }
    .kpi-label {
      font-size: 0.68rem;
      text-transform: uppercase;
      letter-spacing: 0.07em;
      color: var(--maro-muted);
      font-weight: 600;
      white-space: nowrap;
      overflow: hidden;
      text-overflow: ellipsis;
    }
    .kpi-val {
      font-size: 1.08rem;
      font-weight: 700;
      margin-top: 2px;
      font-variant-numeric: tabular-nums;
      white-space: nowrap;
      overflow: hidden;
      text-overflow: ellipsis;
    }
    .controls {
      display: flex;
      flex-wrap: wrap;
      gap: 6px;
      align-items: center;
    }
    button.btn, a.btn, select.sel, input.inp {
      font: inherit;
      font-size: 0.82rem;
      border-radius: 999px;
      border: 1px solid var(--maro-border);
      background: rgba(127, 127, 127, 0.1);
      color: var(--maro-text);
      padding: 6px 12px;
      cursor: pointer;
      transition: all 0.16s ease;
      text-decoration: none;
      display: inline-flex;
      align-items: center;
      justify-content: center;
    }
    select.sel, input.inp {
      border-radius: 10px;
      cursor: text;
      max-width: 100%;
    }
    select.sel { cursor: pointer; }
    button.btn:hover, a.btn:hover {
      border-color: var(--maro-accent-bright);
      background: rgba(144, 33, 138, 0.18);
    }
    button.btn.active {
      background: var(--maro-accent);
      border-color: var(--maro-accent-bright);
      color: #ffffff;
    }
    button.btn.danger {
      border-color: rgba(239, 68, 68, 0.5);
      color: #f87171;
    }
    button.btn.danger:hover {
      background: rgba(239, 68, 68, 0.22);
    }
    .chart-wrap {
      position: relative;
      width: 100%;
      height: 270px;
      margin: 8px 0 12px;
      background: rgba(127, 127, 127, 0.04);
      border: 1px solid var(--maro-border);
      border-radius: 14px;
      overflow: hidden;
    }
    .chart-wrap canvas {
      width: 100%;
      height: 100%;
      display: block;
      touch-action: pan-y;
    }
    .empty {
      text-align: center;
      padding: 28px 14px;
      color: var(--maro-muted);
      font-size: 0.92rem;
    }
    .drawer {
      margin-top: 12px;
      padding: 12px 14px;
      border-radius: 12px;
      background: rgba(144, 33, 138, 0.08);
      border: 1px solid rgba(197, 91, 197, 0.3);
    }
    a.link {
      color: var(--maro-accent-bright);
      text-decoration: none;
      font-weight: 600;
    }
    a.link:hover { text-decoration: underline; }
  `;

  // ---------------------------------------------------------------------------
  // Base Element with hass/WS Bootstrap Helpers
  // ---------------------------------------------------------------------------
  class MaroBaseCard extends HTMLElement {
    constructor() {
      super();
      this.attachShadow({ mode: "open" });
      this._config = {};
      this._hass = null;
      this._state = null;
      this._lastEntityStamp = null;
      this._loading = false;
    }

    setConfig(config) {
      this._config = { ...(config || {}) };
      if (this._hass && this._state) {
        this._render();
      }
    }

    set hass(hass) {
      const first = !this._hass;
      this._hass = hass;
      // Track latest shot or total shots entity changes to auto-refresh via WS
      const stamp = this._computeEntityStamp(hass);
      if (first || (stamp && stamp !== this._lastEntityStamp)) {
        this._lastEntityStamp = stamp;
        this._fetchBootstrap();
      } else {
        this._onHassUpdate();
      }
    }

    _computeEntityStamp(hass) {
      if (!hass || !hass.states) return "";
      const trackedTranslationKeys = new Set([
        "last_shot",
        "shots_total",
        "share_latest_shot",
        "mark_latest_shot_recipe",
        "inspected_shot",
        "machine_status",
        "active_brew_profile",
        "active_profile",
        "machine_power",
        "local_shots_total",
      ]);
      const entitiesMap = hass.entities;
      let keys;
      if (entitiesMap && typeof entitiesMap === "object" && Object.keys(entitiesMap).length > 0) {
        keys = Object.keys(hass.states).filter((id) => {
          const meta = entitiesMap[id];
          return (
            meta &&
            meta.platform === DOMAIN &&
            (!meta.translation_key || trackedTranslationKeys.has(meta.translation_key))
          );
        });
      } else {
        const trackedRe =
          /^(?:sensor|binary_sensor|switch|select)\.(?:[a-z0-9_]+_)?maro_model_1_(?:[a-z0-9]+_)?(?:last_shot|total_shots|share_latest_shot|mark_latest_shot_as_recipe|inspected_shot|machine_status|active_brew_profile|active_profile|power|local_shots_total)$/;
        keys = Object.keys(hass.states).filter((id) => trackedRe.test(id));
      }
      return keys.map((k) => `${k}:${hass.states[k]?.state}:${hass.states[k]?.last_updated}`).join("|");
    }

    _onHassUpdate() {
      // Subclasses may override to reflect Smart Plug state instantly
    }

    async _ws(type, payload = {}) {
      if (!this._hass) return null;
      const msg = { type: `${DOMAIN}/${type}`, ...payload };
      if (this._config.entry_id) msg.entry_id = this._config.entry_id;
      return this._hass.callWS(msg);
    }

    _canWrite() {
      return Boolean(this._state?.write_actions_enabled && this._hass?.user?.is_admin);
    }

    async _callService(service, data = {}) {
      if (!this._hass) return;
      const payload = { ...data };
      if (this._config.entry_id) payload.entry_id = this._config.entry_id;
      await this._hass.callService(DOMAIN, service, payload);
    }

    async _fetchBootstrap() {
      if (this._loading || !this._hass) return;
      this._loading = true;
      try {
        const res = await this._ws("get_state");
        if (res && res.ready) {
          this._state = res;
          await this._onStateLoaded();
        }
      } catch (err) {
        console.warn("[MARO Card] WS bootstrap error:", err);
      } finally {
        this._loading = false;
        this._render();
      }
    }

    async _onStateLoaded() {}

    _render() {}
  }

  // ===========================================================================
  // CARD 1: custom:maro-shot-card — 10 Hz Interactive Shotviewer & Comparator
  // ===========================================================================
  class MaroShotCard extends MaroBaseCard {
    static getConfigElement() {
      return document.createElement("maro-shot-card-editor");
    }

    static getStubConfig() {
      return {};
    }

    constructor() {
      super();
      this._shot = null;
      this._analytics = null;
      this._compareShot = null;
      this._compareId = "";
      this._profileTemplate = null;
      this._showShare = false;
      this._showStages = false;
      this._copied = false;
      this._series = {
        pressure: true,
        flow: true,
        targets: true,
        weight: true,
        resistance: false,
        stages: true,
      };
      this._hoverIdx = null;
      this._playing = false;
      this._playProgress = 1;
      this._rafId = null;
      this._boundSelectListener = (ev) => {
        const sid = ev?.detail?.shotId;
        if (sid) this._loadShotById(sid);
      };
    }

    connectedCallback() {
      window.addEventListener("maro-select-shot", this._boundSelectListener);
    }

    disconnectedCallback() {
      window.removeEventListener("maro-select-shot", this._boundSelectListener);
      this._stopPlayback();
    }

    getCardSize() {
      return 8;
    }

    getGridOptions() {
      return { columns: "full", min_columns: 6 };
    }

    async _onStateLoaded() {
      if (!this._shot && this._state?.latest_shot) {
        this._shot = this._state.latest_shot;
        this._analytics = this._state.latest_analytics;
      } else if (this._shot && this._state?.latest_shot) {
        // Keep currently viewed shot fresh if it is the latest shot
        if (this._shot.shotId === this._state.latest_shot.shotId) {
          this._shot = this._state.latest_shot;
          this._analytics = this._state.latest_analytics;
        }
      }
    }

    async _loadShotById(shotId, shared = false) {
      if (!shotId) return;
      this._stopPlayback();
      this._profileTemplate = null;
      try {
        const res = await this._ws("shot_detail", { shot_id: shotId, shared });
        if (res?.shot) {
          this._shot = res.shot;
          this._analytics = res.analytics;
          this._render();
        }
      } catch (err) {
        console.warn("[MARO ShotCard] Failed to load shot:", err);
      }
    }

    async _loadCompareShot(shotId) {
      this._compareId = shotId || "";
      if (!shotId) {
        this._compareShot = null;
        this._render();
        return;
      }
      try {
        const res = await this._ws("shot_detail", { shot_id: shotId });
        this._compareShot = res?.shot || null;
      } catch {
        this._compareShot = null;
      }
      this._render();
    }

    async _toggleShare() {
      if (!this._shot?.shotId) return;
      const next = !this._shot.shared;
      await this._callService("share_shot", { shot_id: this._shot.shotId, shared: next });
      this._shot = { ...this._shot, shared: next };
      this._showShare = next;
      this._render();
    }

    async _toggleRecipe() {
      if (!this._shot?.shotId) return;
      const next = !this._shot.markedAsRecipe;
      await this._callService("mark_as_recipe", {
        shot_id: this._shot.shotId,
        mark_as_recipe: next,
        auto_share: true,
      });
      this._shot = { ...this._shot, markedAsRecipe: next, shared: next ? true : this._shot.shared };
      this._render();
    }

    async _toggleStages() {
      this._showStages = !this._showStages;
      if (this._showStages && !this._profileTemplate && this._shot?.shotId) {
        try {
          const res = await this._ws("profile_template", { shot_id: this._shot.shotId });
          this._profileTemplate = res?.profile || null;
        } catch {
          this._profileTemplate = null;
        }
      }
      this._render();
    }

    _togglePlayback() {
      if (this._playing) {
        this._stopPlayback();
        this._render();
        return;
      }
      const times = this._shot?.time || [];
      if (times.length < 2) return;
      const totalMs = Math.max(2500, Math.min(12000, (times[times.length - 1] || 25) * 280));
      const startTs = performance.now();
      this._playing = true;
      this._playProgress = 0;
      const step = (now) => {
        if (!this._playing) return;
        this._playProgress = Math.min(1, (now - startTs) / totalMs);
        this._drawChart();
        if (this._playProgress < 1) {
          this._rafId = requestAnimationFrame(step);
        } else {
          this._playing = false;
          this._render();
        }
      };
      this._render();
      this._rafId = requestAnimationFrame(step);
    }

    _stopPlayback() {
      this._playing = false;
      this._playProgress = 1;
      if (this._rafId) {
        cancelAnimationFrame(this._rafId);
        this._rafId = null;
      }
    }

    _render() {
      const h = this._hass;
      const shot = this._shot;
      const ana = this._analytics;
      const recent = this._state?.recent_shots || [];
      const lang = getLang(h);

      if (!shot) {
        const emptyMsg =
          this._state && this._state.cloud_enabled === false
            ? t(h, "cloud_not_connected")
            : this._loading
            ? t(h, "loading")
            : t(h, "no_shots");
        this.shadowRoot.innerHTML = `<style>${BASE_STYLES}</style><ha-card><div class="empty">${esc(emptyMsg)}</div></ha-card>`;
        return;
      }

      const roaster = nestedName(shot.roaster);
      const coffee = nestedName(shot.coffee);
      const profile = nestedName(shot.profile);
      const title = `${roaster}${roaster && coffee ? " · " : ""}${coffee}` || shot.shotId;
      const uiMode = I18N[lang].mode[Number(shot.ui_mode) || 0] || "Explorer";
      const ratio = ana?.brew_ratio ?? (shot.dose > 0 ? shot.yield / shot.dose : null);
      const shareUrl = `${SHARE_BASE}/${shot.shotId}`;
      const gfLabel = ana?.grind_feedback_label;
      const gfScore = ana?.grind_feedback_score;
      const gfPct =
        gfScore != null ? Math.max(0, Math.min(100, ((gfScore - 0.6) / 0.8) * 100)) : null;

      const chLevel = ana?.channeling_level || "low";
      const chClass = chLevel === "low" ? "ok" : chLevel === "moderate" ? "warn" : "danger";
      const tmLevel = ana?.target_match;
      const tmClass = tmLevel === "close" ? "ok" : tmLevel === "slightly_off" ? "warn" : "danger";

      const shotOpts = recent
        .map((s) => {
          const sid = s.shotId;
          const lbl = `${nestedName(s.roaster)} ${nestedName(s.coffee)} (${s.date || sid})`.trim();
          return `<option value="${esc(sid)}" ${sid === shot.shotId ? "selected" : ""}>${esc(lbl)}</option>`;
        })
        .join("");

      const cmpOpts =
        `<option value="">${esc(t(h, "compare"))}: ${esc(t(h, "none"))}</option>` +
        recent
          .filter((s) => s.shotId !== shot.shotId)
          .map((s) => {
            const sid = s.shotId;
            const lbl = `${nestedName(s.roaster)} ${nestedName(s.coffee)} (${s.date || sid})`.trim();
            return `<option value="${esc(sid)}" ${sid === this._compareId ? "selected" : ""}>${esc(lbl)}</option>`;
          })
          .join("");

      const stagesHtml =
        this._showStages && this._profileTemplate
          ? `<div class="drawer">
              <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:8px;">
                <strong>${esc(t(h, "stages_btn"))} — ${esc(this._profileTemplate.name || profile)}</strong>
                <span class="badge gold">${esc(t(h, "template_code"))}: ${esc(String(shot.shotId).toUpperCase())}</span>
              </div>
              <div style="display:grid;gap:6px;">
                ${(this._profileTemplate.stages || [])
                  .map((st, i) => {
                    const ft = st.flow_target?.[0]?.[1];
                    const pt = st.pressure_target?.[0]?.[1];
                    const isPressure = pt != null && pt >= 0;
                    const targetTxt = isPressure
                      ? `${fmtNum(pt, 1)} bar`
                      : `${fmtNum(ft, 1)} ml/s`;
                    const exits = [];
                    if (st.exit_time?.[1] > 0) exits.push(`⏱ ${fmtNum(st.exit_time[1], 1)}s`);
                    if (st.exit_pressure?.[1] > 0) exits.push(`📈 ${fmtNum(st.exit_pressure[1], 1)} bar`);
                    if (st.exit_flow?.[1] > 0) exits.push(`💧 ${fmtNum(st.exit_flow[1], 1)} ml/s`);
                    if (st.exit_volume?.[1] > 0) exits.push(`⚖ ${fmtNum(st.exit_volume[1], 1)} ml`);
                    return `<div style="display:flex;justify-content:space-between;gap:8px;padding:6px 10px;border-radius:8px;background:rgba(127,127,127,0.08);font-size:0.83rem;">
                      <span><strong>Stage ${i + 1}</strong> · ${isPressure ? "Pressure" : "Flow"} → <strong>${esc(targetTxt)}</strong></span>
                      <span style="color:var(--maro-muted)">Exit: ${esc(exits.join(" · ") || "–")}</span>
                    </div>`;
                  })
                  .join("")}
              </div>
            </div>`
          : "";

      const shareHtml =
        this._showShare && shot.shared
          ? `<div class="drawer" style="display:flex;flex-wrap:wrap;gap:14px;align-items:center;">
              <div>${QR.toSvg(shareUrl, 128)}</div>
              <div style="flex:1;min-width:180px;">
                <div style="font-size:0.78rem;color:var(--maro-muted);margin-bottom:4px;">${esc(t(h, "qr_scan_hint"))}</div>
                <div style="font-size:0.95rem;font-weight:700;word-break:break-all;margin-bottom:8px;">
                  <a class="link" href="${esc(shareUrl)}" target="_blank" rel="noopener">${esc(shareUrl)}</a>
                </div>
                <div class="controls">
                  <button class="btn" id="btn-copy-url">${esc(this._copied ? t(h, "copied") : t(h, "copy"))}</button>
                  <span class="badge gold">${esc(t(h, "template_code"))}: ${esc(String(shot.shotId).toUpperCase())}</span>
                </div>
              </div>
            </div>`
          : "";

      this.shadowRoot.innerHTML = `
        <style>
          ${BASE_STYLES}
          .shot-selectors { display: flex; gap: 6px; flex-wrap: wrap; }
          .shot-selectors select { max-width: 260px; }
          .grind-bar-wrap {
            margin: 10px 0;
            padding: 10px 12px;
            border-radius: 12px;
            background: rgba(127, 127, 127, 0.06);
            border: 1px solid var(--maro-border);
          }
          .grind-bar {
            position: relative;
            height: 10px;
            border-radius: 999px;
            display: grid;
            grid-template-columns: 2fr 1fr 2fr 1fr 2fr;
            overflow: visible;
            margin: 8px 0 4px;
          }
          .grind-bar span:nth-child(1) { background: #ef4444; border-radius: 999px 0 0 999px; }
          .grind-bar span:nth-child(2) { background: #f59e0b; }
          .grind-bar span:nth-child(3) { background: #22c55e; }
          .grind-bar span:nth-child(4) { background: #f59e0b; }
          .grind-bar span:nth-child(5) { background: #ef4444; border-radius: 0 999px 999px 0; }
          .grind-needle {
            position: absolute;
            top: -4px;
            width: 6px;
            height: 18px;
            border-radius: 4px;
            background: #ffffff;
            box-shadow: 0 0 0 2px #90218A, 0 2px 6px rgba(0,0,0,0.45);
            transform: translateX(-50%);
          }
          .narration {
            font-size: 0.86rem;
            line-height: 1.45;
            color: var(--maro-text);
            margin-top: 8px;
          }
          .readout-bar {
            display: flex;
            flex-wrap: wrap;
            gap: 12px;
            font-size: 0.78rem;
            color: var(--maro-muted);
            font-variant-numeric: tabular-nums;
            min-height: 18px;
            margin-bottom: 6px;
          }
          .dot { display: inline-block; width: 8px; height: 8px; border-radius: 50%; margin-right: 4px; }
          .actions-bar {
            display: flex;
            flex-wrap: wrap;
            justify-content: space-between;
            gap: 8px;
            margin-top: 12px;
            padding-top: 12px;
            border-top: 1px solid var(--maro-border);
          }
        </style>
        <ha-card>
          <div class="header-row">
            <div>
              <div class="kicker">
                <span>MARO MODEL 1</span>
                <span class="badge">${esc(profile || "Shot")}</span>
                <span class="badge">${esc(uiMode)}</span>
                ${shot.markedAsRecipe ? `<span class="badge gold">★ ${esc(t(h, "recipe"))}</span>` : ""}
              </div>
              <h2 class="title">${esc(title)}</h2>
              <div class="subtitle">${esc(shot.date || "")} · ID: <strong>${esc(String(shot.shotId).toUpperCase())}</strong></div>
            </div>
            <div class="shot-selectors">
              <select class="sel" id="sel-shot" aria-label="Select shot">${shotOpts}</select>
              <select class="sel" id="sel-compare" aria-label="Compare shot">${cmpOpts}</select>
            </div>
          </div>

          <div class="kpi-grid">
            <div class="kpi"><div class="kpi-label">${esc(t(h, "dose"))}</div><div class="kpi-val">${fmtNum(shot.dose, 1)} g</div></div>
            <div class="kpi"><div class="kpi-label">${esc(t(h, "yield"))}</div><div class="kpi-val">${fmtNum(shot.yield, 1)} g</div></div>
            <div class="kpi"><div class="kpi-label">${esc(t(h, "ratio"))}</div><div class="kpi-val">${ratio ? `1:${fmtNum(ratio, 1)}` : "–"}</div></div>
            <div class="kpi"><div class="kpi-label">${esc(t(h, "duration"))}</div><div class="kpi-val">${fmtNum(shot.duration, 1)} s</div></div>
            <div class="kpi"><div class="kpi-label">${esc(t(h, "temp"))}</div><div class="kpi-val">${fmtNum(shot.brew_temp, 0)} °C</div></div>
            ${shot.grind_size != null ? `<div class="kpi"><div class="kpi-label">${esc(t(h, "grind"))}</div><div class="kpi-val">${fmtNum(shot.grind_size, 1)}</div></div>` : ""}
            ${ana?.peak_pressure_bar != null ? `<div class="kpi"><div class="kpi-label">${esc(t(h, "peak_pressure"))}</div><div class="kpi-val">${fmtNum(ana.peak_pressure_bar, 1)} bar</div></div>` : ""}
            ${ana?.first_drip_s != null ? `<div class="kpi"><div class="kpi-label">${esc(t(h, "first_drip"))}</div><div class="kpi-val">${fmtNum(ana.first_drip_s, 1)} s</div></div>` : ""}
          </div>

          <div class="controls" style="margin-bottom:8px;">
            <button class="btn ${this._series.pressure ? "active" : ""}" data-series="pressure">${esc(t(h, "pressure"))}</button>
            <button class="btn ${this._series.flow ? "active" : ""}" data-series="flow">${esc(t(h, "flow"))}</button>
            <button class="btn ${this._series.weight ? "active" : ""}" data-series="weight">${esc(
              (shot.weight || []).some((w) => w > 0.3) ? t(h, "scale") : t(h, "virtual_scale")
            )}</button>
            <button class="btn ${this._series.targets ? "active" : ""}" data-series="targets">${esc(t(h, "pressure_target"))}</button>
            <button class="btn ${this._series.resistance ? "active" : ""}" data-series="resistance">${esc(t(h, "puck_resistance"))}</button>
            <button class="btn ${this._series.stages ? "active" : ""}" data-series="stages">${esc(t(h, "stages"))}</button>
            <button class="btn" id="btn-play">${this._playing ? `⏸ ${esc(t(h, "pause"))}` : `▶ ${esc(t(h, "play"))}`}</button>
          </div>

          <div class="readout-bar" id="readout"></div>
          <div class="chart-wrap">
            <canvas id="shot-canvas"></canvas>
          </div>

          ${
            ana
              ? `<div class="grind-bar-wrap">
                  <div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:8px;">
                    <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap;">
                      <strong style="font-size:0.84rem;">${esc(t(h, "grind_feedback"))}:</strong>
                      ${
                        gfLabel
                          ? `<span class="badge ${gfLabel === "perfect" ? "ok" : gfLabel.startsWith("ok_") ? "warn" : "danger"}">${esc(
                              I18N[lang].gf[gfLabel] || gfLabel
                            )} (${fmtNum(gfScore, 2)})</span>`
                          : `<span class="subtitle">–</span>`
                      }
                    </div>
                    <div style="display:flex;gap:6px;flex-wrap:wrap;">
                      <span class="badge ${chClass}">${esc(t(h, "channeling"))}: ${ana.channeling_score}% (${esc(I18N[lang].ch[chLevel] || chLevel)})</span>
                      ${tmLevel ? `<span class="badge ${tmClass}">${esc(t(h, "target_match"))}: ${esc(I18N[lang].tm[tmLevel] || tmLevel)}</span>` : ""}
                    </div>
                  </div>
                  ${
                    gfPct != null
                      ? `<div class="grind-bar"><span></span><span></span><span></span><span></span><span></span><div class="grind-needle" style="left:${gfPct}%;"></div></div>`
                      : ""
                  }
                  <div class="narration">${esc(lang === "de" ? ana.summary_de : ana.summary_en)}</div>
                </div>`
              : ""
          }

          ${shareHtml}
          ${stagesHtml}

          <div class="actions-bar">
            <div class="controls">
              ${
                this._canWrite()
                  ? `<button class="btn ${shot.shared ? "active" : ""}" id="btn-share">${esc(shot.shared ? t(h, "unshare") : t(h, "share"))}</button>
                     <button class="btn ${shot.markedAsRecipe ? "active" : ""}" id="btn-recipe">★ ${esc(t(h, "recipe"))}</button>`
                  : ""
              }
              <button class="btn ${this._showStages ? "active" : ""}" id="btn-stages">${esc(t(h, "stages_btn"))}</button>
              ${shot.shared ? `<button class="btn" id="btn-qr">QR</button>` : ""}
            </div>
            <div class="controls">
              <button class="btn" id="btn-refresh">↻ ${esc(t(h, "refresh"))}</button>
            </div>
          </div>
        </ha-card>
      `;

      // Bind DOM events
      this.shadowRoot.getElementById("sel-shot")?.addEventListener("change", (e) => {
        this._loadShotById(e.target.value);
      });
      this.shadowRoot.getElementById("sel-compare")?.addEventListener("change", (e) => {
        this._loadCompareShot(e.target.value);
      });
      this.shadowRoot.querySelectorAll("[data-series]").forEach((btn) => {
        btn.addEventListener("click", () => {
          const k = btn.getAttribute("data-series");
          this._series[k] = !this._series[k];
          this._render();
        });
      });
      this.shadowRoot.getElementById("btn-play")?.addEventListener("click", () => this._togglePlayback());
      this.shadowRoot.getElementById("btn-share")?.addEventListener("click", () => this._toggleShare());
      this.shadowRoot.getElementById("btn-recipe")?.addEventListener("click", () => this._toggleRecipe());
      this.shadowRoot.getElementById("btn-stages")?.addEventListener("click", () => this._toggleStages());
      this.shadowRoot.getElementById("btn-qr")?.addEventListener("click", () => {
        this._showShare = !this._showShare;
        this._render();
      });
      this.shadowRoot.getElementById("btn-copy-url")?.addEventListener("click", async () => {
        try {
          await navigator.clipboard.writeText(shareUrl);
          this._copied = true;
          this._render();
          setTimeout(() => {
            this._copied = false;
            this._render();
          }, 1800);
        } catch {}
      });
      this.shadowRoot.getElementById("btn-refresh")?.addEventListener("click", () => this._fetchBootstrap());

      const canvas = this.shadowRoot.getElementById("shot-canvas");
      if (canvas) {
        const handlePointer = (clientX) => {
          const rect = canvas.getBoundingClientRect();
          const padL = 38, padR = 38;
          const rel = Math.max(0, Math.min(1, (clientX - rect.left - padL) / Math.max(1, rect.width - padL - padR)));
          const times = this._shot?.time || [];
          if (!times.length) return;
          this._hoverIdx = Math.min(times.length - 1, Math.round(rel * (times.length - 1)));
          this._drawChart();
        };
        canvas.addEventListener("mousemove", (e) => handlePointer(e.clientX));
        canvas.addEventListener("touchmove", (e) => {
          if (e.touches[0]) handlePointer(e.touches[0].clientX);
        }, { passive: true });
        canvas.addEventListener("mouseleave", () => {
          this._hoverIdx = null;
          this._drawChart();
        });
      }

      requestAnimationFrame(() => this._drawChart());
    }

    _drawChart() {
      const canvas = this.shadowRoot.getElementById("shot-canvas");
      const shot = this._shot;
      if (!canvas || !shot) return;
      const times = shot.time || [];
      const pressure = shot.pressure || [];
      const flow = shot.flow || [];
      if (times.length < 2) return;

      const dpr = window.devicePixelRatio || 1;
      const rect = canvas.getBoundingClientRect();
      if (rect.width < 10 || rect.height < 10) return;
      canvas.width = Math.round(rect.width * dpr);
      canvas.height = Math.round(rect.height * dpr);
      const ctx = canvas.getContext("2d");
      ctx.scale(dpr, dpr);

      const W = rect.width;
      const H = rect.height;
      const padL = 38, padR = 40, padT = 16, padB = 26;
      const plotW = W - padL - padR;
      const plotH = H - padT - padB;

      const cmp = this._compareShot;
      const maxT = Math.max(
        times[times.length - 1] || 30,
        cmp?.time?.length ? cmp.time[cmp.time.length - 1] : 0
      );
      const hasScale = (shot.weight || []).some((w) => w > 0.3);
      const cup = hasScale ? shot.weight : shot.volume || [];
      const cmpCup = cmp ? ((cmp.weight || []).some((w) => w > 0.3) ? cmp.weight : cmp.volume || []) : [];

      const rawPrimary =
        Math.max(
          10,
          ...pressure,
          ...flow,
          ...(shot.pressure_target || []),
          ...(cmp?.pressure || [])
        ) * 1.08;
      const primaryStep = Math.max(1, Math.ceil(rawPrimary / 4));
      const maxPrimary = primaryStep * 4;

      const rawCup = Math.max(40, ...cup, ...cmpCup) * 1.1;
      const cupStep = Math.max(5, Math.ceil(rawCup / 4 / 5) * 5);
      const maxCup = cupStep * 4;

      const xOf = (tVal) => padL + (tVal / Math.max(1, maxT)) * plotW;
      const y1Of = (v) => padT + plotH - (Math.max(0, v) / maxPrimary) * plotH;
      const y2Of = (v) => padT + plotH - (Math.max(0, v) / maxCup) * plotH;

      const maxVisibleIdx = Math.max(1, Math.floor((times.length - 1) * this._playProgress));

      // Stage background shading
      if (this._series.stages && Array.isArray(shot.stage_times) && shot.stage_times.length > 0) {
        const st = shot.stage_times.filter((v) => Number.isFinite(v));
        for (let i = 0; i < st.length; i++) {
          const t0 = st[i];
          const t1 = i + 1 < st.length ? st[i + 1] : times[times.length - 1];
          const x0 = xOf(t0);
          const x1 = xOf(t1);
          ctx.fillStyle = i % 2 === 0 ? "rgba(197, 91, 197, 0.06)" : "rgba(94, 163, 247, 0.06)";
          ctx.fillRect(x0, padT, Math.max(0, x1 - x0), plotH);
          if (i > 0) {
            ctx.strokeStyle = "rgba(197, 91, 197, 0.25)";
            ctx.setLineDash([3, 4]);
            ctx.beginPath();
            ctx.moveTo(x0, padT);
            ctx.lineTo(x0, padT + plotH);
            ctx.stroke();
            ctx.setLineDash([]);
          }
        }
      }

      // Grid lines & axes
      ctx.strokeStyle = "rgba(128, 128, 128, 0.16)";
      ctx.lineWidth = 1;
      ctx.font = "11px -apple-system, sans-serif";
      ctx.fillStyle = "rgba(168, 158, 176, 0.85)";
      for (let g = 0; g <= 4; g++) {
        const y = padT + (plotH * g) / 4;
        ctx.beginPath();
        ctx.moveTo(padL, y);
        ctx.lineTo(padL + plotW, y);
        ctx.stroke();
        const v1 = maxPrimary * (1 - g / 4);
        ctx.textAlign = "right";
        ctx.fillText(v1.toFixed(0), padL - 6, y + 4);
        const v2 = maxCup * (1 - g / 4);
        ctx.textAlign = "left";
        ctx.fillText(`${v2.toFixed(0)}g`, padL + plotW + 5, y + 4);
      }
      const tickStep = maxT > 50 ? 10 : 5;
      ctx.textAlign = "center";
      for (let sec = 0; sec <= maxT; sec += tickStep) {
        ctx.fillText(`${sec}s`, xOf(sec), H - 7);
      }

      const drawLine = (tArr, yArr, yFn, color, width = 2.5, dash = [], limitIdx = null) => {
        const end = limitIdx != null ? Math.min(limitIdx, tArr.length - 1, yArr.length - 1) : Math.min(tArr.length - 1, yArr.length - 1);
        if (end < 1) return;
        ctx.save();
        ctx.strokeStyle = color;
        ctx.lineWidth = width;
        ctx.lineJoin = "round";
        ctx.lineCap = "round";
        ctx.setLineDash(dash);
        ctx.beginPath();
        let started = false;
        for (let i = 0; i <= end; i++) {
          const v = yArr[i];
          if (!Number.isFinite(v) || v < 0) {
            started = false;
            continue;
          }
          const px = xOf(tArr[i]);
          const py = yFn(v);
          if (!started) {
            ctx.moveTo(px, py);
            started = true;
          } else {
            ctx.lineTo(px, py);
          }
        }
        ctx.stroke();
        ctx.restore();
      };

      // Comparison shot (subtle dashed lines)
      if (cmp && cmp.time?.length) {
        if (this._series.pressure && cmp.pressure) drawLine(cmp.time, cmp.pressure, y1Of, "rgba(197,91,197,0.42)", 2, [6, 4]);
        if (this._series.flow && cmp.flow) drawLine(cmp.time, cmp.flow, y1Of, "rgba(94,163,247,0.42)", 1.8, [4, 4]);
        if (this._series.weight && cmpCup.length) drawLine(cmp.time, cmpCup, y2Of, "rgba(255,196,82,0.42)", 2, [6, 4]);
      }

      // Targets
      if (this._series.targets) {
        if (shot.pressure_target?.length) drawLine(times, shot.pressure_target, y1Of, "rgba(239,195,239,0.65)", 1.6, [6, 4], maxVisibleIdx);
        if (shot.flow_target?.length) drawLine(times, shot.flow_target, y1Of, "rgba(147,197,253,0.55)", 1.4, [4, 4], maxVisibleIdx);
      }

      // Flow area + line
      if (this._series.flow && flow.length) {
        ctx.save();
        ctx.fillStyle = "rgba(94, 163, 247, 0.14)";
        ctx.beginPath();
        ctx.moveTo(xOf(times[0]), padT + plotH);
        for (let i = 0; i <= maxVisibleIdx; i++) {
          ctx.lineTo(xOf(times[i]), y1Of(flow[i] || 0));
        }
        ctx.lineTo(xOf(times[maxVisibleIdx]), padT + plotH);
        ctx.closePath();
        ctx.fill();
        ctx.restore();
        drawLine(times, flow, y1Of, "#5ea3f7", 2.2, [], maxVisibleIdx);
      }

      // Puck Resistance
      if (this._series.resistance && pressure.length && flow.length) {
        const resArr = pressure.map((p, i) => (p > 0.5 && (flow[i] || 0) > 0.25 ? Math.min(maxPrimary, p / flow[i]) : NaN));
        drawLine(times, resArr, y1Of, "#14b8a6", 1.8, [], maxVisibleIdx);
      }

      // Weight / Virtual Scale
      if (this._series.weight && cup.length) {
        drawLine(times, cup, y2Of, "#ffc452", 2.6, [], maxVisibleIdx);
      }

      // Pressure (Hero Magenta Curve)
      if (this._series.pressure && pressure.length) {
        drawLine(times, pressure, y1Of, "#c55bc5", 3, [], maxVisibleIdx);
      }

      // Hover or playback cursor
      const idx = this._playing ? maxVisibleIdx : this._hoverIdx;
      const readoutEl = this.shadowRoot.getElementById("readout");
      if (idx != null && idx < times.length) {
        const cx = xOf(times[idx]);
        ctx.strokeStyle = "rgba(255,255,255,0.45)";
        ctx.lineWidth = 1;
        ctx.beginPath();
        ctx.moveTo(cx, padT);
        ctx.lineTo(cx, padT + plotH);
        ctx.stroke();

        const pVal = pressure[idx];
        const fVal = flow[idx];
        const wVal = cup[idx];
        const rVal = pVal > 0.5 && fVal > 0.25 ? (pVal / fVal).toFixed(2) : "–";
        if (readoutEl) {
          readoutEl.innerHTML = `
            <span><strong>⏱ ${fmtNum(times[idx], 1)} s</strong></span>
            <span><i class="dot" style="background:#c55bc5"></i>${fmtNum(pVal, 2)} bar</span>
            <span><i class="dot" style="background:#5ea3f7"></i>${fmtNum(fVal, 2)} g/s</span>
            <span><i class="dot" style="background:#ffc452"></i>${fmtNum(wVal, 1)} ${hasScale ? "g" : "ml"}</span>
            ${this._series.resistance ? `<span><i class="dot" style="background:#14b8a6"></i>${rVal} Ω</span>` : ""}
          `;
        }
      } else if (readoutEl) {
        readoutEl.innerHTML = `
          <span><i class="dot" style="background:#c55bc5"></i>${esc(t(this._hass, "pressure"))}</span>
          <span><i class="dot" style="background:#5ea3f7"></i>${esc(t(this._hass, "flow"))}</span>
          <span><i class="dot" style="background:#ffc452"></i>${esc(hasScale ? t(this._hass, "scale") : t(this._hass, "virtual_scale"))}</span>
          ${cmp ? `<span class="badge">${esc(t(this._hass, "compare"))}: ${esc(nestedName(cmp.coffee) || cmp.shotId)}</span>` : ""}
        `;
      }
    }
  }

  // ===========================================================================
  // CARD 2: custom:maro-stats-card — 7/30/90d Consumption & Bean Rankings
  // ===========================================================================
  class MaroStatsCard extends MaroBaseCard {
    static getConfigElement() {
      return document.createElement("maro-stats-card-editor");
    }

    static getStubConfig() {
      return { default_days: 30 };
    }

    constructor() {
      super();
      this._days = 30;
      this._stats = null;
      this._expanded = { roasters: false, coffees: false, profiles: false };
    }

    setConfig(config) {
      const prevDays = this._days;
      this._config = { ...(config || {}) };
      const d = Number(this._config.default_days);
      if (d === 7 || d === 30 || d === 90) {
        this._days = d;
      }
      if (this._hass && this._state) {
        if (this._days !== prevDays) {
          this._loadRange(this._days);
        } else {
          this._render();
        }
      }
    }

    getCardSize() {
      return 7;
    }

    getGridOptions() {
      return { columns: "full", min_columns: 6 };
    }

    async _onStateLoaded() {
      if (this._state?.cloud_enabled === false) {
        this._stats = null;
        return;
      }
      if (this._days === 30 && this._state?.shot_stats) {
        this._stats = this._state.shot_stats;
      } else {
        await this._loadRange(this._days);
      }
    }

    async _loadRange(days) {
      this._days = days;
      try {
        const res = await this._ws("shot_stats", { days });
        if (res?.stats) this._stats = res.stats;
      } catch (err) {
        console.warn("[MARO StatsCard] Failed loading range:", err);
      }
      this._render();
    }

    _fillDaily(daily) {
      const byDate = new Map((daily || []).map((d) => [String(d.date).slice(0, 10), d]));
      const out = [];
      const today = new Date();
      for (let i = this._days - 1; i >= 0; i--) {
        const d = new Date(today.getFullYear(), today.getMonth(), today.getDate() - i);
        const yyyy = d.getFullYear();
        const mm = String(d.getMonth() + 1).padStart(2, "0");
        const dd = String(d.getDate()).padStart(2, "0");
        const iso = `${yyyy}-${mm}-${dd}`;
        const row = byDate.get(iso);
        out.push({
          date: iso,
          recordCount: Number(row?.recordCount || 0),
          totalDose: Number(row?.totalDose || 0),
          totalOutput: Number(row?.totalOutput || 0),
        });
      }
      return out;
    }

    _renderRanking(title, items, key, showDose = false) {
      const sorted = [...(items || [])].sort((a, b) => (b.usageCount || 0) - (a.usageCount || 0));
      if (!sorted.length) return "";
      const maxCnt = Math.max(1, sorted[0].usageCount || 1);
      const shown = this._expanded[key] ? sorted : sorted.slice(0, 5);
      return `
        <div class="rank-box">
          <div class="rank-title">${esc(title)}</div>
          ${shown
            .map((it) => {
              const cnt = Number(it.usageCount || 0);
              const pct = Math.round((cnt / maxCnt) * 100);
              const detail =
                showDose && it.totalDose != null
                  ? `${fmtNum(it.totalDose, 0)}g · ${cnt}× (Ø ${fmtNum(it.totalDose / Math.max(1, cnt), 1)}g)`
                  : `${cnt}×`;
              return `<div class="rank-row">
                <div class="rank-head"><span>${esc(it._id)}</span><span class="rank-meta">${esc(detail)}</span></div>
                <div class="rank-bar"><div style="width:${pct}%"></div></div>
              </div>`;
            })
            .join("")}
          ${
            sorted.length > 5
              ? `<button class="btn" style="margin-top:6px;padding:3px 10px;font-size:0.74rem;" data-expand="${key}">${
                  this._expanded[key] ? "▲" : `▼ +${sorted.length - 5}`
                }</button>`
              : ""
          }
        </div>
      `;
    }

    _render() {
      const h = this._hass;
      const stats = this._stats || this._state?.shot_stats;
      if (this._state && this._state.cloud_enabled === false) {
        this.shadowRoot.innerHTML = `<style>${BASE_STYLES}</style><ha-card><div class="empty">${esc(t(h, "cloud_not_connected"))}</div></ha-card>`;
        return;
      }
      if (!stats || !stats.daily) {
        this.shadowRoot.innerHTML = `<style>${BASE_STYLES}</style><ha-card><div class="empty">${esc(t(h, "loading"))}</div></ha-card>`;
        return;
      }

      const daily = this._fillDaily(stats.daily);
      const totalShots = daily.reduce((a, b) => a + b.recordCount, 0);
      const totalDose = daily.reduce((a, b) => a + b.totalDose, 0);
      const totalOut = daily.reduce((a, b) => a + b.totalOutput, 0);
      const avgDay = totalShots / Math.max(1, this._days);
      const bucket = Array.isArray(stats.coffee) && stats.coffee[0] ? stats.coffee[0] : {};

      this.shadowRoot.innerHTML = `
        <style>
          ${BASE_STYLES}
          .rank-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(210px, 1fr)); gap: 12px; margin-top: 12px; }
          .rank-box { background: rgba(127,127,127,0.06); border: 1px solid var(--maro-border); border-radius: 12px; padding: 12px; }
          .rank-title { font-size: 0.76rem; font-weight: 700; text-transform: uppercase; letter-spacing: 0.08em; color: var(--maro-accent-bright); margin-bottom: 8px; }
          .rank-row { margin-bottom: 7px; }
          .rank-head { display: flex; justify-content: space-between; gap: 8px; font-size: 0.83rem; margin-bottom: 3px; }
          .rank-meta { color: var(--maro-muted); font-variant-numeric: tabular-nums; white-space: nowrap; }
          .rank-bar { height: 5px; border-radius: 999px; background: rgba(127,127,127,0.18); overflow: hidden; }
          .rank-bar > div { height: 100%; background: linear-gradient(90deg, #90218A, #ffc452); border-radius: 999px; }
        </style>
        <ha-card>
          <div class="header-row">
            <div>
              <div class="kicker">MARO ANALYTICS</div>
              <h2 class="title">${esc(this._config.title || `${t(h, "shots")} & ${t(h, "coffee_used")} (${this._days}d)`)}</h2>
            </div>
            <div class="controls">
              ${[7, 30, 90]
                .map(
                  (d) =>
                    `<button class="btn ${this._days === d ? "active" : ""}" data-days="${d}">${d}d</button>`
                )
                .join("")}
            </div>
          </div>

          <div class="kpi-grid">
            <div class="kpi"><div class="kpi-label">${esc(t(h, "shots"))}</div><div class="kpi-val">${totalShots}</div></div>
            <div class="kpi"><div class="kpi-label">${esc(t(h, "coffee_used"))}</div><div class="kpi-val">${totalDose >= 1000 ? `${fmtNum(totalDose / 1000, 2)} kg` : `${fmtNum(totalDose, 0)} g`}</div></div>
            <div class="kpi"><div class="kpi-label">${esc(t(h, "output_yield"))}</div><div class="kpi-val">${totalOut >= 1000 ? `${fmtNum(totalOut / 1000, 2)} L` : `${fmtNum(totalOut, 0)} ml`}</div></div>
            <div class="kpi"><div class="kpi-label">${esc(t(h, "avg_day"))}</div><div class="kpi-val">${fmtNum(avgDay, 1)}</div></div>
          </div>

          <div class="chart-wrap" style="height:200px;">
            <canvas id="stats-canvas"></canvas>
          </div>

          <div class="rank-grid">
            ${this._renderRanking(t(h, "top_roasters"), bucket.roasterCounts, "roasters", false)}
            ${this._renderRanking(t(h, "top_coffees"), bucket.coffeeCounts, "coffees", true)}
            ${this._renderRanking(t(h, "top_profiles"), bucket.profileCounts, "profiles", false)}
          </div>
        </ha-card>
      `;

      this.shadowRoot.querySelectorAll("[data-days]").forEach((btn) => {
        btn.addEventListener("click", () => this._loadRange(Number(btn.getAttribute("data-days"))));
      });
      this.shadowRoot.querySelectorAll("[data-expand]").forEach((btn) => {
        btn.addEventListener("click", () => {
          const k = btn.getAttribute("data-expand");
          this._expanded[k] = !this._expanded[k];
          this._render();
        });
      });

      requestAnimationFrame(() => this._drawBars(daily));
    }

    _drawBars(daily) {
      const canvas = this.shadowRoot.getElementById("stats-canvas");
      if (!canvas || !daily.length) return;
      const dpr = window.devicePixelRatio || 1;
      const rect = canvas.getBoundingClientRect();
      if (rect.width < 10) return;
      canvas.width = Math.round(rect.width * dpr);
      canvas.height = Math.round(rect.height * dpr);
      const ctx = canvas.getContext("2d");
      ctx.scale(dpr, dpr);

      const W = rect.width, H = rect.height;
      const padL = 32, padR = 14, padT = 14, padB = 24;
      const plotW = W - padL - padR;
      const plotH = H - padT - padB;
      const rawMax = Math.max(4, ...daily.map((d) => d.recordCount));
      const yStep = Math.max(1, Math.ceil(rawMax / 4));
      const maxShots = yStep * 4;

      ctx.strokeStyle = "rgba(128,128,128,0.16)";
      ctx.font = "11px -apple-system, sans-serif";
      ctx.fillStyle = "rgba(168,158,176,0.85)";
      for (let g = 0; g <= 4; g++) {
        const val = maxShots - g * yStep;
        const y = padT + (plotH * g) / 4;
        ctx.beginPath();
        ctx.moveTo(padL, y);
        ctx.lineTo(padL + plotW, y);
        ctx.stroke();
        ctx.textAlign = "right";
        ctx.fillText(String(val), padL - 6, y + 4);
      }

      const step = plotW / daily.length;
      const barW = Math.max(3, Math.min(20, step * 0.68));
      const labelEvery = Math.max(1, Math.ceil(daily.length / 8));
      let lastLabelX = -Infinity;

      daily.forEach((d, i) => {
        const cx = padL + i * step + step / 2;
        const hBar = (d.recordCount / maxShots) * plotH;
        if (hBar > 0) {
          const grad = ctx.createLinearGradient(0, padT + plotH - hBar, 0, padT + plotH);
          grad.addColorStop(0, "#d46cd4");
          grad.addColorStop(1, "#90218A");
          ctx.fillStyle = grad;
          const x = cx - barW / 2;
          const y = padT + plotH - hBar;
          ctx.beginPath();
          ctx.roundRect ? ctx.roundRect(x, y, barW, hBar, [4, 4, 0, 0]) : ctx.rect(x, y, barW, hBar);
          ctx.fill();
        }
        const isLast = i === daily.length - 1;
        const wantLabel = i % labelEvery === 0 || (isLast && cx - lastLabelX >= 42);
        if (wantLabel && (cx - lastLabelX >= 42 || i === 0)) {
          ctx.fillStyle = "rgba(168,158,176,0.85)";
          ctx.textAlign = "center";
          ctx.fillText(`${d.date.slice(8, 10)}.${d.date.slice(5, 7)}`, cx, H - 6);
          lastLabelX = cx;
        }
      });
    }
  }

  // ===========================================================================
  // CARD 3: custom:maro-maintenance-card — Machine Cockpit (Local Control + Maintenance)
  // ===========================================================================
  class MaroMaintenanceCard extends MaroBaseCard {
    static getConfigElement() {
      return document.createElement("maro-maintenance-card-editor");
    }

    static getStubConfig() {
      return {};
    }

    constructor() {
      super();
      this._localError = "";
      this._localBusy = false;
      this._lastPlugStamp = "";
    }

    getCardSize() {
      return 5;
    }

    getGridOptions() {
      return { columns: "full", min_columns: 6 };
    }

    _computePlugStamp() {
      const h = this._hass;
      const swEntity = this._config.power_switch || this._state?.smart_plug?.switch_entity;
      const pwEntity = this._config.power_sensor || this._state?.smart_plug?.power_entity;
      const sw = swEntity ? h?.states?.[swEntity]?.state ?? "" : "";
      const pw = pwEntity ? h?.states?.[pwEntity]?.state ?? "" : "";
      return `${swEntity || ""}:${sw}|${pwEntity || ""}:${pw}`;
    }

    _onHassUpdate() {
      if (!this._state) return;
      const plugStamp = this._computePlugStamp();
      if (plugStamp !== this._lastPlugStamp) {
        this._lastPlugStamp = plugStamp;
        this._render();
      }
    }

    _statusBadgeClass(local) {
      if (!local || !local.status || local.status === "offline") return "";
      if (!local.available) return "danger";
      const s = local.status;
      if (s === "idle" || s === "preheated") return "ok";
      if (s === "water_empty" || s === "panic") return "danger";
      if (s === "brewing" || s === "steaming" || s === "hotwater" || s === "cleaning") return "gold";
      if (s === "preheating" || s === "circulating" || s === "flushing" || s === "cooling" || s === "water_full" || s === "starting") return "warn";
      return "";
    }

    async _runLocalService(service, data = {}) {
      if (this._localBusy) return;
      this._localBusy = true;
      this._localError = "";
      this._render();
      try {
        await this._callService(service, data);
        await this._fetchBootstrap();
      } catch (err) {
        this._localError = err?.message || String(err);
      } finally {
        this._localBusy = false;
        this._render();
      }
    }

    _ringSvg(value, max, label) {
      const pct = Math.min(1, Math.max(0, value / Math.max(1, max)));
      const r = 34;
      const circ = 2 * Math.PI * r;
      const offset = circ * (1 - pct);
      const color = pct >= 1 ? "#ef4444" : pct >= 0.75 ? "#f59e0b" : "#22c55e";
      return `
        <div class="ring-card">
          <svg width="86" height="86" viewBox="0 0 86 86">
            <circle cx="43" cy="43" r="${r}" fill="none" stroke="rgba(128,128,128,0.18)" stroke-width="7"/>
            <circle cx="43" cy="43" r="${r}" fill="none" stroke="${color}" stroke-width="7"
              stroke-dasharray="${circ.toFixed(1)}" stroke-dashoffset="${offset.toFixed(1)}"
              stroke-linecap="round" transform="rotate(-90 43 43)"/>
            <text x="43" y="42" text-anchor="middle" fill="currentColor" font-size="15" font-weight="700">${value}</text>
            <text x="43" y="56" text-anchor="middle" fill="var(--maro-muted)" font-size="10">/ ${max}</text>
          </svg>
          <div class="ring-label">${esc(label)}</div>
        </div>
      `;
    }

    _render() {
      this._lastPlugStamp = this._computePlugStamp();
      const h = this._hass;
      const lang = getLang(h);
      const machines = this._state?.machines || [];
      const local = this._state?.local || null;
      const hasLocal = Boolean(this._state?.local_enabled && local);
      const m = machines.length ? machines[0] : null;

      if (!m && !hasLocal) {
        this.shadowRoot.innerHTML = `<style>${BASE_STYLES}</style><ha-card><div class="empty">${esc(t(h, "loading"))}</div></ha-card>`;
        return;
      }

      const swEntity = this._config.power_switch || this._state?.smart_plug?.switch_entity;
      const pwEntity = this._config.power_sensor || this._state?.smart_plug?.power_entity;
      const swState = swEntity && h?.states?.[swEntity];
      const pwState = pwEntity && h?.states?.[pwEntity];
      const isOn = swState?.state === "on";
      const watts = pwState && Number.isFinite(Number(pwState.state))
        ? `${fmtNum(pwState.state, 0)} ${pwState.attributes?.unit_of_measurement || "W"}`
        : null;

      const smartPlugHtml =
        swState || pwState
          ? `<div class="plug-bar">
              ${
                swState
                  ? `<button class="btn ${isOn ? "active" : ""}" id="btn-plug">⏻ ${esc(
                      isOn ? t(h, "power_on") : t(h, "power_off")
                    )}</button>`
                  : ""
              }
              ${watts ? `<span class="badge gold">⚡ ${esc(watts)}</span>` : ""}
            </div>`
          : "";

      const statusLabel = hasLocal
        ? local.available && local.status
          ? I18N[lang]?.status_map?.[local.status] || local.status
          : t(h, "local_offline")
        : "";
      const statusBadgeClass = hasLocal ? this._statusBadgeClass(local) : "";

      const localControlHtml = hasLocal
        ? `<div class="local-panel">
            <div class="local-top">
              <div class="controls">
                <button class="btn ${local.is_awake ? "active" : ""}" id="btn-preheat" ${
                  this._localBusy || !local.available ? "disabled" : ""
                }>🔥 ${esc(t(h, "preheat"))}</button>
                <button class="btn ${local.available && !local.is_awake ? "active" : ""}" id="btn-sleep" ${
                  this._localBusy || !local.available ? "disabled" : ""
                }>🌙 ${esc(t(h, "sleep"))}</button>
              </div>
              ${
                local.active_profile
                  ? `<span class="badge">${esc(String(local.active_profile.mode || "").toUpperCase())}</span>`
                  : ""
              }
            </div>
            ${
              local.profiles && local.profiles.length
                ? `<div class="profile-row">
                    <label class="kpi-label" for="sel-local-profile">${esc(t(h, "active_profile"))}</label>
                    <select class="sel" id="sel-local-profile" style="width:100%;" ${
                      this._localBusy || !local.available ? "disabled" : ""
                    }>
                      ${local.profiles
                        .map(
                          (p) =>
                            `<option value="${esc(p.id)}" ${
                              p.id === local.active_profile_id ? "selected" : ""
                            }>${esc(p.label || `${p.roaster} · ${p.coffee} — ${p.name}`)}</option>`
                        )
                        .join("")}
                    </select>
                  </div>`
                : ""
            }
            ${this._localError ? `<div class="local-err">${esc(this._localError)}</div>` : ""}
          </div>`
        : "";

      const kickerDetail = m
        ? `#${String(m.machine_id).slice(-4)}`
        : local?.host
        ? `${t(h, "local_api")} · ${local.host}`
        : "";

      const maintenanceHtml = m
        ? `<div class="rings">
            ${this._ringSvg(m.shots_since_backflush, m.backflush_threshold, t(h, "backflush"))}
            ${this._ringSvg(m.shots_since_descale, m.descale_threshold, t(h, "descale"))}
          </div>
          <div class="kpi-grid">
            <div class="kpi"><div class="kpi-label">${esc(t(h, "shots"))}</div><div class="kpi-val">${m.shots_total}</div></div>
            <div class="kpi"><div class="kpi-label">${esc(t(h, "water_total"))}</div><div class="kpi-val">${fmtNum(m.water_used_l, 2)} L</div></div>
            ${m.water_since_descale_l != null ? `<div class="kpi"><div class="kpi-label">${esc(t(h, "water_descale"))}</div><div class="kpi-val">${fmtNum(m.water_since_descale_l, 2)} L</div></div>` : ""}
            <div class="kpi"><div class="kpi-label">${esc(t(h, "energy_total"))}</div><div class="kpi-val">${fmtNum(m.energy_kwh, 2)} kWh</div></div>
            <div class="kpi"><div class="kpi-label">${esc(t(h, "on_time"))}</div><div class="kpi-val">${esc(fmtDurationHuman(m.on_time_seconds))}</div></div>
          </div>`
        : "";

      this.shadowRoot.innerHTML = `
        <style>
          ${BASE_STYLES}
          .rings { display: grid; grid-template-columns: repeat(2, minmax(120px, 1fr)); gap: 12px; margin-bottom: 14px; }
          .ring-card {
            display: flex; flex-direction: column; align-items: center;
            padding: 12px; border-radius: 14px;
            background: rgba(127,127,127,0.06); border: 1px solid var(--maro-border);
          }
          .ring-label { font-size: 0.78rem; font-weight: 700; text-transform: uppercase; letter-spacing: 0.06em; color: var(--maro-muted); margin-top: 4px; }
          .plug-bar {
            display: flex; justify-content: space-between; align-items: center; gap: 10px;
            padding: 10px 12px; margin-bottom: 14px; border-radius: 12px;
            background: rgba(144, 33, 138, 0.1); border: 1px solid rgba(197, 91, 197, 0.28);
          }
          .local-panel {
            display: grid; gap: 10px;
            padding: 12px; margin-bottom: 14px; border-radius: 12px;
            background: rgba(127, 127, 127, 0.06); border: 1px solid var(--maro-border);
          }
          .local-top {
            display: flex; justify-content: space-between; align-items: center; gap: 8px; flex-wrap: wrap;
          }
          .profile-row { display: grid; gap: 5px; }
          .local-err { font-size: 0.78rem; color: #f87171; }
        </style>
        <ha-card>
          <div class="header-row">
            <div>
              <div class="kicker">MARO MODEL 1${kickerDetail ? ` · ${esc(kickerDetail)}` : ""}</div>
              <h2 class="title">${esc(this._config.title || t(h, "cockpit_title"))}</h2>
            </div>
            <div class="controls">
              ${hasLocal ? `<span class="badge ${statusBadgeClass}">● ${esc(statusLabel)}</span>` : ""}
              ${
                m
                  ? `<span class="badge ${m.update_available ? "warn" : "ok"}">v${esc(m.version || "?")} · ${esc(
                      m.update_available ? `${t(h, "firmware_update")} ${m.latest_changelog_version}` : t(h, "firmware_ok")
                    )}</span>`
                  : ""
              }
              <button class="btn" id="btn-sync">↻</button>
            </div>
          </div>

          ${localControlHtml}
          ${smartPlugHtml}
          ${maintenanceHtml}
        </ha-card>
      `;

      this.shadowRoot.getElementById("btn-preheat")?.addEventListener("click", () => {
        this._runLocalService("preheat");
      });
      this.shadowRoot.getElementById("btn-sleep")?.addEventListener("click", () => {
        this._runLocalService("sleep");
      });
      this.shadowRoot.getElementById("sel-local-profile")?.addEventListener("change", (e) => {
        const pid = e.target.value;
        if (pid) this._runLocalService("select_profile", { profile_id: pid });
      });
      this.shadowRoot.getElementById("btn-plug")?.addEventListener("click", () => {
        if (!swEntity) return;
        const dom = swEntity.split(".")[0];
        this._hass.callService(dom, "toggle", { entity_id: swEntity });
      });
      this.shadowRoot.getElementById("btn-sync")?.addEventListener("click", () => this._fetchBootstrap());
    }
  }

  // ===========================================================================
  // CARD 4: custom:maro-explore-card — Library, Profile Search & Roasters
  // ===========================================================================
  class MaroExploreCard extends MaroBaseCard {
    static getConfigElement() {
      return document.createElement("maro-explore-card-editor");
    }

    static getStubConfig() {
      return { default_tab: "library" };
    }

    constructor() {
      super();
      this._tab = "library";
      this._shotSearch = "";
      this._shotPage = 1;
      this._shotsData = null;
      this._profQuery = "MARO";
      this._profRecipesOnly = true;
      this._profCurated = true;
      this._profResults = null;
      this._coffees = [];
      this._qrCodeFor = null;
      this._showAddCoffee = false;
      this._coffeeSavedMsg = false;
    }

    setConfig(config) {
      const prevTab = this._tab;
      this._config = { ...(config || {}) };
      const tab = this._config.default_tab;
      if (tab === "library" || tab === "profiles" || tab === "roasters") {
        this._tab = tab;
      }
      if (this._hass && this._state) {
        if (this._tab !== prevTab) {
          if (this._tab === "roasters" && !this._coffees.length) {
            this._loadCoffees();
            return;
          }
          if (this._tab === "profiles" && !this._profResults) {
            this._searchProfiles();
            return;
          }
        }
        this._render();
      }
    }

    getCardSize() {
      return 8;
    }

    getGridOptions() {
      return { columns: "full", min_columns: 6 };
    }

    async _onStateLoaded() {
      if (!this._shotsData && this._state?.recent_shots) {
        const total = this._state.total_shots_library || this._state.recent_shots.length;
        this._shotsData = {
          shots: this._state.recent_shots.slice(0, 10),
          page: 1,
          totalCount: total,
          totalPages: Math.max(1, Math.ceil(total / 10)),
        };
      }
      if (this._state?.cloud_enabled !== false) {
        if (this._tab === "roasters" && !this._coffees.length) {
          await this._loadCoffees();
        } else if (this._tab === "profiles" && !this._profResults) {
          await this._searchProfiles();
        }
      }
    }

    async _loadShots(page = 1) {
      this._shotPage = page;
      try {
        this._shotsData = await this._ws("shots_list", {
          page,
          page_size: 10,
          search: this._shotSearch,
        });
      } catch {}
      this._render();
    }

    async _searchProfiles() {
      if (!this._profQuery.trim()) return;
      try {
        this._profResults = await this._ws("search_profiles", {
          query: this._profQuery.trim(),
          recipes_only: this._profRecipesOnly,
          curated: this._profCurated,
          page: 1,
          page_size: 10,
        });
      } catch {}
      this._render();
    }

    async _loadCoffees() {
      try {
        const res = await this._ws("coffees");
        this._coffees = res?.coffees || [];
      } catch {}
      this._render();
    }

    async _submitCoffee(ev) {
      ev.preventDefault();
      const form = ev.target;
      const fd = new FormData(form);
      const name = String(fd.get("name") || "").trim();
      if (!name) return;
      const payload = { name };
      for (const f of ["roaster", "origin", "description", "url"]) {
        const v = String(fd.get(f) || "").trim();
        if (v) payload[f] = v;
      }
      await this._callService("create_coffee", payload);
      this._coffeeSavedMsg = true;
      this._showAddCoffee = false;
      await this._loadCoffees();
      setTimeout(() => {
        this._coffeeSavedMsg = false;
        this._render();
      }, 2500);
    }

    _render() {
      const h = this._hass;

      if (this._state && this._state.cloud_enabled === false) {
        this.shadowRoot.innerHTML = `<style>${BASE_STYLES}</style><ha-card><div class="empty">${esc(t(h, "cloud_not_connected"))}</div></ha-card>`;
        return;
      }

      let body = "";
      if (this._tab === "library") {
        const shots = this._shotsData?.shots || this._state?.recent_shots || [];
        const totalPages = this._shotsData?.totalPages || 1;
        body = `
          <div class="controls" style="margin-bottom:10px;">
            <input class="inp" id="inp-shot-search" value="${esc(this._shotSearch)}" placeholder="${esc(t(h, "search_shots_ph"))}" style="flex:1;min-width:160px;"/>
            <button class="btn active" id="btn-shot-search">${esc(t(h, "search_btn"))}</button>
          </div>
          <div class="list">
            ${
              shots.length
                ? shots
                    .map((s) => {
                      const ratio = s.dose > 0 ? `1:${fmtNum(s.yield / s.dose, 1)}` : "";
                      return `<div class="list-row" data-open-shot="${esc(s.shotId)}">
                        <div>
                          <div style="font-weight:700;">${esc(nestedName(s.roaster))} · ${esc(nestedName(s.coffee))}</div>
                          <div class="subtitle">${esc(nestedName(s.profile))} · ${esc(s.date || "")}</div>
                        </div>
                        <div style="text-align:right;font-variant-numeric:tabular-nums;">
                          <div style="font-weight:700;">${fmtNum(s.dose, 1)}g → ${fmtNum(s.yield, 1)}g <span style="color:var(--maro-accent-bright)">${esc(ratio)}</span></div>
                          <div class="subtitle">${fmtNum(s.duration, 1)}s · ${fmtNum(s.brew_temp, 0)}°C ${s.shared ? "· 🔗" : ""} ${s.markedAsRecipe ? "· ★" : ""}</div>
                        </div>
                      </div>`;
                    })
                    .join("")
                : `<div class="empty">${esc(t(h, "no_shots"))}</div>`
            }
          </div>
          ${
            totalPages > 1
              ? `<div class="controls" style="justify-content:center;margin-top:10px;">
                  <button class="btn" id="btn-prev" ${this._shotPage <= 1 ? "disabled" : ""}>←</button>
                  <span class="subtitle">${this._shotPage} / ${totalPages}</span>
                  <button class="btn" id="btn-next" ${this._shotPage >= totalPages ? "disabled" : ""}>→</button>
                </div>`
              : ""
          }
        `;
      } else if (this._tab === "profiles") {
        const items = this._profResults?.shots || [];
        body = `
          <div class="controls" style="margin-bottom:10px;">
            <input class="inp" id="inp-prof-q" value="${esc(this._profQuery)}" placeholder="${esc(t(h, "search_profiles_ph"))}" style="flex:1;min-width:160px;"/>
            <label style="font-size:0.8rem;display:flex;align-items:center;gap:4px;"><input type="checkbox" id="chk-recipes" ${this._profRecipesOnly ? "checked" : ""}/> ${esc(t(h, "recipes_only"))}</label>
            <label style="font-size:0.8rem;display:flex;align-items:center;gap:4px;"><input type="checkbox" id="chk-curated" ${this._profCurated ? "checked" : ""}/> ${esc(t(h, "curated_only"))}</label>
            <button class="btn active" id="btn-prof-search">${esc(t(h, "search_btn"))}</button>
          </div>
          <div class="list">
            ${items
              .map((p) => {
                const url = `${SHARE_BASE}/${p.shotId}`;
                const showQr = this._qrCodeFor === p.shotId;
                return `<div class="list-row" style="flex-direction:column;align-items:stretch;">
                  <div style="display:flex;justify-content:space-between;gap:8px;align-items:center;">
                    <div>
                      <div style="font-weight:700;">${esc(nestedName(p.roaster))} · ${esc(nestedName(p.coffee))}</div>
                      <div class="subtitle">${esc(nestedName(p.profile))} · ${fmtNum(p.dose, 1)}g → ${fmtNum(p.yield, 1)}g · ${fmtNum(p.brew_temp, 0)}°C · ${fmtNum(p.duration, 0)}s</div>
                    </div>
                    <div class="controls">
                      <span class="badge gold">${esc(String(p.shotId).toUpperCase())}</span>
                      <button class="btn" data-qr="${esc(p.shotId)}">QR</button>
                      <a class="btn" href="${esc(url)}" target="_blank" rel="noopener" style="text-decoration:none;">↗</a>
                    </div>
                  </div>
                  ${showQr ? `<div style="margin-top:10px;display:flex;align-items:center;gap:12px;">${QR.toSvg(url, 116)}<div class="subtitle">${esc(url)}</div></div>` : ""}
                </div>`;
              })
              .join("")}
          </div>
        `;
      } else {
        const canWrite = this._canWrite();
        body = `
          <div class="controls" style="justify-content:space-between;margin-bottom:10px;">
            <span class="subtitle">${this._coffees.length} ${esc(t(h, "coffees_label"))}</span>
            <div class="controls">
              ${this._coffeeSavedMsg ? `<span class="badge ok">${esc(t(h, "saved"))}</span>` : ""}
              ${canWrite ? `<button class="btn active" id="btn-add-coffee">${esc(t(h, "add_coffee"))}</button>` : ""}
            </div>
          </div>
          ${
            canWrite && this._showAddCoffee
              ? `<form class="drawer" id="form-coffee" style="display:grid;gap:8px;margin-bottom:12px;">
                  <input class="inp" name="name" required placeholder="${esc(t(h, "coffee_name"))} *"/>
                  <input class="inp" name="roaster" placeholder="${esc(t(h, "roaster_name"))}"/>
                  <input class="inp" name="origin" placeholder="${esc(t(h, "origin"))}"/>
                  <input class="inp" name="description" placeholder="${esc(t(h, "description"))}"/>
                  <input class="inp" name="url" type="url" placeholder="${esc(t(h, "coffee_url"))}"/>
                  <button class="btn active" type="submit">${esc(t(h, "save_coffee"))}</button>
                </form>`
              : ""
          }
          <div class="list">
            ${this._coffees
              .map((c) => {
                const rName = nestedName(c.roaster);
                const codes = (c.shotcodes || [])
                  .map(
                    (sc) =>
                      `<button class="btn" style="padding:3px 9px;font-size:0.75rem;" data-qr="${esc(sc.code)}">${esc(sc.name)} (${esc(String(sc.code).toUpperCase())})</button>`
                  )
                  .join("");
                const qrMatch = (c.shotcodes || []).find((sc) => sc.code === this._qrCodeFor);
                return `<div class="list-row" style="flex-direction:column;align-items:stretch;">
                  <div style="display:flex;justify-content:space-between;gap:8px;align-items:flex-start;">
                    <div>
                      <div style="font-weight:700;">${esc(c.name)} <span class="badge">${esc(rName)}</span></div>
                      ${c.origin ? `<div class="subtitle">${esc(c.origin)}</div>` : ""}
                      ${c.description ? `<div class="subtitle" style="margin-top:3px;">${esc(c.description)}</div>` : ""}
                    </div>
                    ${safeHttpUrl(c.url) ? `<a class="btn" href="${esc(safeHttpUrl(c.url))}" target="_blank" rel="noopener noreferrer">Shop ↗</a>` : ""}
                  </div>
                  ${codes ? `<div class="controls" style="margin-top:8px;">${codes}</div>` : ""}
                  ${qrMatch ? `<div style="margin-top:10px;display:flex;align-items:center;gap:12px;">${QR.toSvg(`${SHARE_BASE}/${qrMatch.code}`, 116)}<div><strong>${esc(qrMatch.name)}</strong><div class="subtitle">${esc(`${SHARE_BASE}/${qrMatch.code}`)}</div></div></div>` : ""}
                </div>`;
              })
              .join("")}
          </div>
        `;
      }

      this.shadowRoot.innerHTML = `
        <style>
          ${BASE_STYLES}
          .list { display: grid; gap: 8px; }
          .list-row {
            display: flex; justify-content: space-between; align-items: center; gap: 10px;
            padding: 10px 12px; border-radius: 12px;
            background: rgba(127,127,127,0.06); border: 1px solid var(--maro-border);
            cursor: pointer; transition: border-color 0.15s ease;
          }
          .list-row:hover { border-color: var(--maro-accent-bright); }
        </style>
        <ha-card>
          <div class="header-row">
            <div>
              <div class="kicker">MARO HOME EXPLORER</div>
              <h2 class="title">${esc(this._config.title || t(h, `tab_${this._tab}`))}</h2>
            </div>
            <div class="controls">
              <button class="btn ${this._tab === "library" ? "active" : ""}" data-tab="library">${esc(t(h, "tab_library"))}</button>
              <button class="btn ${this._tab === "profiles" ? "active" : ""}" data-tab="profiles">${esc(t(h, "tab_profiles"))}</button>
              <button class="btn ${this._tab === "roasters" ? "active" : ""}" data-tab="roasters">${esc(t(h, "tab_roasters"))}</button>
            </div>
          </div>
          ${body}
        </ha-card>
      `;

      this.shadowRoot.querySelectorAll("[data-tab]").forEach((btn) => {
        btn.addEventListener("click", () => {
          this._tab = btn.getAttribute("data-tab");
          this._qrCodeFor = null;
          if (this._tab === "roasters" && !this._coffees.length) this._loadCoffees();
          if (this._tab === "profiles" && !this._profResults) this._searchProfiles();
          this._render();
        });
      });

      this.shadowRoot.getElementById("btn-shot-search")?.addEventListener("click", () => {
        this._shotSearch = this.shadowRoot.getElementById("inp-shot-search")?.value || "";
        this._loadShots(1);
      });
      this.shadowRoot.getElementById("btn-prev")?.addEventListener("click", () => this._loadShots(this._shotPage - 1));
      this.shadowRoot.getElementById("btn-next")?.addEventListener("click", () => this._loadShots(this._shotPage + 1));

      this.shadowRoot.querySelectorAll("[data-open-shot]").forEach((el) => {
        el.addEventListener("click", () => {
          const shotId = el.getAttribute("data-open-shot");
          window.dispatchEvent(new CustomEvent("maro-select-shot", { detail: { shotId } }));
        });
      });

      this.shadowRoot.getElementById("btn-prof-search")?.addEventListener("click", () => {
        this._profQuery = this.shadowRoot.getElementById("inp-prof-q")?.value || "";
        this._profRecipesOnly = Boolean(this.shadowRoot.getElementById("chk-recipes")?.checked);
        this._profCurated = Boolean(this.shadowRoot.getElementById("chk-curated")?.checked);
        this._searchProfiles();
      });

      this.shadowRoot.querySelectorAll("[data-qr]").forEach((btn) => {
        btn.addEventListener("click", (e) => {
          e.stopPropagation();
          const code = btn.getAttribute("data-qr");
          this._qrCodeFor = this._qrCodeFor === code ? null : code;
          this._render();
        });
      });

      this.shadowRoot.getElementById("btn-add-coffee")?.addEventListener("click", () => {
        this._showAddCoffee = !this._showAddCoffee;
        this._render();
      });
      this.shadowRoot.getElementById("form-coffee")?.addEventListener("submit", (e) => this._submitCoffee(e));
    }
  }

  // ===========================================================================
  // Visual Card Config Editors (Home Assistant native <ha-form>, zero YAML!)
  // ===========================================================================
  const EDITOR_LABELS = {
    de: {
      title: "Kartentitel (optional)",
      entry_id: "MARO Model 1 Integration (optional bei mehreren Maschinen)",
      power_switch: "Smart-Plug Schalter (optional)",
      power_sensor: "Smart-Plug Leistungssensor in Watt (optional)",
      default_days: "Standard-Zeitraum",
      default_tab: "Standard-Tab",
      tab_library: "Bezugsdatenbank",
      tab_profiles: "Profilsuche",
      tab_roasters: "Kaffees & Röster",
    },
    en: {
      title: "Card title (optional)",
      entry_id: "MARO Model 1 entry (optional for multiple machines)",
      power_switch: "Smart Plug switch entity (optional)",
      power_sensor: "Smart Plug power sensor in Watts (optional)",
      default_days: "Default time range",
      default_tab: "Default tab",
      tab_library: "Shot Library",
      tab_profiles: "Profile Search",
      tab_roasters: "Coffees & Roasters",
    },
  };

  function createMaroEditorClass(schemaFactory) {
    return class extends HTMLElement {
      constructor() {
        super();
        this._config = {};
        this._hass = null;
        this._form = null;
        this._schemaLang = null;
      }

      setConfig(config) {
        this._config = { ...(config || {}) };
        this._syncForm();
      }

      set hass(hass) {
        this._hass = hass;
        if (!this._form) {
          this._buildForm();
        }
        this._syncForm();
      }

      _buildForm() {
        const form = document.createElement("ha-form");
        form.computeLabel = (schema) => {
          const lang = getLang(this._hass);
          return EDITOR_LABELS[lang]?.[schema.name] || EDITOR_LABELS.en[schema.name] || schema.name;
        };
        form.addEventListener("value-changed", (ev) => {
          ev.stopPropagation();
          const raw = ev.detail?.value || {};
          const next = { ...this._config };
          for (const [key, val] of Object.entries(raw)) {
            if (val === "" || val === undefined || val === null) {
              delete next[key];
            } else if (key === "default_days") {
              next[key] = Number(val);
            } else {
              next[key] = val;
            }
          }
          this._config = next;
          this.dispatchEvent(
            new CustomEvent("config-changed", {
              detail: { config: next },
              bubbles: true,
              composed: true,
            })
          );
        });
        this._form = form;
        this.innerHTML = "";
        this.appendChild(form);
      }

      _syncForm() {
        if (!this._form) return;
        const lang = getLang(this._hass);
        this._form.hass = this._hass;
        if (this._schemaLang !== lang) {
          this._schemaLang = lang;
          this._form.schema = schemaFactory(lang);
        }
        const data = { ...this._config };
        if (data.default_days !== undefined) {
          data.default_days = String(data.default_days);
        }
        this._form.data = data;
      }
    };
  }

  const EDITOR_SCHEMAS = {
    "maro-shot-card-editor": () => [
      { name: "entry_id", selector: { config_entry: { integration: DOMAIN } } },
    ],
    "maro-stats-card-editor": (lang) => {
      const unit = lang === "de" ? "Tage" : "Days";
      return [
        { name: "title", selector: { text: {} } },
        { name: "entry_id", selector: { config_entry: { integration: DOMAIN } } },
        {
          name: "default_days",
          selector: {
            select: {
              mode: "dropdown",
              options: [
                { value: "7", label: `7 ${unit}` },
                { value: "30", label: `30 ${unit}` },
                { value: "90", label: `90 ${unit}` },
              ],
            },
          },
        },
      ];
    },
    "maro-maintenance-card-editor": () => [
      { name: "title", selector: { text: {} } },
      { name: "entry_id", selector: { config_entry: { integration: DOMAIN } } },
      { name: "power_switch", selector: { entity: { domain: ["switch", "input_boolean"] } } },
      { name: "power_sensor", selector: { entity: { domain: "sensor", device_class: "power" } } },
    ],
    "maro-explore-card-editor": (lang) => [
      { name: "title", selector: { text: {} } },
      { name: "entry_id", selector: { config_entry: { integration: DOMAIN } } },
      {
        name: "default_tab",
        selector: {
          select: {
            mode: "dropdown",
            options: [
              { value: "library", label: EDITOR_LABELS[lang]?.tab_library || "Shot Library" },
              { value: "profiles", label: EDITOR_LABELS[lang]?.tab_profiles || "Profile Search" },
              { value: "roasters", label: EDITOR_LABELS[lang]?.tab_roasters || "Coffees & Roasters" },
            ],
          },
        },
      },
    ],
  };

  for (const [editorTag, factory] of Object.entries(EDITOR_SCHEMAS)) {
    if (!customElements.get(editorTag)) {
      customElements.define(editorTag, createMaroEditorClass(factory));
    }
  }

  // Register Custom Elements safely (idempotent)
  const DEFINITIONS = [
    ["maro-shot-card", MaroShotCard, "MARO Model 1: Interactive Shotviewer", "10 Hz extraction curves, comparison, playback, grind feedback & QR sharing"],
    ["maro-stats-card", MaroStatsCard, "MARO Model 1: Statistics & Top Beans", "7/30/90-day daily shot chart and top roasters, coffees & profiles"],
    ["maro-maintenance-card", MaroMaintenanceCard, "MARO Model 1: Machine Cockpit", "Live local status, Preheat/Sleep & Profile control, maintenance rings, water, energy & smart plug"],
    ["maro-explore-card", MaroExploreCard, "MARO Model 1: Library & Explorer", "Search shots, community profiles with QR codes & roaster catalog"],
  ];

  window.customCards = window.customCards || [];
  for (const [tag, cls, name, description] of DEFINITIONS) {
    if (!customElements.get(tag)) {
      customElements.define(tag, cls);
    }
    if (!window.customCards.some((c) => c.type === tag)) {
      window.customCards.push({ type: tag, name, description, preview: true });
    }
  }

  console.info(`%c MARO MODEL 1 CARDS %c v${VERSION} `, "background:#90218A;color:#fff;font-weight:700;padding:2px 6px;border-radius:4px 0 0 4px;", "background:#221c27;color:#ffc452;font-weight:700;padding:2px 6px;border-radius:0 4px 4px 0;");
})();
