/**
 * MARO Model 1 — Custom Lovelace Cards Suite (Zero Dependencies)
 *
 * Cards included:
 *  - custom:maro-shot-card               (10 Hz Shotviewer, Comparison, Playback, Analytics, QR Share, Write Actions)
 *  - custom:maro-stats-card              (7/30/90d Consumption Chart + Top Roasters, Coffees & Profiles)
 *  - custom:maro-maintenance-card        (Machine Cockpit, Maintenance Rings, Energy/Water, Optional Smart Plug)
 *  - custom:maro-explore-card            (Shot Library, Community Profile Search + QR, Roasters & Create Coffee)
 *  - custom:maro-profile-generator-card  (Offline Rule-Based 4-Stage Extreme Mode Profile Generator, MIT adapted from ElFerminador/maro-profile-generator)
 */

(() => {
  "use strict";

  const DOMAIN = "maro_model_1";
  const VERSION = "2.10.0";
  const SHARE_BASE = "https://share.maro.coffee";
  const GRINDER_DOMAIN = "mahlkoenig_e64_ws";
  const CUP_TRAY_OFF = 30; // °C, the machine treats 30 and below as off

  // ---------------------------------------------------------------------------
  // Localization (DE / EN automatic from hass.locale)
  // ---------------------------------------------------------------------------
  const I18N = {
    de: {
      preheat_progress: "Aufheizen",
      cup_tray: "Tassenablage",
      off: "Aus",
      tray_unknown: "Die Maschine meldet gerade keinen Wert.",
      tray_asleep: "Im Standby meldet die Maschine keinen Wert. Änderungen greifen nach dem Aufwachen.",
      pressure: "Druck (bar)",
      flow: "Durchfluss (g/s)",
      pressure_target: "Sollwerte",
      flow_target: "Flowziel",
      scale: "Waage (g)",
      virtual_scale: "Virt. Waage (ml)",
      puck_resistance: "Puck-Widerstand",
      stages: "Stufen",
      stage: "Stufe",
      stage_pressure: "Druck",
      stage_flow: "Durchfluss",
      no_target: "Kein aktiver Sollwert",
      exit: "Ende",
      select_shot: "Bezug auswählen",
      compare_shot: "Bezug vergleichen",
      latest: "Letzter Bezug",
      history: "Früherer Bezug",
      latest_sensors: "Die Sensoren für den letzten Bezug zeigen weiterhin den Bezug vom",
      to_latest: "Zum letzten Bezug",
      load_error: "Bezug konnte nicht geladen werden.",
      shots_error: "Bezüge konnten nicht geladen werden.",
      coffee_error: "Kaffee konnte nicht gespeichert werden.",
      firmware_unknown: "Update-Status unbekannt",
      local_live: "Live verbunden",
      local_poll: "Regelmäßige Abfragen",
      local_classic: "Klassische API",
      profiles_retry: "Profile vorübergehend nicht verfügbar. Neuer Versuch erfolgt automatisch.",
      local_retry: "Live-Verbindung unterbrochen. Die Maschine wird weiter abgefragt.",
      local_unreachable: "Maschine im Netzwerk nicht erreichbar. Prüfe die WLAN-Verbindung und die IP-Adresse am Display.",
      local_wait: "Keine Antwort von der Maschine. Home Assistant versucht es erneut.",
      local_repair: "Das Zertifikat der Maschine muss in Home Assistant geprüft werden.",
      update_downloading: "Update wird heruntergeladen.",
      update_ready: "Update bereit. Bestätige die Installation an der Maschine.",
      update_installing: "Update wird installiert. Die Verbindung kann kurz ausfallen.",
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
      stages_btn: "Profilstufen",
      refresh: "Aktualisieren",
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
      power_unavailable: "Steckdose nicht verfügbar",
      preheat: "Vorheizen",
      sleep: "Standby",
      active_profile: "Aktives Brühprofil",
      local_api: "Lokal",
      local_offline: "Offline",
      cloud_not_connected: "MARO Home Cloud ist nicht verbunden (optional über „Neu konfigurieren“ aktivierbar).",
      cloud_on: "Aktiv", cloud_off: "Pausiert", cloud_offline: "Keine Verbindung", cloud_missing: "Nicht eingerichtet",
      cloud_pause: "Cloud deaktivieren", cloud_resume: "Cloud aktivieren", cloud_setup: "Einrichten",
      cloud_paused: "Die MARO Cloud ist pausiert. Du kannst sie im Maschinen-Cockpit wieder aktivieren.",
      cloud_unreachable: "Die MARO Cloud ist gerade nicht erreichbar.",
      cloud_sync: "Home Assistant ruft MARO-Daten ab. Der Schalter steuert nur die Verbindung von Home Assistant.",
      cloud_idle: "Home Assistant stellt für diese Maschine keine neuen Cloud-Anfragen. Die Anmeldung bleibt gespeichert. Maschine und App können weiter mit der Cloud kommunizieren.",
      cloud_error: "Änderung nicht bestätigt. Bitte aktualisieren und den Status prüfen.",
      status_map: {
        unknown: "Status unbekannt",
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
      preheat_progress: "Preheating",
      cup_tray: "Cup tray",
      off: "Off",
      tray_unknown: "The machine reports no value right now.",
      tray_asleep: "The machine reports no value in standby. A change applies after it wakes up.",
      pressure: "Pressure (bar)",
      flow: "Flow (g/s)",
      pressure_target: "Targets",
      flow_target: "Flow target",
      scale: "Scale (g)",
      virtual_scale: "Virt. Scale (ml)",
      puck_resistance: "Puck Resistance",
      stages: "Stages",
      stage: "Stage",
      stage_pressure: "Pressure",
      stage_flow: "Flow",
      no_target: "No active target",
      exit: "Exit",
      select_shot: "Select shot",
      compare_shot: "Compare shot",
      latest: "Latest shot",
      history: "Earlier shot",
      latest_sensors: "Last-shot sensors still show the brew from",
      to_latest: "Back to latest",
      load_error: "Could not load shot.",
      shots_error: "Could not load shots.",
      coffee_error: "Could not save coffee.",
      firmware_unknown: "Update status unknown",
      local_live: "Live connection",
      local_poll: "Periodic checks",
      local_classic: "Classic API",
      profiles_retry: "Profiles are temporarily unavailable. Home Assistant will retry automatically.",
      local_retry: "Live connection interrupted. Home Assistant is polling the machine.",
      local_unreachable: "Machine unreachable on the network. Check Wi-Fi and the IP address on the machine.",
      local_wait: "No response from the machine. Home Assistant will try again.",
      local_repair: "Check the machine certificate in Home Assistant.",
      update_downloading: "Downloading the update.",
      update_ready: "Update ready. Confirm installation on the machine.",
      update_installing: "Installing the update. The machine may disconnect briefly.",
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
      power_unavailable: "Plug unavailable",
      preheat: "Preheat",
      sleep: "Sleep",
      active_profile: "Active Brew Profile",
      local_api: "Local",
      local_offline: "Offline",
      cloud_not_connected: "MARO Home Cloud is not connected (optionally enable via Reconfigure).",
      cloud_on: "Active", cloud_off: "Paused", cloud_offline: "Offline", cloud_missing: "Not set up",
      cloud_pause: "Disable cloud", cloud_resume: "Enable cloud", cloud_setup: "Set up",
      cloud_paused: "MARO Cloud is paused. Enable it again in the machine cockpit.",
      cloud_unreachable: "MARO Cloud is currently unavailable.",
      cloud_sync: "Home Assistant syncs MARO data. This switch controls only the Home Assistant connection.",
      cloud_idle: "Home Assistant makes no new cloud requests for this machine. Your sign-in is saved. The machine and app can still connect to the cloud.",
      cloud_error: "Change unconfirmed. Refresh and check the status.",
      status_map: {
        unknown: "Unknown status",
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

  // Entity IDs depend on the system language, the area and later renames. The
  // integration and the translation key identify an entity on every system.
  // Returns {"sensor.machine_status": [entity IDs]} without hidden entities.
  function findEntities(hass, platform, belongs = () => true) {
    const found = {};
    for (const [id, meta] of Object.entries(hass?.entities || {})) {
      if (meta.platform !== platform || !meta.translation_key || meta.hidden) continue;
      if (!belongs(hass.devices?.[meta.device_id])) continue;
      (found[`${id.split(".")[0]}.${meta.translation_key}`] ??= []).push(id);
    }
    return found;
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
    if (v == null || v === "") return "–";
    return Number.isFinite(Number(v)) ? Number(v).toFixed(digits) : "–";
  }

  // Null when dose or yield is unknown, instead of a ratio of 1:0.
  function brewRatio(shot) {
    const dose = Number(shot?.dose);
    const out = Number(shot?.yield);
    return dose > 0 && out > 0 ? out / dose : null;
  }

  // Identify a control across renders by the attributes that name it.
  function controlKey(el) {
    const names = el.type === "checkbox" ? /^(id|name|value|data-.+)$/ : /^(id|name|href|data-.+)$/;
    return [el.localName, ...Array.from(el.attributes)
      .filter(({ name }) => names.test(name))
      .map(({ name, value }) => `${name}=${value}`)].join("\n");
  }

  // Typed or ticked by the user, but not submitted yet.
  function isDraft(el) {
    if (el.localName !== "input" || el.type === "range") return false;
    return el.type === "checkbox" ? el.checked !== el.defaultChecked : el.value !== el.defaultValue;
  }

  // A negative setpoint disables that channel. Preserve zero and both
  // endpoints of ramps, even when the other endpoint is inactive.
  function stageTarget(h, stage) {
    for (const [points, label, unit] of [
      [stage?.pressure_target, "stage_pressure", "bar"],
      [stage?.flow_target, "stage_flow", "ml/s"],
    ]) {
      if (!Array.isArray(points)) continue;
      const values = points.map((point) => point?.[1])
        .filter((value) => Number.isFinite(value) && value >= 0);
      if (!values.length) continue;
      const range = values.map((value) => fmtNum(value, 1))
        .filter((value, i, all) => !i || value !== all[i - 1]).join(" → ");
      return `${t(h, label)} · ${range} ${unit}`;
    }
    return t(h, "no_target");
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
      /* Text in a signal colour. Mixing in the theme's text colour keeps it readable on light and dark cards. */
      --maro-accent-text: color-mix(in srgb, #c55bc5 55%, var(--maro-text));
      --maro-gold-text: color-mix(in srgb, #ffc452 40%, var(--maro-text));
      --maro-flow-text: color-mix(in srgb, #5ea3f7 50%, var(--maro-text));
      --maro-ok-text: color-mix(in srgb, #22c55e 45%, var(--maro-text));
      --maro-warn-text: color-mix(in srgb, #f59e0b 45%, var(--maro-text));
      --maro-danger-text: color-mix(in srgb, #ef4444 60%, var(--maro-text));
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
      color: var(--maro-accent-text);
      display: flex;
      align-items: center;
      gap: 8px;
      margin-bottom: 4px;
      flex-wrap: wrap;
      overflow-wrap: anywhere;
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
      color: var(--maro-accent-text);
      border: 1px solid rgba(197, 91, 197, 0.35);
    }
    .badge.ok { background: rgba(34, 197, 94, 0.16); color: var(--maro-ok-text); border-color: rgba(74, 222, 128, 0.35); }
    .badge.warn { background: rgba(245, 158, 11, 0.16); color: var(--maro-warn-text); border-color: rgba(251, 191, 36, 0.35); }
    .badge.danger { background: rgba(239, 68, 68, 0.16); color: var(--maro-danger-text); border-color: rgba(248, 113, 113, 0.35); }
    .badge.gold { background: rgba(255, 196, 82, 0.16); color: var(--maro-gold-text); border-color: rgba(255, 196, 82, 0.35); }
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
      overflow-wrap: anywhere;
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
    button.btn:where(:not(:disabled, [aria-disabled="true"])):hover, a.btn:hover {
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
      color: var(--maro-danger-text);
    }
    button.btn.danger:hover {
      background: rgba(239, 68, 68, 0.22);
    }
    button.btn:disabled, button.btn[aria-disabled="true"],
    select.sel:disabled, select.sel[aria-disabled="true"] {
      opacity: 0.5;
      cursor: not-allowed;
    }
    :focus-visible { outline: 2px solid var(--primary-color, #509ce9); outline-offset: 2px; }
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
      color: var(--maro-accent-text);
      text-decoration: none;
      font-weight: 600;
    }
    a.link:hover { text-decoration: underline; }
  `;

  // ---------------------------------------------------------------------------
  // Base Element with hass/WS Bootstrap Helpers
  // ---------------------------------------------------------------------------
  const runningStates = new WeakMap();

  class MaroBaseCard extends HTMLElement {
    constructor() {
      super();
      this.attachShadow({ mode: "open" });
      this._config = {};
      this._hass = null;
      this._state = null;
      this._lastEntityStamp = null;
      this._loading = false;
      this._requests = new Map();
      this._onCloudChange = event => {
        if (event.detail?.entryId && event.detail.entryId === this._state?.entry_id && event.detail.source !== this) {
          this._fetchBootstrap();
        }
      };
    }

    // Only the most recent request for a given view can publish a result.
    _beginRequest(view) {
      const token = Symbol(view);
      this._requests.set(view, token);
      return () => this._requests.get(view) === token;
    }

    _onEntryChanged() {}

    connectedCallback() {
      window.addEventListener("maro-cloud-changed", this._onCloudChange);
      if (this._drawCanvas && window.ResizeObserver) {
        this._resizeObserver ??= new window.ResizeObserver(() => this._fitCanvas());
        this._resizeObserver.observe(this);
      }
    }

    disconnectedCallback() {
      window.removeEventListener("maro-cloud-changed", this._onCloudChange);
      this._resizeObserver?.disconnect();
    }

    get _axisColor() {
      const color = window.getComputedStyle?.(this).getPropertyValue("--secondary-text-color").trim();
      return color || "rgba(168, 158, 176, 0.85)";
    }

    // Drawing changes only the bitmap. Comparing it with the layout prevents redundant draws.
    _fitCanvas() {
      const canvas = this.shadowRoot.querySelector("canvas");
      if (!canvas) return;
      const dpr = window.devicePixelRatio || 1;
      const { width, height } = canvas.getBoundingClientRect();
      if (canvas.width !== Math.round(width * dpr) || canvas.height !== Math.round(height * dpr)) {
        this._drawCanvas();
      }
    }

    // Replacing markup drops focus, the caret and unsubmitted input. Move them to
    // the same control in the new markup. If it is gone, focus the control named
    // by data-return, then the closest one before it, then the closest after it.
    _paint(html, target = this.shadowRoot, keepInput = true) {
      const controls = () => Array.from(target.querySelectorAll("a[href], button, input, select, summary"));
      const before = controls();
      const active = this.shadowRoot.activeElement;
      const at = before.indexOf(active);
      const drafts = keepInput ? before.filter(isDraft).map((el) => [controlKey(el), el]) : [];
      const order = at < 0 ? [] : [...before.slice(0, at + 1).reverse(), ...before.slice(at + 1)].map(controlKey);
      const caret = at < 0 ? [] : [active.selectionStart, active.selectionEnd, active.selectionDirection];
      target.innerHTML = html;
      if (!order.length && !drafts.length) return;

      const after = new Map(controls().reverse().map((el) => [controlKey(el), el]));
      for (const [key, old] of drafts) {
        const el = after.get(key);
        if (!el) continue;
        el.value = old.value;
        el.checked = old.checked;
      }
      if (!order.length) return;
      const usable = (el) => el && !el.disabled;
      const same = after.get(order[0]);
      const home = active.dataset.return && this.shadowRoot.getElementById(active.dataset.return);
      const next = [same, home, ...order.map((key) => after.get(key))].find(usable);
      next?.focus({ preventScroll: true });
      if (next && next === same && caret[0] != null) next.setSelectionRange(...caret);
    }

    _cloudUnavailable() {
      return this._state?.cloud_enabled === false || this._state?.cloud_available === false;
    }

    _cloudHint() {
      return t(this._labels, this._state?.cloud_enabled ? "cloud_unreachable" :
        this._state?.cloud_configured ? "cloud_paused" : "cloud_not_connected");
    }

    _setConfig(config) {
      const previous = this._config.entry_id;
      this._config = { ...(config || {}) };
      if (this._config.entry_id !== previous) {
        this._requests.clear();
        this._state = null;
        this._loading = false;
        this._onEntryChanged();
        if (this._hass) {
          this._render();
          this._fetchBootstrap();
        }
      }
    }

    setConfig(config) {
      this._setConfig(config);
      if (this._hass && this._state) {
        this._render();
      }
    }

    set hass(hass) {
      const first = !this._hass;
      const recolor = !first && this._hass.themes?.darkMode !== hass?.themes?.darkMode;
      this._hass = hass;
      // A canvas keeps its colours, so draw it again once the new theme is applied.
      if (recolor && this._drawCanvas) requestAnimationFrame(() => this._drawCanvas());
      // Track latest shot or total shots entity changes to auto-refresh via WS
      const stamp = this._computeEntityStamp(hass);
      if (first || (stamp && stamp !== this._lastEntityStamp)) {
        this._lastEntityStamp = stamp;
        this._fetchBootstrap(true);
      } else {
        this._onHassUpdate();
      }
    }

    get _labels() {
      const { language } = this._config;
      return language === "de" || language === "en" ? { language } : this._hass;
    }

    // Labels are German or English. Dates follow the user's full locale, unless
    // the card is set to the other language.
    get _locale() {
      const lang = getLang(this._labels);
      const user = String(this._hass?.locale?.language || this._hass?.language || lang);
      const own = this._labels === this._hass || user.toLowerCase().startsWith(lang);
      try {
        return Intl.getCanonicalLocales(own ? user : lang)[0];
      } catch {
        return lang;
      }
    }

    _computeEntityStamp(hass) {
      if (!hass || !hass.states) return "";
      const trackedTranslationKeys = new Set([
        "last_shot",
        "last_shot_timestamp",
        "shots_total",
        "shots_today",
        "shots_30d",
        "shots_library_total",
        "share_latest_shot",
        "mark_latest_shot_recipe",
        "inspected_shot",
        "machine_status",
        "local_update_state",
        "local_os_version",
        "local_app_version",
        "active_brew_profile",
        "active_profile",
        "machine_power",
        "local_shots_total",
        "cloud_available",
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
          /^(?:sensor|binary_sensor|switch|select)\.(?:[a-z0-9_]+_)?maro_model_1_(?:[a-z0-9]+_)?(?:last_shot|last_shot_timestamp|total_shots|shots_today|shots_30_days|shots_library_total|share_latest_shot|mark_latest_shot_as_recipe|inspected_shot|machine_status|active_brew_profile|active_profile|power|local_shots_total|cloud_available)$/;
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
      const entryId = this._config.entry_id || this._state?.entry_id;
      if (entryId) msg.entry_id = entryId;
      return this._hass.callWS(msg);
    }

    _canWrite() {
      return Boolean(this._state?.write_actions_enabled && this._hass?.user?.is_admin);
    }

    async _callService(service, data = {}) {
      const entryId = this._state?.entry_id || this._config.entry_id;
      if (!this._hass || !entryId) throw new Error("No MARO entry selected");
      await this._hass.callService(DOMAIN, service, { ...data, entry_id: entryId });
    }

    // Home Assistant hands the same hass object to every card. Cards that react to the
    // same update share one request. Other refreshes follow an action and need a new one.
    async _getState(share) {
      const payload = this instanceof MaroMaintenanceCard ? { include_morning: true } : {};
      const key = JSON.stringify([this._config.entry_id || this._state?.entry_id, payload]);
      const running = runningStates.get(this._hass) || new Map();
      runningStates.set(this._hass, running);
      let request = share && running.get(key);
      if (!request) {
        request = this._ws("get_state", payload);
        running.set(key, request);
        const done = () => {
          if (running.get(key) === request) running.delete(key);
        };
        request.then(done, done);
      }
      return { ...(await request) };
    }

    async _fetchBootstrap(share = false) {
      if (!this._hass) return;
      const current = this._beginRequest("bootstrap");
      const morningBefore = this._morning?.bootstrap;
      let error;
      this._loading = true;
      try {
        const res = await this._getState(share);
        if (current() && res?.ready) {
          // An older telemetry response must not undo a newer plan acknowledgement.
          if (res.morning && this._morning?.entry === res.entry_id && this._morning?.bootstrap !== morningBefore) {
            res.morning = this._morning.bootstrap;
          }
          this._state = res;
          await this._onStateLoaded();
        }
      } catch (err) {
        error = err?.message || String(err);
        console.warn("[MARO Card] WS bootstrap error:", err);
      } finally {
        if (current()) {
          this._loading = false;
          if (error && !this._state && !(this instanceof MaroProfileGeneratorCard)) {
            this.shadowRoot.innerHTML = `<ha-card><div role="alert">${esc(error)}</div></ha-card>`;
          } else {
            this._render();
          }
        }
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
      this._externalShot = null;
      this._pinned = false;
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
        if (!this._cloudUnavailable() && sid && ev.detail.entryId === this._state?.entry_id) this._loadShotById(sid);
      };
    }

    connectedCallback() {
      super.connectedCallback();
      window.addEventListener("maro-select-shot", this._boundSelectListener);
    }

    disconnectedCallback() {
      super.disconnectedCallback();
      window.removeEventListener("maro-select-shot", this._boundSelectListener);
      this._stopPlayback();
    }

    getCardSize() {
      return 8;
    }

    getGridOptions() {
      return { columns: "full", min_columns: 6 };
    }

    _onEntryChanged() {
      this._stopPlayback();
      this._requests.delete("shot");
      this._requests.delete("template");
      this._requests.delete("compare");
      this._requests.delete("shotWrite");
      this._externalShot = null;
      this._pinned = false;
      this._shot = this._analytics = this._compareShot = this._profileTemplate = null;
      this._compareId = this._writeError = "";
      this._showShare = this._showStages = false;
      this._hoverIdx = null;
    }

    async _onStateLoaded() {
      if (this._cloudUnavailable()) {
        this._onEntryChanged();
        return;
      }
      const { latest_shot: latest, latest_analytics: analytics, selected_shot_id: selected } = this._state;
      // A changed HA selection takes priority. The default selection tracks the
      // latest ID and must not cancel a user's local history view on every brew.
      const external = selected && selected !== latest?.shotId ? selected : null;
      if (external !== this._externalShot) {
        this._externalShot = external;
        if (external) return this._loadShotById(external);
        this._requests.delete("shot");
        this._pinned = false;
      }
      if (!latest && !this._state.recent_shots?.length) {
        this._onEntryChanged();
      } else if (!this._pinned || latest?.shotId === this._shot?.shotId) {
        this._pinned = false;
        this._showShot(latest, analytics);
      }
    }

    _showShot(shot, analytics) {
      if (this._shot?.shotId !== shot?.shotId) {
        this._stopPlayback();
        this._requests.delete("template");
        this._requests.delete("shotWrite");
        this._profileTemplate = this._hoverIdx = null;
        this._showStages = this._showShare = this._copied = false;
        this._writeError = "";
        if (this._compareId === shot?.shotId) {
          this._requests.delete("compare");
          this._compareId = "";
          this._compareShot = null;
        }
      }
      this._shot = shot;
      this._analytics = analytics;
    }

    async _loadShotById(shotId, shared = false) {
      if (!shotId) return;
      const current = this._beginRequest("shot");
      this._writeError = "";
      if (!shared && shotId === this._state?.latest_shot?.shotId) {
        this._pinned = false;
        this._showShot(this._state.latest_shot, this._state.latest_analytics);
        this._render();
        return;
      }
      try {
        const res = await this._ws("shot_detail", { shot_id: shotId, shared });
        if (!current()) return;
        if (res?.shot?.shotId !== shotId) throw new Error("Missing shot detail");
        this._pinned = true;
        this._showShot(res.shot, res.analytics);
      } catch (err) {
        if (!current()) return;
        if (!this._shot) this._showShot(this._state?.latest_shot, this._state?.latest_analytics);
        this._writeError = t(this._labels, "load_error");
        console.warn("[MARO ShotCard] Failed to load shot:", err);
      }
      this._render();
    }

    async _loadCompareShot(shotId) {
      const current = this._beginRequest("compare");
      this._writeError = "";
      this._compareId = shotId || "";
      this._compareShot = null;
      if (!shotId) {
        this._render();
        return;
      }
      try {
        const res = await this._ws("shot_detail", { shot_id: shotId });
        if (!current()) return;
        if (res?.shot?.shotId !== shotId) throw new Error("Missing comparison shot");
        this._compareShot = res.shot;
      } catch {
        if (!current()) return;
        this._compareId = "";
        this._writeError = t(this._labels, "load_error");
      }
      this._render();
    }

    async _writeShot(service, params, flags) {
      const shotId = this._shot?.shotId;
      if (!shotId) return;
      const current = this._beginRequest("shotWrite");
      this._writeError = "";
      try {
        await this._callService(service, { shot_id: shotId, ...params });
        if (!current() || this._shot?.shotId !== shotId) return;
        this._shot = { ...this._shot, ...flags };
        if (service === "share_shot") this._showShare = flags.shared;
      } catch (err) {
        if (!current() || this._shot?.shotId !== shotId) return;
        this._writeError = err?.message || String(err);
        // The recipe PATCH may have succeeded before auto-sharing failed.
        await this._fetchBootstrap();
      }
      this._render();
    }

    _toggleShare() {
      const shared = !this._shot?.shared;
      return this._writeShot("share_shot", { shared }, { shared });
    }

    _toggleRecipe() {
      const mark = !this._shot?.markedAsRecipe;
      return this._writeShot(
        "mark_as_recipe",
        { mark_as_recipe: mark, auto_share: true },
        mark ? { markedAsRecipe: true, shared: true } : { markedAsRecipe: false }
      );
    }

    async _toggleStages() {
      const current = this._beginRequest("template");
      this._showStages = !this._showStages;
      if (this._showStages && !this._profileTemplate && this._shot?.shotId) {
        try {
          const res = await this._ws("profile_template", { shot_id: this._shot.shotId });
          if (!current()) return;
          this._profileTemplate = res?.profile || null;
        } catch {
          if (!current()) return;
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
      const h = this._labels;
      const shot = this._shot;
      const ana = this._analytics;
      const recent = this._state?.recent_shots || [];
      const lang = getLang(h);

      if (!shot) {
        const emptyMsg =
          this._cloudUnavailable()
            ? this._cloudHint()
            : this._loading
            ? t(h, "loading")
            : t(h, "no_shots");
        this._paint(`<style>${BASE_STYLES}</style><ha-card><div class="empty">${esc(emptyMsg)}</div></ha-card>`);
        return;
      }

      const roaster = nestedName(shot.roaster);
      const coffee = nestedName(shot.coffee);
      const profile = nestedName(shot.profile);
      const title = `${roaster}${roaster && coffee ? " · " : ""}${coffee}` || shot.shotId;
      const uiMode = I18N[lang].mode[Number(shot.ui_mode) || 0] || "Explorer";
      const grindUnit = this._config.grind_unit || shot.grind_unit || "";
      const ratio = ana?.brew_ratio ?? brewRatio(shot);
      const shareUrl = `${SHARE_BASE}/${shot.shotId}`;
      const gfLabel = ana?.grind_feedback_label;
      const gfScore = ana?.grind_feedback_score;
      const gfPct =
        gfScore != null ? Math.max(0, Math.min(100, ((gfScore - 0.6) / 0.8) * 100)) : null;

      const chLevel = ana?.channeling_level || "low";
      const chClass = chLevel === "low" ? "ok" : chLevel === "moderate" ? "warn" : "danger";
      const tmLevel = ana?.target_match;
      const tmClass = tmLevel === "close" ? "ok" : tmLevel === "slightly_off" ? "warn" : "danger";

      const latestId = this._state?.latest_shot?.shotId;
      const historical = this._pinned || shot.shotId !== latestId;
      // Older library results can fall outside the recent-shots dropdown.
      const choices = recent.some((s) => s.shotId === shot.shotId) ? recent : [shot, ...recent];
      const shotOpts = choices
        .map((s) => {
          const sid = s.shotId;
          const lbl = `${nestedName(s.roaster)} ${nestedName(s.coffee)} (${s.date || sid})`.trim();
          return `<option value="${esc(sid)}" ${sid === shot.shotId ? "selected" : ""}>${esc(lbl)}</option>`;
        })
        .join("");

      const comparisons = this._compareShot && !recent.some((s) => s.shotId === this._compareId)
        ? [this._compareShot, ...recent] : recent;
      const cmpOpts =
        `<option value="">${esc(t(h, "compare"))}: ${esc(t(h, "none"))}</option>` +
        comparisons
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
                ${(Array.isArray(this._profileTemplate.stages) ? this._profileTemplate.stages : [])
                  .map((st, i) => {
                    const exits = [];
                    if (st?.exit_time?.[1] > 0) exits.push(`⏱ ${fmtNum(st.exit_time[1], 1)} s`);
                    if (st?.exit_pressure?.[1] > 0) exits.push(`📈 ${fmtNum(st.exit_pressure[1], 1)} bar`);
                    if (st?.exit_flow?.[1] > 0) exits.push(`💧 ${fmtNum(st.exit_flow[1], 1)} ml/s`);
                    if (st?.exit_volume?.[1] > 0) exits.push(`⚖ ${fmtNum(st.exit_volume[1], 1)} ml`);
                    return `<div style="display:flex;justify-content:space-between;gap:8px;padding:6px 10px;border-radius:8px;background:rgba(127,127,127,0.08);font-size:0.83rem;">
                      <span><strong>${esc(t(h, "stage"))} ${i + 1}</strong> · ${esc(stageTarget(h, st))}</span>
                      <span style="color:var(--maro-muted)">${esc(t(h, "exit"))}: ${esc(exits.join(" · ") || "–")}</span>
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

      this._paint(`
        <style>
          ${BASE_STYLES}
          .header-row > div { min-width: 0; overflow-wrap: anywhere; }
          .history-hint { margin: 0 0 12px; color: var(--maro-muted); font-size: 0.86rem; }
          .shot-selectors { display: flex; gap: 6px; flex-wrap: wrap; min-width: 0; }
          .shot-selectors select { max-width: min(260px, 100%); }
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
                <span class="badge ${historical ? "gold" : "ok"}">${esc(t(h, historical ? "history" : "latest"))}</span>
                <span class="badge">${esc(profile || "Shot")}</span>
                <span class="badge">${esc(uiMode)}</span>
                ${shot.markedAsRecipe ? `<span class="badge gold">★ ${esc(t(h, "recipe"))}</span>` : ""}
              </div>
              <h2 class="title">${esc(title)}</h2>
              <div class="subtitle">${esc(shot.date || "")} · ID: <strong>${esc(String(shot.shotId).toUpperCase())}</strong></div>
            </div>
            <div class="shot-selectors">
              ${historical && latestId ? `<button class="btn" id="btn-latest">${esc(t(h, "to_latest"))}</button>` : ""}
              <select class="sel" id="sel-shot" aria-label="${esc(t(h, "select_shot"))}">${shotOpts}</select>
              <select class="sel" id="sel-compare" aria-label="${esc(t(h, "compare_shot"))}">${cmpOpts}</select>
            </div>
          </div>

          ${historical && this._state?.latest_shot?.date
            ? `<p class="history-hint" role="status">${esc(t(h, "latest_sensors"))} ${esc(this._state.latest_shot.date)}.</p>`
            : ""}
          <div class="kpi-grid">
            <div class="kpi"><div class="kpi-label">${esc(t(h, "dose"))}</div><div class="kpi-val">${fmtNum(shot.dose, 1)} g</div></div>
            <div class="kpi"><div class="kpi-label">${esc(t(h, "yield"))}</div><div class="kpi-val">${fmtNum(shot.yield, 1)} g</div></div>
            <div class="kpi"><div class="kpi-label">${esc(t(h, "ratio"))}</div><div class="kpi-val">${ratio ? `1:${fmtNum(ratio, 2)}` : "–"}</div></div>
            <div class="kpi"><div class="kpi-label">${esc(t(h, "duration"))}</div><div class="kpi-val">${fmtNum(shot.duration, 1)} s</div></div>
            <div class="kpi"><div class="kpi-label">${esc(t(h, "temp"))}</div><div class="kpi-val">${fmtNum(shot.brew_temp, 0)} °C</div></div>
            ${shot.grind_size != null ? `<div class="kpi"><div class="kpi-label">${esc(t(h, "grind"))}</div><div class="kpi-val">${fmtNum(shot.grind_size, 1)}${grindUnit ? ` ${esc(grindUnit)}` : ""}</div></div>` : ""}
            ${ana?.peak_pressure_bar != null ? `<div class="kpi"><div class="kpi-label">${esc(t(h, "peak_pressure"))}</div><div class="kpi-val">${fmtNum(ana.peak_pressure_bar, 1)} bar</div></div>` : ""}
            ${ana?.first_drip_s != null ? `<div class="kpi"><div class="kpi-label">${esc(t(h, "first_drip"))}</div><div class="kpi-val">${fmtNum(ana.first_drip_s, 1)} s</div></div>` : ""}
          </div>

          <div class="controls" style="margin-bottom:8px;">
            <button class="btn ${this._series.pressure ? "active" : ""}" data-series="pressure" aria-pressed="${this._series.pressure}">${esc(t(h, "pressure"))}</button>
            <button class="btn ${this._series.flow ? "active" : ""}" data-series="flow" aria-pressed="${this._series.flow}">${esc(t(h, "flow"))}</button>
            <button class="btn ${this._series.weight ? "active" : ""}" data-series="weight" aria-pressed="${this._series.weight}">${esc(
              (shot.weight || []).some((w) => w > 0.3) ? t(h, "scale") : t(h, "virtual_scale")
            )}</button>
            <button class="btn ${this._series.targets ? "active" : ""}" data-series="targets" aria-pressed="${this._series.targets}">${esc(t(h, "pressure_target"))}</button>
            <button class="btn ${this._series.resistance ? "active" : ""}" data-series="resistance" aria-pressed="${this._series.resistance}">${esc(t(h, "puck_resistance"))}</button>
            <button class="btn ${this._series.stages ? "active" : ""}" data-series="stages" aria-pressed="${this._series.stages}">${esc(t(h, "stages"))}</button>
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

          ${this._writeError ? `<div role="alert">${esc(this._writeError)}</div>` : ""}
          <div class="actions-bar">
            <div class="controls">
              ${
                this._canWrite()
                  ? `<button class="btn ${shot.shared ? "active" : ""}" id="btn-share">${esc(shot.shared ? t(h, "unshare") : t(h, "share"))}</button>
                     <button class="btn ${shot.markedAsRecipe ? "active" : ""}" id="btn-recipe" aria-pressed="${Boolean(shot.markedAsRecipe)}">★ ${esc(t(h, "recipe"))}</button>`
                  : ""
              }
              <button class="btn ${this._showStages ? "active" : ""}" id="btn-stages" aria-pressed="${this._showStages}">${esc(t(h, "stages_btn"))}</button>
              ${shot.shared ? `<button class="btn" id="btn-qr" aria-expanded="${this._showShare}">QR</button>` : ""}
            </div>
            <div class="controls">
              <button class="btn" id="btn-refresh">↻ ${esc(t(h, "refresh"))}</button>
            </div>
          </div>
        </ha-card>
      `);

      // Bind DOM events
      this.shadowRoot.getElementById("btn-latest")?.addEventListener("click", () => this._loadShotById(latestId));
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
          this._hoverIdx = this._sampleAtX(clientX - rect.left, rect.width);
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

    _drawCanvas() {
      this._drawChart();
    }

    _chartDuration() {
      return Math.max(1, this._shot?.time?.at(-1) || 30, this._compareShot?.time?.at(-1) || 0);
    }

    _sampleAtX(x, width) {
      const times = this._shot?.time || [];
      const rel = Math.max(0, Math.min(1, (x - 38) / Math.max(1, width - 38 - 40)));
      const target = rel * this._chartDuration();
      if (!times.length || target > times.at(-1)) return null;
      return times.reduce((best, time, i) =>
        Math.abs(time - target) < Math.abs(times[best] - target) ? i : best, 0);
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
      const maxT = this._chartDuration();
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
      ctx.fillStyle = this._axisColor;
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
        ctx.fillText(`${v2.toFixed(0)}${hasScale ? "g" : "ml"}`, padL + plotW + 5, y + 4);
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
            ${this._series.resistance ? `<span><i class="dot" style="background:#14b8a6"></i>${rVal} bar·s/g</span>` : ""}
          `;
        }
      } else if (readoutEl) {
        readoutEl.innerHTML = `
          <span><i class="dot" style="background:#c55bc5"></i>${esc(t(this._labels, "pressure"))}</span>
          <span><i class="dot" style="background:#5ea3f7"></i>${esc(t(this._labels, "flow"))}</span>
          <span><i class="dot" style="background:#ffc452"></i>${esc(hasScale ? t(this._labels, "scale") : t(this._labels, "virtual_scale"))}</span>
          ${cmp ? `<span class="badge">${esc(t(this._labels, "compare"))}: ${esc(nestedName(cmp.coffee) || cmp.shotId)}</span>` : ""}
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
      this._range = 30; // requested
      this._days = 30; // shown, differs from the request until its data has arrived
      this._stats = null;
      this._expanded = { roasters: false, coffees: false, profiles: false };
    }

    setConfig(config) {
      const prevRange = this._range;
      this._setConfig(config);
      const d = Number(this._config.default_days);
      if (d === 7 || d === 30 || d === 90) {
        this._range = d;
      }
      if (this._hass && this._state) {
        if (!this._cloudUnavailable() && this._range !== prevRange) {
          this._loadRange(this._range);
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

    _onEntryChanged() {
      this._requests.delete("range");
      this._stats = this._endDate = null;
      this._loadedKey = this._pendingKey = null;
      this._days = 30;
    }

    // Statistics change with a new shot or a new day, not with the machine status.
    _rangeKey() {
      const { entry_id: entry, latest_shot: latest, today_date: today } = this._state || {};
      return JSON.stringify([entry, latest?.shotId, today, this._range]);
    }

    async _onStateLoaded() {
      if (this._cloudUnavailable()) {
        this._onEntryChanged();
        return;
      }
      const key = this._rangeKey();
      if (this._range === 30 && this._state?.shot_stats) {
        this._requests.delete("range");
        this._stats = this._state.shot_stats;
        this._endDate = this._state.today_date;
        this._days = 30;
        this._loadedKey = key;
        this._pendingKey = null;
      } else if (key !== this._loadedKey && key !== this._pendingKey) {
        await this._loadRange(this._range);
      }
    }

    // A failed request keeps the shown range. The next state update tries again.
    async _loadRange(days) {
      const current = this._beginRequest("range");
      this._range = days;
      const key = this._pendingKey = this._rangeKey();
      try {
        const res = await this._ws("shot_stats", { days });
        if (!current()) return;
        if (!res?.stats) throw new Error("Missing shot statistics");
        this._stats = res.stats;
        this._days = days;
        this._endDate = res.end_date;
        this._loadedKey = key;
      } catch (err) {
        if (!current()) return;
        console.warn("[MARO StatsCard] Failed loading range:", err);
      }
      this._pendingKey = null;
      this._render();
    }

    _fillDaily(daily) {
      const byDate = new Map((daily || []).map((d) => [String(d.date).slice(0, 10), d]));
      const out = [];
      const end = this._endDate || this._state?.today_date;
      const today = end ? Date.parse(end + "T00:00:00Z") : Date.now();
      for (let i = this._days - 1; i >= 0; i--) {
        const iso = new Date(today - i * 86400000).toISOString().slice(0, 10);
        const row = byDate.get(iso);
        out.push({
          date: iso,
          recordCount: Number(row?.recordCount || 0),
          totalDose: row?.totalDose ?? null,
          totalOutput: row?.totalOutput ?? null,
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
              ? `<button class="btn" style="margin-top:6px;padding:3px 10px;font-size:0.74rem;" data-expand="${key}" aria-expanded="${this._expanded[key]}">${
                  this._expanded[key] ? "▲" : `▼ +${sorted.length - 5}`
                }</button>`
              : ""
          }
        </div>
      `;
    }

    _render() {
      const h = this._labels;
      const stats = this._stats || (this._days === 30 ? this._state?.shot_stats : null);
      if (this._cloudUnavailable()) {
        this._paint(`<style>${BASE_STYLES}</style><ha-card><div class="empty">${esc(this._cloudHint())}</div></ha-card>`);
        return;
      }
      if (!stats || !stats.daily) {
        this._paint(`<style>${BASE_STYLES}</style><ha-card><div class="empty">${esc(t(h, "loading"))}</div></ha-card>`);
        return;
      }

      const daily = this._bars = this._fillDaily(stats.daily);
      const totalShots = daily.reduce((a, b) => a + b.recordCount, 0);
      // Add up what is known. With shots but no value at all, the total is unknown.
      const total = (key) => {
        const known = daily.filter((d) => d[key] != null);
        return totalShots && !known.length ? null : known.reduce((a, b) => a + Number(b[key]), 0);
      };
      const totalDose = total("totalDose");
      const totalOut = total("totalOutput");
      const inDays = new Intl.NumberFormat(getLang(h), { style: "unit", unit: "day", unitDisplay: "long" });
      const avgDay = totalShots / Math.max(1, this._days);
      const bucket = Array.isArray(stats.coffee) && stats.coffee[0] ? stats.coffee[0] : {};

      this._paint(`
        <style>
          ${BASE_STYLES}
          .rank-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(210px, 1fr)); gap: 12px; margin-top: 12px; }
          .rank-box { background: rgba(127,127,127,0.06); border: 1px solid var(--maro-border); border-radius: 12px; padding: 12px; }
          .rank-title { font-size: 0.76rem; font-weight: 700; text-transform: uppercase; letter-spacing: 0.08em; color: var(--maro-accent-text); margin-bottom: 8px; }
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
              <h2 class="title">${esc(this._config.title || `${t(h, "shots")} & ${t(h, "coffee_used")} (${inDays.format(this._days)})`)}</h2>
            </div>
            <div class="controls">
              ${[7, 30, 90]
                .map(
                  (d) =>
                    `<button class="btn ${this._days === d ? "active" : ""}" data-days="${d}" aria-pressed="${this._days === d}">${esc(inDays.format(d))}</button>`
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
      `);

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

    _drawCanvas() {
      this._drawBars(this._bars);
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
      ctx.fillStyle = this._axisColor;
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
      const label = new Intl.DateTimeFormat(this._locale, { day: "2-digit", month: "2-digit", timeZone: "UTC" });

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
          ctx.fillStyle = this._axisColor;
          ctx.textAlign = "center";
          const date = label.format(new Date(`${d.date}T00:00:00Z`));
          ctx.fillText(date, Math.min(cx, W - ctx.measureText(date).width / 2), H - 6);
          lastLabelX = cx;
        }
      });
    }
  }

  // The editor lives outside the telemetry fragment. Power readings and polls must
  // not destroy focus, a date picker or a draft while the user is editing.
  const MORNING_STYLE = `
    .morning { margin-top: 12px; border: 1px solid var(--maro-border); border-radius: 14px;
      font-size: .9rem; line-height: 1.45; overflow-wrap: anywhere; }
    .morning [hidden] { display: none !important; }
    .morning summary { cursor: pointer; padding: 12px; font-weight: 600; }
    .morning .signal { display: inline-block; margin-left: 6px; background: rgba(128,128,128,.13);
      border: 1px solid var(--maro-border); border-radius: 14px; font-size: .82rem; padding: 2px 9px; }
    .morning .signal.on { background: rgba(43,167,105,.14); border-color: #28a86a; }
    .morning .sub { font-size: .82rem; color: var(--maro-muted); font-weight: normal; }
    .morning .headline { display: block; margin: 4px 0 0; font-size: .86rem; font-weight: normal; }
    .morning .body, .morning form { display: grid; gap: 12px; min-width: 0; grid-template-columns: minmax(0,1fr); }
    .morning .body { padding: 0 12px 12px; }
    .morning .preview { background: rgba(127,127,127,.065); border-radius: 10px; padding: 10px; container-type: inline-size; }
    .morning .guard { border-left: 3px solid var(--warning-color, #dc9c40); padding-left: 8px; margin-top: 8px; }
    .morning .week { display: grid; gap: 4px; margin: 10px 0; }
    .morning .slot, .morning .week-head { display: grid; gap: 5px; padding: 7px 8px;
      grid-template-columns: 1.3fr 1fr 1fr; align-items: center; text-align: left; }
    .morning .week-head { padding-block: 2px; font-size: .77rem; color: var(--maro-muted); }
    .morning .slot { border: 1px solid var(--maro-border); border-radius: 8px;
      min-width: 0; min-height: 40px; font: inherit; color: inherit; cursor: pointer;
      font-size: .83rem; font-variant-numeric: tabular-nums; background: var(--maro-surface); }
    .morning .slot > :last-child, .morning .week-head > :last-child { text-align: right; }
    .morning .slot > :nth-child(2), .morning .week-head > :nth-child(2) { text-align: center; }
    .morning .slot[aria-pressed="true"] { color: white; background: var(--maro-accent); border-color: var(--maro-accent-bright); }
    .morning .short-day { display: none; }
    @container (max-width: 289px) {
      .morning .short-day { display: inline; }
      .morning .full-day { display: none; }
      .morning .slot, .morning .week-head { grid-template-columns: .65fr 1fr 1fr; }
    }
    .morning .advice { font-size: .86rem; margin-top: 6px; }
    .morning .options { border-top: 1px solid var(--maro-border); }
    .morning .options > summary { padding-inline: 0; }
    .morning .options > div { display: grid; gap: 12px; min-width: 0; }
    .morning .options a { color: var(--primary-color, var(--maro-accent-bright)); }
    .morning .slot:hover { border-color: var(--maro-accent-bright); }
    .morning .history { display: flex; flex-wrap: wrap; gap: 5px; max-height: 138px; overflow: auto; }
    .morning .history span { padding: 4px 7px; background: rgba(128,128,128,.10); border-radius: 6px; font-size: .8rem; }
    .morning .pair { display: grid; grid-template-columns: repeat(auto-fit,minmax(min(100%,158px),1fr)); gap: 10px; }
    .morning label { display: grid; min-width: 0; gap: 4px; font-weight: 500; }
    .morning label.check { display: flex; align-items: center; gap: 8px; cursor: pointer; min-height: 34px; font-weight: 600; }
    .morning .sel, .morning .inp { width: 100%; min-width: 0; box-sizing: border-box; min-height: 40px; }
    .morning fieldset { border: none; padding: 0; margin: 0; min-width: 0; }
    .morning legend { padding: 0; margin-bottom: 6px; }
    .morning .days { display: grid; grid-template-columns: repeat(7,minmax(0,1fr)); gap: 3px; }
    .morning .days label { text-align: center; cursor: pointer; background: rgba(127,127,127,.08);
      font-size: .82rem; border-radius: 8px; justify-items: center; padding: 6px 0; }
    .morning input[type=checkbox] { accent-color: var(--maro-accent); width: 18px; height: 18px; margin: 0; }
    .morning :focus-visible { outline: 2px solid var(--primary-color, #509ce9); outline-offset: 2px; }
    .morning .bar { display: flex; flex-wrap: wrap; gap: 8px; align-items: center; }
    .morning .btn { min-height: 38px; }
    .morning .btn:disabled { opacity: .6; cursor: default; }
    .morning .error { color: var(--error-color, #c94444); }
    .morning .section { border-top: 1px solid var(--maro-border); padding-top: 10px; }
    .morning .notice:empty { display: none; }
  `;

  // Only suggest entities whose purpose fits this condition. An existing selection
  // remains visible even after a rename or if its integration is offline.
  function morningSources(hass, key, selected) {
    const states = hass.states || {};
    const found = [];
    for (const [id, state] of Object.entries(states)) {
      const [domain, slug] = id.split(".");
      if (!["person", "calendar", "binary_sensor", "input_boolean"].includes(domain)) continue;
      const name = state.attributes?.friendly_name || slug.replaceAll("_", " ");
      const platform = hass.entities?.[id]?.platform;
      const device = state.attributes?.device_class;
      const names = [slug, name].map(s => s.toLowerCase().replace(/[_-]/g," ").trim());
      const sensor = domain === "binary_sensor";
      const helper = domain === "input_boolean" || (sensor && !device);
      let match = false;
      if (key === "holiday") {
        match = (domain === "calendar" && (platform === "holiday" ||
          names.some(s => /feiertag|\bholidays?\b/.test(s)))) ||
          (sensor && (platform === "workday" || (!device &&
            names.some(s => /^(arbeitstag|werktag|work ?day)( sensor)?( |$)/.test(s)))));
      } else if (key === "presence") {
        match = domain === "person" || (sensor && device === "presence") ||
          (helper && names.some(s => /^(anwesenheit|anwesend|zu ?hause|daheim|presence|someone home|anyone home|jemand zu ?hause)$/.test(s)));
      } else if (key === "away") {
        match = (helper || (domain === "calendar" && platform !== "holiday")) &&
          names.some(s => /^(urlaub|ferien|vacation|abwesenheit|abwesend|away|out of office)(s?modus| mode| |$)/.test(s));
      }
      if (match) found.push({id, name});
    }
    found.sort((a,b) => a.name.localeCompare(b.name));
    if (selected && !found.some(item => item.id === selected)) {
      found.unshift({id:selected, name:states[selected]?.attributes?.friendly_name || selected, previous:true});
    }
    return found;
  }

  function morningStrings(lang) {
    return lang === "de" ? {
      title: "Morgens vorheizen", on: "Automatik an", off: "Automatik aus", learn: "Lernmodus", fixed: "Feste Startzeit",
      unconfirmed: "Status unbekannt",
      start: "Automatisch einschalten", stop: "Automatik ausschalten", confirm: "Zeitplan aktivieren",
      warning: "Die Maschine kann künftig selbstständig aufheizen. Prüfe Tage, Uhrzeit und Sperren. Andere Automationen laufen unabhängig.",
      save: "Plan speichern", saved: "Plan gespeichert. Die Automatik ist aus.", cancel: "Abbrechen",
      changed: "Der Plan wurde geändert. Bitte neu laden und prüfen.", refresh: "Neu laden",
      error: "Plan nicht bestätigt. Prüfe die Verbindung und lade den aktuellen Stand neu.",
      storage: "Speichern fehlgeschlagen. Automatik vorläufig gestoppt. Vor einem Neustart neu laden und erneut speichern.",
      blockedNow: "Aktuell gesperrt", retryCheck: "Beim geplanten Start prüft Home Assistant erneut.",
      invalid: "Wähle mindestens einen Tag und einen gültigen Zeitraum mit Anfang und Ende.",
      pending: "Änderungen noch nicht gespeichert. Die Vorschau zeigt den gespeicherten Plan.",
      saving: "Speichern schaltet die Automatik aus. Danach kannst du sie erneut aktivieren.",
      days: "An diesen Tagen darf die Maschine vorheizen", weekdays: ["Mo","Di","Mi","Do","Fr","Sa","So"],
      names: ["Montag","Dienstag","Mittwoch","Donnerstag","Freitag","Samstag","Sonntag"],
      day: "Tag", count: "Gelernt", date: "Datum", warming: "Start", offDay: "Aus", paused: "Pause", learning: "Lernt",
      today: "Heute", next: "Nächster Start", preview: "Vorschau", lead: "Wie viele Minuten vorher vorheizen?",
      how: "Für jeden Wochentag zählt der erste Kaffee zwischen 04:00 und 13:59 Uhr. Für Montag braucht es drei Montage, für Dienstag drei Dienstage und so weiter. Lernen allein startet die Maschine nie.",
      daysHelp: "Die Häkchen gelten fürs Vorheizen. Der Lernmodus erfasst auch abgewählte Tage.",
      learningOnly: "Der Lernmodus erfasst deinen ersten Kaffee auch an diesem Wochentag. Zum Vorheizen musst du den Tag im Plan auswählen.",
      importHint: "Beim ersten Einschalten können bereits geladene Cloud-Bezüge einfließen.",
      exceptions: "Feiertage, Urlaub und Anwesenheit", vacation: "Bis auf Weiteres pausieren",
      away: "Bei Urlaub automatisch pausieren", from: "Urlaub ab", through: "Bis einschließlich",
      dates: "Für eine befristete Pause trägst du nur Anfang und Ende ein. Danach gilt der Plan wieder.",
      holiday: "An Feiertagen pausieren", holidayHelp: "Ein Feiertagskalender sperrt den Start während eines Eintrags. Ein Arbeitstagssensor erlaubt ihn nur an Arbeitstagen.",
      noHoliday: "Kein passender Feiertagskalender gefunden. Feiertage gelten wie normale Wochentage. Du kannst in Home Assistant „Feiertage“ einrichten oder unten einen Zeitraum eintragen.",
      integrations: "Integrationen öffnen", previous: "Bisherige Auswahl prüfen", workday: "Arbeitstage",
      guards: "Kann Home Assistant eine ausgewählte Bedingung beim Start nicht prüfen, bleibt die Maschine aus.",
      presence: "Wer muss zu Hause sein?", none: "Nicht prüfen", missing: "Nicht verfügbar",
      first: "Erster Kaffee", spread: "Abweichung", source: "Verwendete Bezugszeiten", last: "Letzte Prüfung",
      progress: (n,min) => n < min ? n+" von "+min : n+" Bezüge",
      explanation: (day,n,min) => n < min ? "Für "+day+" "+(min-n===1?"fehlt noch ein Wert.":"fehlen noch "+(min-n)+" Werte.")+" Bis dahin bleibt die Maschine an diesem Tag aus." :
        "Die Berechnung für "+day+" nutzt nur die letzten "+n+" passenden Bezugszeiten.",
      leadHint: (time,lead,start) => "Dein erster Kaffee ist meistens um "+time+" Uhr. Mit "+lead+(lead===1?" Minute":" Minuten")+" Vorlauf wäre der Start um "+start+" Uhr.",
      history: "Wir sortieren die Uhrzeiten der letzten acht Wochen und nehmen die Mitte. So fällt ein einzelner später Kaffee kaum ins Gewicht. Weichen die Zeiten typischerweise um mehr als 30 Minuten ab oder liegt der letzte passende Bezug über 21 Tage zurück, bleibt die Maschine aus.",
      seed: "Mit * markierte Zeiten stammen aus der Cloud. Frühere Kalenderdaten sind dafür unbekannt.",
      reset: "Lernen zurücksetzen", resetConfirm: "Alle gelernten Zeiten löschen und die Automatik ausschalten? Bei aktivem Lernmodus zählen ab jetzt nur neue Bezüge. Die Cloud-Bibliothek bleibt erhalten.",
      resetDone: "Lerndaten gelöscht. Automatik aus. Frühere Bezüge werden nicht erneut importiert.",
      ready: "Geplant", previewOnly: "Nur Vorschau", waiting: "Wartet auf Muster",
      reasons: {
        vacation: "Urlaub", day_off: "Vorheizen für diesen Tag aus", unknown: "Sperrbedingung nicht verfügbar",
        holiday: "Feiertag oder arbeitsfrei", absent: "Anwesenheitsbedingung nicht erfüllt", plug: "Steckdose nicht eingeschaltet",
        updating: "Die Maschine installiert gerade ein Update",
        brewed: "Heute schon gebrüht", not_sleeping: "Maschine nicht im Standby", changed: "Maschine geändert",
        few: "Lernt noch", stale: "Keine passenden Bezüge seit über 21 Tagen",
        irregular: "Abweichung über 30 Minuten", early: "Start vor 04:00 Uhr", passed: "Zeit verstrichen",
        sent: "Vorheizen angefordert", reserved: "Start reserviert", failed: "Befehl nicht bestätigt", skipped: "Start abgebrochen",
      },
    } : {
      title: "Morning preheat", on: "Auto on", off: "Auto off", learn: "Learning mode", fixed: "Fixed start time",
      unconfirmed: "Status unknown",
      start: "Enable automatic start", stop: "Turn off automatic start", confirm: "Activate schedule",
      warning: "The machine can heat up automatically. Check the days, time and exclusions. Other automations run independently.",
      save: "Save plan", saved: "Plan saved. Automatic start is off.", cancel: "Cancel",
      changed: "This plan changed. Reload and review it.", refresh: "Reload",
      error: "Plan unconfirmed. Check the connection and reload the current settings.",
      storage: "Save failed. Automatic start is temporarily stopped. Reload and save again before restarting.",
      blockedNow: "Currently blocked", retryCheck: "Home Assistant will check again at the scheduled time.",
      invalid: "Select at least one day and enter both dates in order or leave both blank.",
      pending: "Unsaved changes. The preview shows the saved plan.",
      saving: "Saving turns automatic start off. You can enable it again afterwards.",
      days: "Allow preheating on these days", weekdays: ["Mon","Tue","Wed","Thu","Fri","Sat","Sun"],
      names: ["Monday","Tuesday","Wednesday","Thursday","Friday","Saturday","Sunday"],
      day: "Day", count: "Learned", date: "Date", warming: "Start", offDay: "Off", paused: "Paused", learning: "Learning",
      today: "Today", next: "Next start", preview: "Preview", lead: "How many minutes before your first coffee?",
      how: "Each weekday learns from its own first coffees between 04:00 and 13:59. Monday needs three Mondays, Tuesday needs three Tuesdays, and so on. Learning alone never starts the machine.",
      daysHelp: "Learning continues on unchecked days. Check a day to allow preheating.",
      learningOnly: "Learning still records your first coffee on this day. Select the day in your plan to allow preheating.",
      importHint: "When learning is first enabled it can use already cached cloud shots.",
      exceptions: "Holidays, vacation and presence", vacation: "Pause until further notice",
      away: "Pause automatically during vacations", from: "Vacation from", through: "Through (inclusive)",
      dates: "For a temporary pause, enter just the start and end dates. The schedule resumes after the end date.",
      holiday: "Skip public holidays", holidayHelp: "A holiday calendar blocks starts during events. A Workday sensor allows starts only on workdays.",
      noHoliday: "No matching holiday calendar found. Holidays follow the usual schedule. Add Holidays in Home Assistant or enter a date range below.",
      integrations: "Open integrations", previous: "Check previous selection", workday: "Workdays",
      guards: "If Home Assistant cannot check a selected condition at start time, the machine stays off.",
      presence: "Only preheat when home", none: "Do not check", missing: "Unavailable",
      first: "First coffee", spread: "Deviation", source: "Shot times used", last: "Last check",
      progress: (n,min) => n < min ? n+" of "+min : n+" shots",
      explanation: (day,n,min) => n < min ? day+" needs "+(min-n)+" more "+(min-n===1?"shot.":"shots.")+" The machine stays off that day until then." :
        day+" uses only the last "+n+" matching mornings.",
      leadHint: (time,lead,start) => "Your typical first coffee is at "+time+". With a "+lead+"-minute lead, preheating would start at "+start+".",
      history: "The estimate uses the median first shot from the last eight weeks. A median absolute deviation above 30 minutes or no matching shot in 21 days prevents a start.",
      seed: "Times marked * come from the cloud. Past calendar exclusions are unknown for those shots.",
      reset: "Reset learning", resetConfirm: "Clear all learned times and turn off automatic start? Learning will use only new shots. The cloud library is preserved.",
      resetDone: "Learning reset. Automatic start is off. Past shots will not be imported again.",
      ready: "Scheduled", previewOnly: "Preview only", waiting: "Waiting for a pattern",
      reasons: {
        vacation: "Vacation", day_off: "Preheating off for this day", unknown: "Condition unavailable",
        holiday: "Holiday or non-workday", absent: "Selected presence is away", plug: "Plug is not on",
        updating: "The machine is installing an update",
        brewed: "Already brewed", not_sleeping: "Machine is not asleep", changed: "Machine changed",
        few: "Still learning", stale: "No matching shots in the last 21 days",
        irregular: "Deviation over 30 minutes", early: "Start before 04:00", passed: "Time passed",
        sent: "Preheat requested", reserved: "Start reserved", failed: "Command unconfirmed", skipped: "Start cancelled",
      },
    };
  }

  class MorningPanel {
    constructor(card, root, lang) {
      this.card = card;
      this.root = root;
      this.entry = card._state.entry_id;
      this.lang = lang;
      this.l = morningStrings(lang);
      this.weekday = null;
      // Weekday and month names must match the language of the labels.
      this.locale = card._locale.toLowerCase().startsWith(lang) ? card._locale : lang;
      this.date = new Intl.DateTimeFormat(this.locale, { weekday: "short", month: "short", day: "numeric", timeZone: "UTC" });
      this.root.innerHTML = `<details class="morning"><summary><span>${this.l.title}</span>
        <span id="armed" class="signal"></span><span class="headline" id="headline"></span></summary>
        <div class="body"><div id="controls" class="bar"></div>
        <div role="status" class="notice" id="notice"></div>
        <div class="preview" id="preview"></div>
        <div id="settings"></div></div></details>`;
      this.el = id => this.root.querySelector("#" + id);
      this.root.querySelector("details").ontoggle = e => {
        if (e.target.open) {
          if (!this.dirty || !this.root.querySelector("form")) this.form();
          this.refresh();
        }
        else this.cancelConfirm();
      };
      this.root.onclick = e => {
        const button = e.target.closest("button");
        if (button?.dataset.action) this.action(button.dataset.action);
        if (button?.dataset.day != null) {
          this.weekday = Number(button.dataset.day);
          this.showAnalysis();
        }
      };
    }

    fmt(day) { return this.date.format(new Date(day + "T12:00:00Z")); }
    weekdayOf(day) { return (new Date(day + "T12:00:00Z").getUTCDay() + 6) % 7; }

    update(plan) {
      if (this.busy || !plan) return;
      const recovered = this.uncertain;
      this.uncertain = false;
      if (this.dirty && this.plan?.revision !== plan.revision) {
        this.el("armed").textContent = plan.enabled ? this.l.on : this.l.off;
        this.el("armed").classList.toggle("on", plan.enabled);
        this.notice(this.l.changed, true);
        this.confirm = "";
        this.el("headline").textContent = this.l.changed;
        this.stale = true;
        this.buttons(plan.enabled);
        return;
      }
      const rebuild = this.plan?.revision !== plan.revision;
      this.plan = plan;
      if (rebuild) {
        this.confirm = "";
        if (this.root.querySelector("details").open) this.form();
        else this.el("settings").replaceChildren();
      }
      if (rebuild || recovered) this.buttons(plan.enabled);
      // A failed action stays blocked until the user reloads the plan. A missed poll does not.
      if (recovered && !this.stale) this.notice("");
      const l = this.l;
      const today = plan.days[0];
      const current = this.weekdayOf(today.day);
      // Once this morning has finished, show the next occurrence of this weekday.
      const done = plan.recorded_today || plan.last?.day === today.day || ["passed","brewed"].includes(today.block);
      const upcoming = plan.days.slice(done ? 1 : 0, done ? 8 : 7);
      const first = upcoming.find(d => d.time && !d.block);
      this.week = [];
      for (const d of upcoming) this.week[this.weekdayOf(d.day)] = d;
      this.weekday ??= current;
      this.el("armed").textContent = plan.enabled ? l.on : l.off;
      this.el("armed").classList.toggle("on", plan.enabled);
      const nextAllowed = upcoming.find(d => d.block !== "day_off");
      const caption = first ? `${plan.enabled ? l.next : l.preview} · ${this.fmt(first.day)} ${first.time}` :
        (l.reasons[nextAllowed?.block] || l.waiting);
      this.el("headline").textContent = (plan.settings.learn ? l.learn + " · " : "") + caption +
        (today.guard ? " · " + l.blockedNow + " · " + l.reasons[today.guard] : "");
      if (!this.el("week")) {
        this.el("preview").innerHTML = `<div class="sub">${l.preview} · ${esc(plan.zone)}</div>
          <div class="week" id="week" role="group" aria-label="${l.preview}">
          <div class="week-head" aria-hidden="true"><span>${l.day}</span><span id="column"></span><span>${l.warming}</span></div>
          ${l.names.map((_,i) => `<button type="button" data-day="${i}" class="slot"></button>`).join("")}</div>
          <div id="analysis"></div>`;
      }
      this.el("column").textContent = plan.settings.learn ? l.count : l.date;
      this.el("week").querySelectorAll("button").forEach((button, i) => {
        const day = this.week[i];
        const date = new Date(day.day + "T12:00:00Z");
        const progress = plan.settings.learn ? l.progress(day.count,plan.minimum_samples ?? 3) :
          date.toLocaleDateString(this.locale, { month:"numeric", day:"numeric", timeZone:"UTC" });
        const slot = !day.block ? day.time : day.block === "day_off" ? l.offDay :
          day.block === "few" ? l.learning : l.paused;
        const title = this.fmt(day.day) + " · " + (plan.settings.learn ? progress + " · " : "") +
          (l.reasons[day.block] || day.time || "—") +
          (day.guard ? " · " + l.blockedNow + " · " + l.reasons[day.guard] : "");
        button.title = title;
        button.setAttribute("aria-label", title);
        button.innerHTML = `<span><span class="full-day">${l.names[i]}</span><span class="short-day">${l.weekdays[i]}</span></span>
          <span>${esc(progress)}</span><strong>${esc(slot)}</strong>`;
      });
      this.showAnalysis();
    }

    showAnalysis() {
      const l = this.l, p = this.plan, day = this.week[this.weekday];
      const reset = this.root.querySelector('[data-action="reset"]');
      if (reset) reset.textContent = l.reset + " (" + (p.sample_count ?? 0) + ")";
      if (this.el("seedHelp")) this.el("seedHelp").hidden = !p.can_seed;
      this.el("week").querySelectorAll("button").forEach((button, i) =>
        button.setAttribute("aria-pressed", String(i === this.weekday)));
      const learned = p.settings.learn;
      const samples = day.samples || [];
      const last = p.last;
      const details = this.el("analysis");
      const before = details.querySelector("details");
      const hasCloud = samples.some(s => p.seeded.includes(s.day));
      const explanation = day.block === "day_off" ? l.learningOnly :
        day.time && !day.block ? l.leadHint(day.median, p.settings.lead, day.time) :
        l.explanation(l.names[this.weekday],day.count,p.minimum_samples ?? 3);
      const html = `<div aria-live="polite"><strong>${this.fmt(day.day)}</strong> · ${esc(l.reasons[day.block] || (p.enabled ? l.ready : l.previewOnly))}
        ${learned ? `<div class="advice">${esc(explanation)}</div>` : !day.block ? " · " + esc(day.time) : ""}</div>
        ${day.guard ? `<div class="guard">${l.blockedNow} · ${esc(l.reasons[day.guard])}<br>${l.retryCheck}</div>` : ""}
        ${learned && samples.length ? `<details><summary>${l.source} (${samples.length})</summary>
          <div class="history">${samples.map(s => `<span>${this.fmt(s.day)} · ${esc(s.time)}${p.seeded.includes(s.day)?"*":""}</span>`).join("")}</div>
          ${day.count >= (p.minimum_samples ?? 3) ? `<p>${l.first} <strong>${esc(day.median)}</strong> · ${l.spread} ${esc(day.spread?.toLocaleString(this.locale))} min</p>` : ""}
          <p class="sub">${l.history} ${hasCloud ? l.seed : ""}</p></details>` : ""}
        ${last ? `<div class="sub">${l.last} · ${this.fmt(last.day)} ${esc(last.time)} · ${esc(l.reasons[last.result])}</div>` : ""}`;
      if (html === this.lastAnalysis && details.childElementCount) return;
      this.lastAnalysis = html;
      const open = before?.open;
      const restoreFocus = before?.contains(this.card.shadowRoot.activeElement);
      details.innerHTML = html;
      if (open && learned && samples.length) details.querySelector("details").open = true;
      if (restoreFocus) details.querySelector("summary")?.focus();
    }

    form() {
      const l = this.l, cfg = this.plan.settings;
      const states = this.card._hass.states || {};
      const check = (key, label) => `<label class="check"><input name="${key}" type="checkbox" ${cfg[key]?"checked":""}>${label}</label>`;
      const input = (key, label, type, bounds = "") =>
        `<label>${label}<input class="inp" type="${type}" name="${key}" value="${esc(cfg[key])}" ${bounds}></label>`;
      const entity = key => {
        const choices = morningSources(this.card._hass,key,cfg[key]);
        if (!choices.length) {
          return key === "holiday" ? `<div><strong>${l.holiday}</strong><div class="sub">${l.noHoliday}
            <a href="/config/integrations">${l.integrations}</a></div></div>` : "";
        }
        const options = choices.map(({id,name,previous}) => {
          const duplicate = choices.some(item => item.name === name && item.id !== id);
          const hint = !states[id] ? l.missing : previous ? l.previous :
            key === "holiday" && id.startsWith("binary_sensor.") ? l.workday : "";
          const label = name + (duplicate ? " · " + id : "") + (hint ? " · " + hint : "");
          return `<option value="${esc(id)}" ${cfg[key] === id ? "selected" : ""}>${esc(label)}</option>`;
        });
        return `<div><label>${l[key]}<select class="sel" name="${key}"><option value="">${l.none}</option>
          ${options.join("")}</select></label>${key === "holiday" ? `<div class="sub">${l.holidayHelp}</div>` : ""}</div>`;
      };
      const hasExceptions = cfg.away || cfg.presence || cfg.holiday || cfg.vacation || cfg.from_date;
      this.card._paint(`<form class="section">
        <div>${check("learn", l.learn)}
        <div class="sub">${l.how} <span id="seedHelp" ${this.plan.can_seed ? "" : "hidden"}>${l.importHint}</span></div></div>
        <div id="fixedTime">${input("time",l.fixed,"time",'required min="04:00" max="13:59"')}</div>
        <div id="leadTime">${input("lead",l.lead,"number",'required min="1" max="60"')}</div>
        <fieldset><legend>${l.days}</legend><div class="days">${l.weekdays.map((wd,i)=>
          `<label>${wd}<input type="checkbox" name="days" value="${i}" ${cfg.days.includes(i)?"checked":""}></label>`
        ).join("")}</div><div class="sub" id="daysHelp">${l.daysHelp}</div></fieldset>
        <details class="options" ${hasExceptions ? "open" : ""}><summary>${l.exceptions}</summary><div>
          ${entity("presence")}${entity("holiday")}
          <div class="section"><strong>${l.reasons.vacation}</strong>
            ${check("vacation",l.vacation)}<div class="sub">${l.dates}</div></div>
          <div class="pair">${input("from_date",l.from,"date")}${input("through_date",l.through,"date")}</div>
          ${entity("away")}
          <div class="sub">${l.guards}</div>
        </div></details>
        <div class="sub">${l.saving}</div>
        <div class="bar"><button type="submit" class="btn active">${l.save}</button>
        <button type="button" class="btn" data-action="reset">${l.reset} (${esc(this.plan.sample_count ?? 0)})</button></div>
        <div role="status" class="notice" id="formMsg"></div>
      </form>`, this.el("settings"), false);
      const form = this.root.querySelector("form");
      const mode = () => {
        const learn = form.elements.learn.checked;
        this.el("fixedTime").hidden = form.elements.time.disabled = learn;
        this.el("leadTime").hidden = form.elements.lead.disabled = !learn;
        this.el("daysHelp").hidden = !learn;
      };
      mode();
      form.oninput = () => {
        mode();
        this.dirty = true;
        this.cancelConfirm();
        this.el("formMsg").textContent = l.pending;
      };
      form.onsubmit = e => {
        e.preventDefault();
        const values = Object.fromEntries(new FormData(form));
        const settings = {...cfg, ...values, learn: form.elements.learn.checked, vacation: form.elements.vacation.checked,
          days: Array.from(form.querySelectorAll('[name="days"]:checked'), el=>Number(el.value)),
          lead: Number(values.lead ?? cfg.lead)};
        if (!settings.days.length || Boolean(settings.from_date) !== Boolean(settings.through_date) || settings.from_date > settings.through_date) {
          this.el("formMsg").textContent = l.invalid;
          return;
        }
        this.send("save", settings);
      };
    }

    notice(text, error = false) {
      this.el("notice").textContent = text;
      this.el("notice").classList.toggle("error", error);
    }

    buttons(enabled) {
      const l = this.l;
      const cfg = this.plan.settings;
      const schedule = (cfg.learn ? l.learn + " · −" + cfg.lead + " min" : l.fixed + " · " + cfg.time) +
        " · " + cfg.days.map(d => l.weekdays[d]).join(", ") + " · " + this.plan.zone;
      const btn = (action, text, active=false, disabled=false) =>
        `<button type="button" class="btn ${active?"active":""}" id="morning-${action}" data-action="${action}" data-return="morning-read" ${disabled?"disabled":""}>${text}</button>`;
      this.card._paint(this.confirm ?
        `<div>${this.confirm === "enable" ? `<strong>${esc(schedule)}</strong><br>${l.warning}` : l.resetConfirm}</div>${btn("cancel",l.cancel)}${btn("confirm",this.confirm === "enable" ? l.confirm : l.reset,true)}` :
        (enabled || this.uncertain ? btn("disable",l.stop,true) : btn("enable",l.start,false,this.dirty || this.stale)) + btn("read",l.refresh),
        this.el("controls"));
    }

    cancelConfirm() {
      this.confirm = "";
      this.buttons(this.plan.enabled);
    }

    action(action) {
      if (this.busy) return;
      if (action === "enable" || action === "reset") {
        this.confirm = action;
        this.buttons(this.plan.enabled);
        this.el("controls").querySelector("button").focus();
      } else if (action === "cancel") {
        this.cancelConfirm();
        this.el("controls").querySelector("button:not(:disabled)")?.focus();
      } else {
        this.send(action === "confirm" ? this.confirm : action);
      }
    }

    async refresh() {
      if (!this.busy && this.card.isConnected) await this.send("read", null, true);
    }

    async send(action, settings = null, background = false) {
      if (this.busy || !action || (this.stale && !["disable","read"].includes(action))) return;
      if (!background) {
        this.busy = true;
        this.root.querySelector(".body").inert = true;
      }
      const token = this.token = Symbol();
      try {
        const plan = await this.card._hass.callWS({type: DOMAIN + "/morning", entry_id: this.entry,
          action, revision: this.plan.revision, ...(settings ? {settings} : {})});
        if (this.token !== token || this.card._morning !== this || this.card._state?.entry_id !== this.entry) return;
        this.busy = false;
        if (!background) {
          this.uncertain = false;
          this.dirty = this.stale = false;
          this.confirm = "";
          this.plan = null;
          this.notice(action === "save" ? this.l.saved : action === "reset" ? this.l.resetDone : "");
        }
        this.card._state.morning = this.bootstrap = plan;
        this.update(plan);
        if (!background) {
          this.root.querySelector(".body").inert = false;
          this.el("controls").querySelector("button:not(:disabled)")?.focus();
        }
      } catch (err) {
        if (this.token !== token) return;
        const message = err?.message?.includes("not persisted") ? this.l.storage :
          err?.message?.includes("Plan changed") ? this.l.changed : this.l.error;
        this.notice(message, true);
        if (!background) {
          if (this.el("formMsg")) this.el("formMsg").textContent = message;
          this.stale = true;
        }
        this.uncertain = true;
        this.el("armed").textContent = this.l.unconfirmed;
        this.el("armed").classList.remove("on");
        this.el("headline").textContent = this.l.refresh;
        this.cancelConfirm();
      } finally {
        if (this.token === token) {
          this.busy = false;
          this.root.querySelector(".body").inert = false;
          if (!background && this.uncertain) this.el("morning-read").focus();
        }
      }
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
      this._plugError = "";
      this._lastPlugStamp = "";
      this._frame = null; // markup on screen
      this._parts = {}; // markup of the parts that change on their own
      this._tray = null; // cup tray target chosen here, until the machine reports it
      this._trayTimer = null;
    }

    connectedCallback() {
      super.connectedCallback();
      this._morningTimer = setInterval(() => this._morning?.refresh(), 60000);
      this._morning?.refresh();
    }

    disconnectedCallback() {
      super.disconnectedCallback();
      clearInterval(this._morningTimer);
    }

    _onEntryChanged() {
      this._cloudBusy = false;
      this._cloudError = false;
      this._localBusy = false;
      this._localError = this._plugError = "";
      clearTimeout(this._trayTimer);
      this._morning = this._frame = this._tray = this._trayTimer = null;
    }

    getCardSize() {
      return 5;
    }

    getGridOptions() {
      return { columns: "full", min_columns: 6 };
    }

    async _setCloud(enabled) {
      const entryId = this._state?.entry_id;
      if (!entryId || this._cloudBusy || !this._state.cloud_configured || !this._hass?.user?.is_admin) return;
      const current = this._beginRequest("cloud");
      this._cloudBusy = true;
      this._cloudError = false;
      this._render();
      try {
        const result = await this._ws("set_cloud", {enabled});
        if (!current()) return;
        if (result?.enabled !== enabled) throw new Error("Unconfirmed state");
        window.dispatchEvent(new CustomEvent("maro-cloud-changed", {detail:{entryId, source:this}}));
        await this._fetchBootstrap();
        if (current()) this._cloudError = this._state?.cloud_enabled !== enabled;
      } catch {
        if (!current()) return;
        this._cloudError = true;
        await this._fetchBootstrap();
      } finally {
        if (current()) {
          this._cloudBusy = false;
          this._render();
          this.shadowRoot.getElementById("btn-cloud")?.focus({preventScroll:true});
        }
      }
    }

    // The heater entities exist from firmware 2.2.2 on.
    _heaterStates() {
      const { entities, states } = this._hass || {};
      const entry = this._state?.entry_id;
      if (!this._heaterIds || this._heaterIds.entities !== entities || this._heaterIds.entry !== entry) {
        const found = findEntities(this._hass, DOMAIN, (device) => !device || device.config_entries.includes(entry));
        this._heaterIds = {
          entities, entry,
          progress: found["sensor.preheat_progress"]?.[0],
          tray: found["number.cup_tray_temperature"]?.[0],
        };
      }
      return { progress: states?.[this._heaterIds.progress], tray: states?.[this._heaterIds.tray] };
    }

    _progressHtml(local) {
      const value = Number.parseFloat(this._heaterStates().progress?.state);
      if (local?.status !== "preheating" || !Number.isFinite(value)) return "";
      const h = this._labels;
      const percent = Math.round(Math.min(100, Math.max(0, value)));
      return `<div class="heat-row"><span class="kpi-label">${esc(t(h, "preheat_progress"))}</span><strong>${percent} %</strong></div>
        <div class="heat-bar" role="progressbar" aria-label="${esc(t(h, "preheat_progress"))}" aria-valuemin="0" aria-valuemax="100" aria-valuenow="${percent}">
          <div style="width:${percent}%"></div></div>`;
    }

    // The machine treats 30 °C and below as off and then reports 0.
    _trayText(value) {
      return value == null ? "–" : value <= CUP_TRAY_OFF ? t(this._labels, "off") : `${value} °C`;
    }

    _trayHtml(local, disabled) {
      const state = this._heaterStates().tray;
      if (!state || state.state === "unavailable") return "";
      const reported = Number.parseFloat(state.state);
      const value = this._tray ?? (Number.isFinite(reported) ? Math.round(reported) : null);
      const h = this._labels;
      const hint = Number.isFinite(reported) ? "" : t(h, local?.status === "sleeping" ? "tray_asleep" : "tray_unknown");
      return `<div class="heat-row"><label class="kpi-label" for="rng-tray">${esc(t(h, "cup_tray"))}</label><output id="out-tray" for="rng-tray">${esc(this._trayText(value))}</output></div>
        <input type="range" id="rng-tray" min="${CUP_TRAY_OFF}" max="${esc(state.attributes?.max ?? 55)}" step="1" value="${Math.max(CUP_TRAY_OFF, value ?? 0)}" aria-valuetext="${esc(this._trayText(value))}" ${disabled}/>
        ${hint ? `<div class="connection-hint">${esc(hint)}</div>` : ""}`;
    }

    // Arrow keys report every step. Send the value once it stays the same for a moment.
    _setTray(value) {
      clearTimeout(this._trayTimer);
      this._tray = value;
      this._trayTimer = setTimeout(() => this._sendTray(this._heaterIds.tray, value), 600);
    }

    async _sendTray(entity, value) {
      const current = this._beginRequest("tray");
      this._trayTimer = null;
      this._localError = "";
      let sent = false;
      try {
        await this._hass.callService("number", "set_value", { entity_id: entity, value: value <= CUP_TRAY_OFF ? 0 : value });
        sent = true;
      } catch (err) {
        if (current()) this._localError = err?.message || String(err);
      }
      if (!current()) return;
      this._requests.delete("tray");
      if (!this._trayTimer) this._releaseTray(!sent);
      this._render();
    }

    // Go back to the reported value. In standby the machine keeps a new target but reports none, so go on showing it.
    _releaseTray(failed = false) {
      if (this._trayTimer || this._requests.has("tray")) return;
      if (failed || Number.isFinite(Number.parseFloat(this._heaterStates().tray?.state))) this._tray = null;
    }

    _computePlugStamp() {
      const h = this._hass;
      const swEntity = this._config.power_switch || this._state?.smart_plug?.switch_entity;
      const pwEntity = this._config.power_sensor || this._state?.smart_plug?.power_entity;
      const sw = swEntity ? h?.states?.[swEntity]?.state ?? "" : "";
      const pw = pwEntity ? h?.states?.[pwEntity]?.state ?? "" : "";
      const { progress, tray } = this._heaterStates();
      return `${swEntity || ""}:${sw}|${pwEntity || ""}:${pw}|${progress?.state}|${tray?.state}`;
    }

    _onHassUpdate() {
      if (!this._state) return;
      const plugStamp = this._computePlugStamp();
      if (plugStamp !== this._lastPlugStamp) {
        this._lastPlugStamp = plugStamp;
        this._releaseTray();
        this._render();
      }
    }

    _connectionHtml(local) {
      if (!local?.connection_mode) return "";
      const h = this._labels;
      const live = local.connection_mode === "sse";
      const offline = !local.available || local.connection_mode === "offline";
      const api = local.api_version === "legacy" ? t(h, "local_classic") :
        Number.isInteger(local.api_version) ? "API v" + local.api_version : "";
      const parts = [api];
      if (local.app_version) parts.push("App " + local.app_version);
      if (local.os_version) parts.push("OS " + local.os_version);
      let hint = "";
      if (offline) {
        hint = t(h, local.last_error_type === "certificate" ? "local_repair" :
          [101, 113].includes(local.last_error_errno) ? "local_unreachable" : "local_wait");
      } else if (["ready","downloading","installing"].includes(local.update_state)) {
        hint = t(h, "update_" + local.update_state);
      } else if (!live && local.stream_error && !["python_version","no_pin"].includes(local.stream_error)) {
        hint = t(h, "local_retry");
      }
      return `<div class="connection">
        <span class="badge ${offline ? "warn" : live ? "ok" : ""}">${esc(t(h, offline ? "local_offline" : live ? "local_live" : "local_poll"))}</span>
        <span>${esc(parts.filter(Boolean).join(" · "))}</span>
        ${hint ? `<div class="connection-hint" role="status">${esc(hint)}</div>` : ""}
      </div>`;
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
      const current = this._beginRequest("local");
      this._localBusy = true;
      this._localError = "";
      this._render();
      try {
        await this._callService(service, data);
        if (current()) await this._fetchBootstrap();
      } catch (err) {
        if (current()) this._localError = err?.message || String(err);
      } finally {
        if (current()) {
          this._localBusy = false;
          this._render();
        }
      }
    }

    async _togglePlug() {
      const entity = this._config.power_switch || this._state?.smart_plug?.switch_entity;
      if (!["on", "off"].includes(this._hass?.states?.[entity]?.state)) return;
      const current = this._beginRequest("plug");
      this._plugError = "";
      try {
        await this._hass.callService(entity.split(".")[0], "toggle", { entity_id: entity });
      } catch (err) {
        if (current()) this._plugError = err?.message || String(err);
      }
      if (current()) this._render();
    }

    _ringSvg(value, max, label) {
      const pct = Math.min(1, Math.max(0, value / Math.max(1, max)));
      const r = 34;
      const circ = 2 * Math.PI * r;
      const offset = circ * (1 - pct);
      const color = pct >= 1 ? "#ef4444" : pct >= 0.75 ? "#f59e0b" : "#22c55e";
      return `
        <div class="ring-card">
          <svg width="48" height="48" viewBox="0 0 86 86" aria-hidden="true">
            <circle cx="43" cy="43" r="${r}" fill="none" stroke="rgba(128,128,128,0.18)" stroke-width="7"/>
            <circle cx="43" cy="43" r="${r}" fill="none" stroke="${color}" stroke-width="7"
              stroke-dasharray="${circ.toFixed(1)}" stroke-dashoffset="${offset.toFixed(1)}"
              stroke-linecap="round" transform="rotate(-90 43 43)"/>
          </svg>
          <div><div class="kpi-label">${esc(label)}</div>
            <strong>${esc(value)}</strong> <span class="ring-limit">/ ${esc(max)}</span>
          </div>
        </div>
      `;
    }

    _render() {
      this._lastPlugStamp = this._computePlugStamp();
      const h = this._labels;
      const lang = getLang(h);
      const machines = this._state?.machines || [];
      const local = this._state?.local || null;
      const hasLocal = Boolean(this._state?.local_enabled && local);
      const m = !this._cloudUnavailable() && machines.length ? machines[0] : null;
      const linked = this._state?.cloud_configured ?? this._state?.cloud_enabled;
      const enabled = this._state?.cloud_enabled;
      const available = enabled && this._state?.cloud_available !== false;

      if (!m && !hasLocal && !linked) {
        this._morning = this._frame = null;
        this._paint(`<style>${BASE_STYLES}</style><ha-card><div class="empty">${esc(t(h, "loading"))}</div></ha-card>`);
        return;
      }

      const swEntity = this._config.power_switch || this._state?.smart_plug?.switch_entity;
      const pwEntity = this._config.power_sensor || this._state?.smart_plug?.power_entity;
      const swState = swEntity && this._hass?.states?.[swEntity];
      const pwState = pwEntity && this._hass?.states?.[pwEntity];
      const isOn = swState?.state === "on";
      const plugKnown = isOn || swState?.state === "off";
      const watts = pwState && Number.isFinite(Number(pwState.state))
        ? `${fmtNum(pwState.state, 0)} ${pwState.attributes?.unit_of_measurement || "W"}`
        : null;

      const smartPlugHtml =
        swState || pwState
          ? `<div class="plug-bar">
              ${
                swState
                  ? `<button class="btn ${isOn ? "active" : ""}" id="btn-plug" ${plugKnown ? "" : 'aria-disabled="true"'}>⏻ ${esc(
                      t(h, !plugKnown ? "power_unavailable" : isOn ? "power_on" : "power_off")
                    )}</button>`
                  : ""
              }
              ${watts ? `<span class="badge gold">⚡ ${esc(watts)}</span>` : ""}
              ${this._plugError ? `<div role="alert" class="local-err">${esc(this._plugError)}</div>` : ""}
            </div>`
          : "";

      const statusLabel = hasLocal
        ? local.available && local.status
          ? I18N[lang]?.status_map?.[local.status] || local.status
          : t(h, "local_offline")
        : "";
      const statusBadgeClass = hasLocal ? this._statusBadgeClass(local) : "";
      // A running request must not take focus away, so it only marks the controls.
      const unreachable = !local?.available || local.status === "unknown" || local.update_state === "installing";
      const localDisabled = unreachable ? "disabled" : this._localBusy ? 'aria-disabled="true"' : "";

      const localControl = (parts) => hasLocal
        ? `<div class="local-panel">
            ${this._connectionHtml(local)}
            <div class="local-top">
              <div class="controls">
                <button class="btn ${local.is_awake ? "active" : ""}" id="btn-preheat" ${localDisabled}>🔥 ${esc(t(h, "preheat"))}</button>
                <button class="btn ${local.available && local.is_awake === false ? "active" : ""}" id="btn-sleep" ${localDisabled}>🌙 ${esc(t(h, "sleep"))}</button>
              </div>
              ${
                local.active_profile
                  ? `<span class="badge">${esc(String(local.active_profile.mode || "").toUpperCase())}</span>`
                  : ""
              }
            </div>
            ${
              local.available && local.profiles_available === false
                ? `<div class="connection-hint" role="status">${esc(t(h, "profiles_retry"))}</div>`
                : local.profiles && local.profiles.length
                ? `<div class="profile-row">
                    <label class="kpi-label" for="sel-local-profile">${esc(t(h, "active_profile"))}</label>
                    <select class="sel" id="sel-local-profile" style="width:100%;" ${localDisabled}>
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
            <div id="progress">${parts.progress || ""}</div>
            <div id="tray">${parts.tray || ""}</div>
            ${this._localError ? `<div class="local-err" role="alert">${esc(this._localError)}</div>` : ""}
          </div>`
        : "";

      const kickerDetail = m
        ? `#${String(m.machine_id).slice(-4)}`
        : local?.host
        ? `${t(h, "local_api")} · ${local.host}`
        : "";

      const cloudStatus = !linked ? "cloud_missing" : !enabled ? "cloud_off" : available ? "cloud_on" : "cloud_offline";
      const cloudInfo = !linked ? "cloud_not_connected" : !enabled ? "cloud_idle" : available ? "cloud_sync" : "cloud_unreachable";
      const cloudControl = !this._hass?.user?.is_admin ? "" : linked
        ? `<button type="button" class="btn" id="btn-cloud" ${this._cloudBusy ? 'aria-disabled="true"' : ""}>
            ${this._cloudBusy ? "…" : esc(t(h, enabled ? "cloud_pause" : "cloud_resume"))}
          </button>`
        : `<a class="btn" href="/config/integrations/integration/${DOMAIN}">${esc(t(h,"cloud_setup"))}</a>`;
      const cloudHtml = this._state?.cloud_configured == null ? "" : `<div class="cloud-panel">
        <div><strong>MARO Cloud</strong> <span class="badge ${available ? "ok" : enabled ? "warn" : ""}" role="status">${esc(t(h,cloudStatus))}</span>
        <div class="cloud-info">${esc(t(h,cloudInfo))}</div></div>${cloudControl}
        ${this._cloudError ? `<div role="alert" class="local-err">${esc(t(h,"cloud_error"))}</div>` : ""}
      </div>`;
      const firmwareKnown = Boolean(m?.version && m.latest_changelog_version);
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

      const styles = `
        <style>
          ${BASE_STYLES}
          .rings { display: grid; grid-template-columns: repeat(auto-fit, minmax(min(145px, 100%), 1fr)); gap: 8px; margin-bottom: 10px; }
          .ring-card {
            display: flex; align-items: center; gap: 8px;
            padding: 6px 8px; border-radius: 12px; font-variant-numeric: tabular-nums;
            background: rgba(127,127,127,0.06); border: 1px solid var(--maro-border);
          }
          .ring-card svg { flex: none; width: clamp(32px, calc(100% - 96px), 48px); height: auto; }
          .kpi-grid { grid-template-columns: repeat(auto-fit, minmax(min(128px, 100%), 1fr)); }
          .kpi .kpi-label, .kpi .kpi-val, .ring-card .kpi-label { white-space: normal; overflow-wrap: anywhere; }
          .ring-limit { font-size: 0.84rem; color: var(--maro-muted); }
          .plug-bar {
            display: flex; flex-wrap: wrap; justify-content: space-between; align-items: center; gap: 10px;
            padding: 10px 12px; margin-bottom: 14px; border-radius: 12px;
            background: rgba(144, 33, 138, 0.1); border: 1px solid rgba(197, 91, 197, 0.28);
          }
          .local-panel {
            display: grid; grid-template-columns: minmax(0,1fr); gap: 10px;
            padding: 12px; margin-bottom: 14px; border-radius: 12px;
            background: rgba(127, 127, 127, 0.06); border: 1px solid var(--maro-border);
          }
          .connection {
            display: flex; flex-wrap: wrap; align-items: center; gap: 6px 10px;
            font-size: .82rem; color: var(--maro-muted); line-height: 1.45; overflow-wrap: anywhere;
          }
          .connection-hint { flex-basis: 100%; color: var(--maro-text); }
          .local-top {
            display: flex; justify-content: space-between; align-items: center; gap: 8px; flex-wrap: wrap;
          }
          .profile-row { display: grid; gap: 5px; }
          #progress:empty, #tray:empty { display: none; }
          .heat-row { display: flex; justify-content: space-between; align-items: baseline; gap: 8px; font-size: .88rem; font-variant-numeric: tabular-nums; }
          .heat-row output { font-weight: 700; }
          .heat-bar { height: 8px; margin-top: 6px; border-radius: 999px; overflow: hidden; background: rgba(127, 127, 127, 0.22); }
          .heat-bar div { height: 100%; border-radius: inherit; background: var(--maro-warn); transition: width .4s ease; }
          #rng-tray { display: block; width: 100%; height: 28px; margin: 2px 0 0; accent-color: var(--maro-accent-bright); cursor: pointer; }
          #rng-tray:disabled { cursor: default; }
          #rng-tray:focus-visible { outline: 2px solid var(--primary-color, #509ce9); outline-offset: 2px; border-radius: 6px; }
          .local-err { font-size: 0.78rem; color: var(--maro-danger-text); }
          .cloud-panel { display: flex; flex-wrap: wrap; justify-content: space-between; align-items: center;
            gap: 10px; font-size: .9rem; border: 1px solid var(--maro-border); border-radius: 12px;
            padding: 12px; margin-bottom: 12px; overflow-wrap: anywhere; }
          .cloud-panel > div:first-child { flex: 1 1 175px; }
          .cloud-panel .badge { margin-left: 4px; }
          .cloud-info { margin-top: 6px; font-size: .81rem; line-height: 1.45; color: var(--maro-muted); }
          .cloud-panel .btn { min-height: 38px; text-decoration: none; }
          .cloud-panel .btn:focus-visible { outline: 2px solid var(--primary-color, #509ce9); outline-offset: 2px; }
          ${MORNING_STYLE}
        </style>`;
      const machine = (parts = {}) => `
          <div class="header-row">
            <div>
              <div class="kicker">MARO MODEL 1${kickerDetail ? ` · ${esc(kickerDetail)}` : ""}</div>
              <h2 class="title">${esc(this._config.title || t(h, "cockpit_title"))}</h2>
            </div>
            <div class="controls">
              ${hasLocal ? `<span class="badge ${statusBadgeClass}">● ${esc(statusLabel)}</span>` : ""}
              ${
                m && !local?.update_state && !local?.app_version
                  ? `<span class="badge ${!firmwareKnown ? "" : m.update_available ? "warn" : "ok"}">v${esc(m.version || "?")} · ${esc(
                      !firmwareKnown ? t(h, "firmware_unknown") : m.update_available ? `${t(h, "firmware_update")} ${m.latest_changelog_version}` : t(h, "firmware_ok")
                    )}</span>`
                  : ""
              }
              <button class="btn" id="btn-sync" aria-label="${esc(t(h, "refresh"))}" title="${esc(t(h, "refresh"))}">↻</button>
            </div>
          </div>

          ${localControl(parts)}
          <div id="plug">${parts.plug || ""}</div>
          ${cloudHtml}
          ${maintenanceHtml}`;

      const plan = hasLocal && this._hass?.user?.is_admin && this._state.morning;
      if (!plan || this._morning?.entry !== this._state.entry_id || this._morning?.lang !== lang) this._morning = null;
      // Repaint only what changed. A new power reading must not close an open profile list.
      const parts = {
        plug: smartPlugHtml,
        progress: hasLocal ? this._progressHtml(local) : "",
        tray: hasLocal ? this._trayHtml(local, unreachable ? "disabled" : "") : "",
      };
      const frame = (plan ? "morning" : "") + machine();
      const frameChanged = frame !== this._frame || (plan && !this._morning);
      const changed = Object.keys(parts).filter((id) => frameChanged || parts[id] !== this._parts[id]);
      this._frame = frame;
      this._parts = parts;
      if (this._morning) {
        if (frameChanged) this._paint(machine(parts), this.shadowRoot.getElementById("machine"));
      } else if (plan) {
        this._paint(`${styles}<ha-card><div id="machine">${machine(parts)}</div><div id="morning"></div></ha-card>`);
        this._morning = new MorningPanel(this, this.shadowRoot.getElementById("morning"), lang);
      } else if (frameChanged) {
        this._paint(`${styles}<ha-card>${machine(parts)}</ha-card>`);
      }
      if (!frameChanged) {
        for (const id of changed) {
          const target = this.shadowRoot.getElementById(id);
          if (target) this._paint(parts[id], target);
        }
      }
      if (plan && this._morning.bootstrap !== plan) {
        this._morning.bootstrap = plan;
        this._morning.update(plan);
      }

      if (changed.includes("plug")) {
        this.shadowRoot.getElementById("btn-plug")?.addEventListener("click", () => this._togglePlug());
      }
      if (changed.includes("tray")) {
        const tray = this.shadowRoot.getElementById("rng-tray");
        tray?.addEventListener("input", () => {
          const label = this._trayText(Number(tray.value));
          this.shadowRoot.getElementById("out-tray").textContent = label;
          tray.setAttribute("aria-valuetext", label);
        });
        tray?.addEventListener("change", () => this._setTray(Number(tray.value)));
      }
      if (!frameChanged) return;
      this.shadowRoot.getElementById("btn-cloud")?.addEventListener("click", () => this._setCloud(!enabled));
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
      this._shotsError = false;
      this._showAddCoffee = false;
      this._coffeeSavedMsg = false;
      this._coffeeBusy = false;
      this._coffeeError = "";
    }

    setConfig(config) {
      const prevTab = this._tab;
      this._setConfig(config);
      const tab = this._config.default_tab;
      if (tab === "library" || tab === "profiles" || tab === "roasters") {
        this._tab = tab;
      }
      if (this._hass && this._state) {
        if (!this._cloudUnavailable() && this._tab !== prevTab) {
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

    _onEntryChanged() {
      for (const key of ["library", "profiles", "coffees", "createCoffee"]) this._requests.delete(key);
      this._showAddCoffee = this._coffeeBusy = this._shotsError = false;
      this._coffeeError = "";
      this._shotsData = this._profResults = this._qrCodeFor = null;
      this._coffees = [];
      this._shotPage = 1;
      this._shotSearch = "";
    }

    async _onStateLoaded() {
      if (this._cloudUnavailable()) {
        this._onEntryChanged();
        return;
      }
      if (this._shotPage === 1 && !this._shotSearch && this._state?.recent_shots) {
        this._requests.delete("library");
        const total = this._state.total_shots_library || this._state.recent_shots.length;
        this._shotsData = {
          shots: this._state.recent_shots.slice(0, 10),
          page: 1,
          search: "",
          totalCount: total,
          totalPages: Math.max(1, Math.ceil(total / 10)),
        };
        this._shotsError = false;
      }
      if (this._tab === "roasters" && !this._coffees.length) {
        await this._loadCoffees();
      } else if (this._tab === "profiles" && !this._profResults) {
        await this._searchProfiles();
      }
    }

    async _loadShots(page = 1, search = this._shotSearch) {
      const current = this._beginRequest("library");
      this._shotPage = page;
      this._shotSearch = search;
      this._shotsError = false;
      try {
        const result = await this._ws("shots_list", { page, page_size: 10, search });
        if (!current()) return;
        this._shotsData = { ...result, page, search };
      } catch {
        if (!current()) return;
        // The previous page stays on screen.
        this._shotPage = this._shotsData?.page || 1;
        this._shotsError = true;
      }
      this._render();
    }

    async _searchProfiles() {
      const current = this._beginRequest("profiles");
      if (!this._profQuery.trim()) {
        this._profResults = { shots: [] };
        this._render();
        return;
      }
      try {
        const result = await this._ws("search_profiles", {
          query: this._profQuery.trim(),
          recipes_only: this._profRecipesOnly,
          curated: this._profCurated,
          page: 1,
          page_size: 10,
        });
        if (!current()) return;
        this._profResults = result;
      } catch {
        if (!current()) return;
        this._profResults = null;
      }
      this._render();
    }

    async _loadCoffees() {
      const current = this._beginRequest("coffees");
      try {
        const res = await this._ws("coffees");
        if (!current()) return;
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
      if (this._coffeeBusy) return;
      const current = this._beginRequest("createCoffee");
      this._coffeeBusy = true;
      this._coffeeError = "";
      this._render();
      try {
        await this._callService("create_coffee", payload);
      } catch (err) {
        if (!current()) return;
        this._coffeeBusy = false;
        this._coffeeError = err?.message || String(err);
        this._render();
        return;
      }
      if (!current()) return;
      this._coffeeBusy = false;
      this._coffeeSavedMsg = true;
      this._showAddCoffee = false;
      await this._loadCoffees();
      setTimeout(() => {
        this._coffeeSavedMsg = false;
        this._render();
      }, 2500);
    }

    _render() {
      const h = this._labels;

      if (this._cloudUnavailable()) {
        this._paint(`<style>${BASE_STYLES}</style><ha-card><div class="empty">${esc(this._cloudHint())}</div></ha-card>`);
        return;
      }

      let body = "";
      const totalPages = this._shotsData?.totalPages || 1;
      if (this._tab === "library") {
        const shots = this._shotsData?.shots || [];
        body = `
          <div class="controls" style="margin-bottom:10px;">
            <input class="inp" id="inp-shot-search" value="${esc(this._shotSearch)}" placeholder="${esc(t(h, "search_shots_ph"))}" style="flex:1;min-width:160px;"/>
            <button class="btn active" id="btn-shot-search">${esc(t(h, "search_btn"))}</button>
          </div>
          ${this._shotsError ? `<div role="alert" style="margin-bottom:10px;">${esc(t(h, "shots_error"))}</div>` : ""}
          <div class="list">
            ${
              shots.length
                ? shots
                    .map((s) => {
                      const ratio = brewRatio(s);
                      return `<button type="button" class="list-row" data-open-shot="${esc(s.shotId)}">
                        <span>
                          <span style="font-weight:700;">${esc(nestedName(s.roaster))} · ${esc(nestedName(s.coffee))}</span>
                          <span class="subtitle">${esc(nestedName(s.profile))} · ${esc(s.date || "")}</span>
                        </span>
                        <span style="text-align:right;font-variant-numeric:tabular-nums;">
                          <span style="font-weight:700;">${fmtNum(s.dose, 1)}g → ${fmtNum(s.yield, 1)}g <b style="color:var(--maro-accent-text)">${ratio ? `1:${fmtNum(ratio, 1)}` : ""}</b></span>
                          <span class="subtitle">${fmtNum(s.duration, 1)}s · ${fmtNum(s.brew_temp, 0)}°C ${s.shared ? "· 🔗" : ""} ${s.markedAsRecipe ? "· ★" : ""}</span>
                        </span>
                      </button>`;
                    })
                    .join("")
                : this._shotsError ? "" : `<div class="empty">${esc(t(h, "no_shots"))}</div>`
            }
          </div>
          ${
            totalPages > 1
              ? `<div class="controls" style="justify-content:center;margin-top:10px;">
                  <button class="btn" id="btn-prev" ${this._shotPage <= 1 ? 'aria-disabled="true"' : ""}>←</button>
                  <span class="subtitle">${this._shotPage} / ${totalPages}</span>
                  <button class="btn" id="btn-next" ${this._shotPage >= totalPages ? 'aria-disabled="true"' : ""}>→</button>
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
                      <button class="btn" data-qr="${esc(p.shotId)}" aria-expanded="${showQr}">QR</button>
                      <a class="btn" href="${esc(url)}" target="_blank" rel="noopener" style="text-decoration:none;">↗</a>
                    </div>
                  </div>
                  ${showQr ? `<div class="qr-row">${QR.toSvg(url, 116)}<div class="subtitle">${esc(url)}</div></div>` : ""}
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
              ${canWrite ? `<button class="btn active" id="btn-add-coffee" aria-expanded="${this._showAddCoffee}">${esc(t(h, "add_coffee"))}</button>` : ""}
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
                  <button class="btn active" type="submit" ${this._coffeeBusy ? 'aria-disabled="true"' : ""}>${esc(t(h, "save_coffee"))}</button>
                </form>`
              : ""
          }
          ${this._coffeeError ? `<div role="alert" style="margin-bottom:12px;">${esc(t(h, "coffee_error"))} ${esc(this._coffeeError)}</div>` : ""}
          <div class="list">
            ${this._coffees
              .map((c) => {
                const rName = nestedName(c.roaster);
                const codes = (c.shotcodes || [])
                  .map(
                    (sc) =>
                      `<button class="btn" style="padding:3px 9px;font-size:0.75rem;" data-qr="${esc(sc.code)}" aria-expanded="${sc.code === this._qrCodeFor}">${esc(sc.name)} (${esc(String(sc.code).toUpperCase())})</button>`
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
                  ${qrMatch ? `<div class="qr-row">${QR.toSvg(`${SHARE_BASE}/${qrMatch.code}`, 116)}<div><strong>${esc(qrMatch.name)}</strong><div class="subtitle">${esc(`${SHARE_BASE}/${qrMatch.code}`)}</div></div></div>` : ""}
                </div>`;
              })
              .join("")}
          </div>
        `;
      }

      this._paint(`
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
          .qr-row { margin-top: 10px; display: flex; align-items: center; gap: 12px; }
          .qr-row > svg { flex: none; }
          .qr-row > div { min-width: 0; overflow-wrap: anywhere; }
          button.list-row { font: inherit; color: inherit; text-align: left; width: 100%; min-width: 0; }
          button.list-row > span { min-width: 0; overflow-wrap: anywhere; }
          button.list-row > span > span { display: block; }
        </style>
        <ha-card>
          <div class="header-row">
            <div>
              <div class="kicker">MARO HOME EXPLORER</div>
              <h2 class="title">${esc(this._config.title || t(h, `tab_${this._tab}`))}</h2>
            </div>
            <div class="controls">
              <button class="btn ${this._tab === "library" ? "active" : ""}" data-tab="library" aria-pressed="${this._tab === "library"}">${esc(t(h, "tab_library"))}</button>
              <button class="btn ${this._tab === "profiles" ? "active" : ""}" data-tab="profiles" aria-pressed="${this._tab === "profiles"}">${esc(t(h, "tab_profiles"))}</button>
              <button class="btn ${this._tab === "roasters" ? "active" : ""}" data-tab="roasters" aria-pressed="${this._tab === "roasters"}">${esc(t(h, "tab_roasters"))}</button>
            </div>
          </div>
          ${body}
        </ha-card>
      `);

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
        this._loadShots(1, this.shadowRoot.getElementById("inp-shot-search")?.value || "");
      });
      const turnPage = (step) => {
        const page = this._shotPage + step;
        // Page through the list on screen, even if a newer search has failed.
        if (page >= 1 && page <= totalPages) this._loadShots(page, this._shotsData.search);
      };
      this.shadowRoot.getElementById("btn-prev")?.addEventListener("click", () => turnPage(-1));
      this.shadowRoot.getElementById("btn-next")?.addEventListener("click", () => turnPage(1));

      this.shadowRoot.querySelectorAll("[data-open-shot]").forEach((el) => {
        el.addEventListener("click", () => {
          const shotId = el.getAttribute("data-open-shot");
          const entryId = this._state?.entry_id;
          window.dispatchEvent(new CustomEvent("maro-select-shot", { detail: { shotId, entryId } }));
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
        this._coffeeError = "";
        this._render();
      });
      this.shadowRoot.getElementById("form-coffee")?.addEventListener("submit", (e) => this._submitCoffee(e));
    }
  }

  // ===========================================================================
  // CARD 5: custom:maro-profile-generator-card — Offline MARO Profile Studio
  //
  // Third-Party Attribution (MIT License):
  // Rule-engine baseline adapted from ElFerminador/maro-profile-generator
  // (https://github.com/ElFerminador/maro-profile-generator), inspired by
  // Stéphane Ribes' Decent Espresso Profile Generator.
  //
  // Copyright (c) 2026 ElFerminador and contributors
  // Permission is hereby granted, free of charge, to any person obtaining a copy
  // of this software and associated documentation files (the "Software"), to deal
  // in the Software without restriction, including without limitation the rights
  // to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
  // copies of the Software, and to permit persons to whom the Software is
  // furnished to do so, subject to the following conditions:
  // The above copyright notice and this permission notice shall be included in
  // all copies or substantial portions of the Software.
  // THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
  // IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
  // FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT.
  // ===========================================================================
  const PG_STORAGE_KEY_V1 = "maro_model_1_profile_generator_v1";
  const PG_STORAGE_KEY = "maro_model_1_profile_generator_v2";
  const PG_PRESETS_KEY = "maro_model_1_profile_presets_v1";

  // Keep the existing localStorage format. The entire read/modify/write must
  // run exclusively, including on plain HTTP dashboards without Web Locks.
  function withPresetLock(update) {
    if (navigator.locks?.request) return navigator.locks.request(PG_PRESETS_KEY, update);
    return new Promise((resolve, reject) => {
      const open = window.indexedDB.open(PG_PRESETS_KEY, 1);
      open.onupgradeneeded = () => open.result.createObjectStore("lock");
      open.onerror = () => reject(open.error);
      open.onsuccess = () => {
        const db = open.result;
        try {
          const tx = db.transaction("lock", "readwrite");
          tx.onabort = () => reject(tx.error);
          // A request only runs after earlier writers release this store.
          tx.objectStore("lock").get(0).onsuccess = () => {
            try {
              resolve(update());
            } catch (err) {
              reject(err);
            }
          };
        } catch (err) {
          reject(err);
        } finally {
          db.close();
        }
      };
    });
  }

  const PG_DEFAULTS = {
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

  const PG_VALID = {
    archetype: new Set(["rules", "blooming", "turbo", "lever", "slayer"]),
    roast: new Set(["light", "city", "fullcity", "unknown"]),
    process: new Set(["washed", "natural", "honey", "anaerobic", "decaf", "unknown"]),
    quality: new Set(["under", "smoky", "outstanding", "unknown"]),
    blend: new Set(["100a", "80a", "70a", "60a", "50a", "20a", "0a"]),
    highlight: new Set(["body", "sweet", "floral", "choco", "unknown"]),
    avoid: new Set(["sour", "bitter", "none"]),
    intensity: new Set(["allonge", "low", "medium", "high", "ristretto"]),
    puck: new Set(["bad", "ok", "excellent"]),
    freshness: new Set(["fresh", "optimal", "tired", "old"]),
  };

  const PG_I18N = {
    de: {
      kicker: "MARO MODEL 1 · PROFILE STUDIO",
      title: "Profil-Generator",
      subtitle: "Regelbasierte 4-Stage-Profile mit MARO-Physik, Ist-vs.-Soll-Vergleich & Feintuning",
      sec_beans: "01 Bohnen & Stil",
      sec_shot: "02 Shot & Frische",
      archetype: "Profil-Stil",
      archetype_opts: [
        ["rules", "Regel-Engine", "Auto"],
        ["blooming", "Blooming", "Hell"],
        ["turbo", "Turbo", "6 bar"],
        ["lever", "Lever", "Decline"],
        ["slayer", "Slayer", "Slow PI"],
      ],
      roast: "Röstgrad",
      roast_opts: [
        ["light", "Hell", "Cinnamon"],
        ["city", "Mittel", "City"],
        ["fullcity", "Dunkel", "Full City+"],
        ["unknown", "Unbekannt", ""],
      ],
      process: "Aufbereitung",
      process_opts: [
        ["washed", "Washed", ""],
        ["natural", "Natural", ""],
        ["honey", "Honey", ""],
        ["anaerobic", "Anaerobic", "Exp."],
        ["decaf", "Decaf", ""],
        ["unknown", "Unbekannt", ""],
      ],
      quality: "Röstqualität",
      quality_opts: [
        ["under", "Unterentw.", ""],
        ["smoky", "Rauchig", ""],
        ["outstanding", "Herausragend", ""],
        ["unknown", "Unbekannt", ""],
      ],
      blend: "Arabica / Robusta",
      blend_opts: [
        ["100a", "100 % Arabica"],
        ["80a", "80 % Arabica / 20 % Robusta"],
        ["70a", "70 % Arabica / 30 % Robusta"],
        ["60a", "60 % Arabica / 40 % Robusta"],
        ["50a", "50 / 50 Blend"],
        ["20a", "20 % Arabica / 80 % Robusta"],
        ["0a", "100 % Robusta"],
      ],
      highlight: "Hervorheben",
      highlight_opts: [
        ["body", "Body", ""],
        ["sweet", "Süße & Säure", ""],
        ["floral", "Floral / Frucht", ""],
        ["choco", "Schoko / Nuss", ""],
        ["unknown", "Neutral", ""],
      ],
      avoid: "Vermeiden",
      avoid_opts: [
        ["sour", "Säure", ""],
        ["bitter", "Bitterkeit", ""],
        ["none", "Nichts", ""],
      ],
      intensity: "Intensität",
      intensity_opts: [
        ["allonge", "Allongé (1:5,0 · 4,5–5,5 % TDS)"],
        ["low", "Tief (1:2,8 · 7,0–8,0 % TDS)"],
        ["medium", "Mittel (1:2,2 · 8,0–9,5 % TDS)"],
        ["high", "Hoch (1:1,8 · 9,5–11,0 % TDS)"],
        ["ristretto", "Ristretto (1:1,5 · 11,0–12,5 % TDS)"],
      ],
      dose: "Dosis (g)",
      puck: "Puck Prep",
      puck_opts: [
        ["bad", "Kann besser", ""],
        ["ok", "OK", ""],
        ["excellent", "Exzellent", "WDT / Level"],
      ],
      freshness: "Bohnen-Frische",
      freshness_opts: [
        ["fresh", "Frisch", "< 4 Tage"],
        ["optimal", "Optimal", "4–21 Tage"],
        ["tired", "Müde", "offen"],
        ["old", "Alt", "> 6 Wo."],
      ],
      kpi_ratio: "Brew Ratio",
      kpi_weight: "Stop-Gewicht",
      kpi_temp: "Temperatur",
      kpi_time: "Shot-Zeit",
      kpi_first_drip: "1. Tropfen",
      chart_title: "Druck & Fluss (MARO-Simulation)",
      leg_pressure: "Soll Druck (bar)",
      leg_flow: "Soll Fluss (ml/s)",
      leg_weight: "Waage (g)",
      leg_actual_p: "Ist Druck",
      leg_actual_f: "Ist Fluss",
      overlay_btn: "Letzter Shot (Ist)",
      stages_title: "Profil-Sequenz",
      mode_extreme: "Extreme (4 Stages)",
      mode_expert: "Expert (Kompakt)",
      mode_pressure: "Druck",
      mode_flow: "Fluss",
      finetune_btn: "Feintuning",
      finetune_reset: "Feintuning löschen",
      checklist_hint: "Nummer anklicken zum Abhaken am Display",
      expert_hint: "Kompakte Werte für den MARO Expert Mode",
      expert_pi: "Pre-Infusion",
      expert_pressure: "Brühdruck (Peak)",
      expert_temp: "Brühtemperatur",
      expert_target: "Zielgewicht & Zeit",
      expert_pi_short: "Kurz",
      expert_pi_med: "Mittel",
      expert_pi_long: "Lang",
      why_title: "Warum dieses Profil?",
      grind_title: "Mahlgrad-Hinweis",
      coach_title: "Dial-In-Coach (Letzter Shot)",
      coach_adapt: "Auf letzten Shot anpassen",
      coach_grinder_label: "Mühle",
      coach_grind_finer_um: (um, next) => `Mahlgrad aktuell ${um} µm: ca. 8–12 µm feiner testen (Richtung ${next} µm).`,
      coach_grind_ok_finer_um: (um, next) => `Mahlgrad aktuell ${um} µm: minimal feiner testen (ca. 3–5 µm Richtung ${next} µm).`,
      coach_grind_coarser_um: (um, next) => `Mahlgrad aktuell ${um} µm: ca. 8–12 µm gröber testen (Richtung ${next} µm).`,
      coach_grind_ok_coarser_um: (um, next) => `Mahlgrad aktuell ${um} µm: minimal gröber testen (ca. 3–5 µm Richtung ${next} µm).`,
      coach_grind_finer_generic: (val, unit) => `Aktuelle Mühlen-Einstellung ${val}${unit ? ` ${unit}` : ""}: etwas feiner stellen.`,
      coach_grind_ok_finer_generic: (val, unit) => `Aktuelle Mühlen-Einstellung ${val}${unit ? ` ${unit}` : ""}: minimal feiner stellen.`,
      coach_grind_coarser_generic: (val, unit) => `Aktuelle Mühlen-Einstellung ${val}${unit ? ` ${unit}` : ""}: etwas gröber stellen.`,
      coach_grind_ok_coarser_generic: (val, unit) => `Aktuelle Mühlen-Einstellung ${val}${unit ? ` ${unit}` : ""}: minimal gröber stellen.`,
      coach_grind_perfect: (val, unit) => `Mahlgrad aktuell ${val}${unit ? ` ${unit}` : ""} sitzt bereits im Sweetspot.`,
      coach_adapted_toast: "Profil-Parameter an letzten Shot angepasst!",
      copy_profile: "Text",
      copy_forum: "Forum-MD",
      copied: "Kopiert!",
      copy_failed: "Kopieren blockiert",
      save_fav: "Speichern",
      save_placeholder: "Rezeptname (z. B. MARO MIX MIX Lever)",
      save_confirm: "Sichern",
      save_cancel: "Abbrechen",
      delete_preset: "Löschen",
      preset_error: "Favoriten konnten nicht gespeichert werden. Bitte prüfe den Browserspeicher.",
      preset_conflict: "Dieses Rezept wurde in einem anderen Tab geändert. Bitte prüfe die aktualisierte Liste.",
      preset_full: "Alle 12 Favoriten sind belegt. Lösche zuerst ein Rezept.",
      default_preset_prefix: "Profil",
      favs_label: "Gespeicherte Rezepte",
      reset: "Reset",
      sync_ha_dose: "aus HA",
      synced_ha_dose: "HA-Dosis",
      active_bean: "Aktiv",
      hover_hint: "Maus/Finger über Kurve für Details",
      hover_actual: "Ist",
      ft_target: "Ziel",
      ft_trans: "Rampe",
      ft_limit: "Limit",
      ft_stop: "Stop",
      ft_less: (what) => `${what} verringern`,
      ft_more: (what) => `${what} erhöhen`,
      export_title: "MARO Model 1 Profil",
      export_cols: ["#", "Stage", "Modus", "Verlauf & Limit", "Stop"],
      export_meta: (p, s) => `Dosis: ${p.dose} g · Ratio: 1:${p.ratio} · Stop-Gewicht: ${p.stopWeight} g · Temperatur: ${p.temp} °C · Shot-Zeit: ~${s.totalTime} s`,
      stage_names: {
        pi: "Pre-Infusion",
        bloom: "Bloom / Soak",
        sat: "Sättigung",
        main: "Haupt-Extraktion",
        dec: "Decline",
      },
      stage_notes: {
        pi: "Sanftes Befeuchten & Headroom Filling, Druck baut sich passiv auf",
        bloom: "Drucklose Quellphase zum gleichmäßigen Lösen heller Röstungen",
        sat: "Druck aufbauen und Puck gleichmäßig sättigen",
        main_flow: "Hauptextraktion mit konstantem Fluss bis kurz vor Zielgewicht",
        main_pressure: "Hauptextraktion am Peak-Druck bis kurz vor Zielgewicht",
        main_lever: "Klassischer Lever-Druckabfall (Decline) bis kurz vor Zielgewicht",
        main_turbo: "Schnelle 6-bar-Turbo-Extraktion mit hohem Fluss und minimalem Channeling",
        dec: "Sanftes Lever-Ausklingen exakt bis zum Stop-Gewicht gegen Bitterkeit",
      },
      stop_labels: {
        time: "Stop-Zeit",
        pressure: "Stop-Druck",
        flow: "Stop-Fluss",
        weight: "Stop-Gewicht",
      },
      sentence_first: (target, trans, limit) => `${target} in ${trans} mit einem Limit von ${limit}`,
      sentence_next: (target, trans, limit) => `Verlauf von letztem Wert zu ${target} in ${trans} mit einem Limit von ${limit}`,
      notes: {
        arch_blooming: "Blooming-Archetyp: schnelle Benetzung, drucklose Soak-Phase und Flow-Extraktion für maximale Süße & Klarheit.",
        arch_turbo: "Turbo-Shot-Archetyp (6 bar): geringer Druck und hoher Fluss reduzieren Channeling und steigern die Extraktion.",
        arch_lever: "Lever / Londonium-Archetyp: sanfte Vorbrühung, voller Peak und klassisch abfallender Druckverlauf.",
        arch_slayer: "Slayer-Style-Archetyp: besonders langsame Nadelventil-Pre-Infusion (1,2 ml/s) vor vollem Extraktionsdruck.",
        roast_light: "Helle Röstung: +2,0 °C, längere Pre-Infusion und sanfterer Peak, um dichte Bohnen gleichmäßig zu extrahieren.",
        roast_light_no_pi: "Helle Röstung: +2,0 °C und sanfterer Peak für dichte Bohnen.",
        roast_dark: "Dunkle Röstung: -2,0 °C und sanfterer Peak-Druck, um Bitternoten zu vermeiden.",
        proc_washed: "Washed-Aufbereitung: +0,5 °C für klare Säurestruktur und saubere Extraktion.",
        proc_natural: "Natural-Aufbereitung: -0,5 °C und -0,3 bar gegen überextrahierte Fermentnoten.",
        proc_honey: "Honey-Aufbereitung: -0,3 °C für ausgewogene Süße ohne Adstringenz.",
        proc_anaerobic: "Anaerobic / Experimental: -1,5 °C, -0,8 bar und kürzere Pre-Infusion für poröse, schnell lösliche Bohnen.",
        proc_anaerobic_no_pi: "Anaerobic / Experimental: -1,5 °C und -0,8 bar für poröse, schnell lösliche Bohnen.",
        proc_decaf: "Decaf: -1,5 °C und -1,0 bar für fragilen, porösen Puck gegen Channeling.",
        qual_under: "Unterentwickelte Röstung: +1,0 °C, um scharfe Säure zu mildern.",
        qual_smoky: "Rauchige / überröstete Bohne: -1,5 °C und geringerer Druck gegen Bitterkeit.",
        robusta_high: (pct) => `Hoher Robusta-Anteil (${pct} %): tiefere Temperatur und sanfterer Peak, damit die Crema nicht ins Bittere kippt.`,
        robusta_low: (pct) => `Robusta-Anteil (${pct} %): leicht kühler und sanfter extrahieren (mehr Zellulose, weniger Öl).`,
        hl_body: "Body hervorheben: Pressure-Profil mit höherem Peak-Druck und exaktem Stop-Gewicht.",
        hl_body_param: "Body hervorheben: leicht höherer Ziel-Druck (+0,5 bar) für volleres Mundgefühl.",
        hl_sweet: "Süße & Säure hervorheben: Flow-Profil mit moderatem Druck.",
        hl_sweet_param: "Süße & Säure hervorheben: moderaterer Ziel-Druck (-0,5 bar) für sauberere Süße.",
        hl_floral: "Florale / fruchtige Noten hervorheben: tieferer Druck, niedrigerer Fluss und längere Pre-Infusion.",
        hl_floral_param: "Florale / fruchtige Noten hervorheben: sanfterer Peak-Druck (-1,0 bar) für feine Aromatik.",
        hl_choco: "Schokolade & Nüsse hervorheben: leicht höherer Druck und volleres Mundgefühl.",
        avoid_sour: "Säure vermeiden: +0,5 °C und längere Pre-Infusion für höhere Extraktion.",
        avoid_sour_no_pi: "Säure vermeiden: +0,5 °C für höhere Extraktion.",
        avoid_bitter: "Bitterkeit vermeiden: -0,5 °C, tieferer Peak und sanfter Decline bis zum Stop-Gewicht.",
        puck_bad: "Schwächerer Puck Prep: sanfterer Druck und Fluss zur Reduktion von Channeling.",
        puck_excellent: "Exzellenter Puck Prep: Profil kann sauber am Ziel-Optimum gefahren werden.",
        fresh_fresh: "Sehr frische Bohnen (< 4 Tage): längere Pre-Infusion zum CO₂-Entgasen und sanfterer Peak gegen Channeling.",
        fresh_fresh_no_pi: "Sehr frische Bohnen (< 4 Tage): sanfterer Peak gegen CO₂-Channeling.",
        fresh_tired: "Müde Bohnen (länger offen): +0,5 °C zum Ausgleich verlorener Aromastoffe.",
        fresh_old: "Alte Bohnen (> 6 Wochen): +1,0 °C und sanfterer Druck gegen Tail-End-Bitterkeit.",
        default_balanced: "Ausgewogenes Standard-4-Stage-Profil als Ausgangspunkt für dein Dial-In.",
      },
      grind: {
        fresh: "Frische Bohnen: etwas gröber mahlen als sonst, da viel CO₂ zusätzlichen Widerstand erzeugt.",
        tired: "Müde Bohnen: leicht feiner mahlen, um die Extraktion auszugleichen.",
        old: "Alte Bohnen: deutlich feiner mahlen, da wenig CO₂ vorhanden ist und der Puck mehr Widerstand braucht.",
        turbo: "Turbo Shot (6 bar): deutlich gröber mahlen (Zielzeit 15–22 s, hoher Flow ohne Channeling).",
        anaerobic: "Anaerobic-Bohnen: tendenziell etwas gröber starten, da poröse Bohnen sehr schnell extrahieren.",
        decaf: "Decaf-Bohnen: feiner mahlen als normale Bohnen, da entkoffeinierte Bohnen weniger Widerstand bieten.",
      },
      credit_prefix: "100 % lokal · Regelwerk adaptiert aus",
      credit_inspired: "inspiriert von Stéphane Ribes",
    },
    en: {
      kicker: "MARO MODEL 1 · PROFILE STUDIO",
      title: "Profile Generator",
      subtitle: "Rule-based 4-stage profiles with MARO physics, live last-shot overlay & fine-tuning",
      sec_beans: "01 Beans & Style",
      sec_shot: "02 Shot & Freshness",
      archetype: "Profile Style",
      archetype_opts: [
        ["rules", "Rule Engine", "Auto"],
        ["blooming", "Blooming", "Light"],
        ["turbo", "Turbo", "6 bar"],
        ["lever", "Lever", "Decline"],
        ["slayer", "Slayer", "Slow PI"],
      ],
      roast: "Roast Level",
      roast_opts: [
        ["light", "Light", "Cinnamon"],
        ["city", "Medium", "City"],
        ["fullcity", "Dark", "Full City+"],
        ["unknown", "Unknown", ""],
      ],
      process: "Process",
      process_opts: [
        ["washed", "Washed", ""],
        ["natural", "Natural", ""],
        ["honey", "Honey", ""],
        ["anaerobic", "Anaerobic", "Exp."],
        ["decaf", "Decaf", ""],
        ["unknown", "Unknown", ""],
      ],
      quality: "Roast Quality",
      quality_opts: [
        ["under", "Underdev.", ""],
        ["smoky", "Smoky", ""],
        ["outstanding", "Outstanding", ""],
        ["unknown", "Unknown", ""],
      ],
      blend: "Arabica / Robusta",
      blend_opts: [
        ["100a", "100% Arabica"],
        ["80a", "80% Arabica / 20% Robusta"],
        ["70a", "70% Arabica / 30% Robusta"],
        ["60a", "60% Arabica / 40% Robusta"],
        ["50a", "50 / 50 Blend"],
        ["20a", "20% Arabica / 80% Robusta"],
        ["0a", "100% Robusta"],
      ],
      highlight: "Highlight",
      highlight_opts: [
        ["body", "Body", ""],
        ["sweet", "Sweet & Acid", ""],
        ["floral", "Floral / Fruit", ""],
        ["choco", "Choco / Nut", ""],
        ["unknown", "Neutral", ""],
      ],
      avoid: "Avoid",
      avoid_opts: [
        ["sour", "Sourness", ""],
        ["bitter", "Bitterness", ""],
        ["none", "Nothing", ""],
      ],
      intensity: "Intensity",
      intensity_opts: [
        ["allonge", "Allongé (1:5.0 · 4.5–5.5% TDS)"],
        ["low", "Low (1:2.8 · 7.0–8.0% TDS)"],
        ["medium", "Medium (1:2.2 · 8.0–9.5% TDS)"],
        ["high", "High (1:1.8 · 9.5–11.0% TDS)"],
        ["ristretto", "Ristretto (1:1.5 · 11.0–12.5% TDS)"],
      ],
      dose: "Dose (g)",
      puck: "Puck Prep",
      puck_opts: [
        ["bad", "Needs work", ""],
        ["ok", "OK", ""],
        ["excellent", "Excellent", "WDT / Level"],
      ],
      freshness: "Bean Freshness",
      freshness_opts: [
        ["fresh", "Fresh", "< 4 days"],
        ["optimal", "Optimal", "4–21 days"],
        ["tired", "Tired", "opened"],
        ["old", "Old", "> 6 wks"],
      ],
      kpi_ratio: "Brew Ratio",
      kpi_weight: "Stop Weight",
      kpi_temp: "Temperature",
      kpi_time: "Shot Time",
      kpi_first_drip: "First Drip",
      chart_title: "Pressure & Flow (MARO Simulation)",
      leg_pressure: "Target Pressure (bar)",
      leg_flow: "Target Flow (ml/s)",
      leg_weight: "Scale (g)",
      leg_actual_p: "Actual Pressure",
      leg_actual_f: "Actual Flow",
      overlay_btn: "Overlay Last Shot",
      stages_title: "Profile Sequence",
      mode_extreme: "Extreme (4 Stages)",
      mode_expert: "Expert (Compact)",
      mode_pressure: "Pressure",
      mode_flow: "Flow",
      finetune_btn: "Fine-Tune",
      finetune_reset: "Clear Tweaks",
      checklist_hint: "Tap step numbers to check off while entering on machine",
      expert_hint: "Compact settings for MARO Expert Mode",
      expert_pi: "Pre-Infusion",
      expert_pressure: "Brew Pressure (Peak)",
      expert_temp: "Brew Temperature",
      expert_target: "Target Weight & Time",
      expert_pi_short: "Short",
      expert_pi_med: "Medium",
      expert_pi_long: "Long",
      why_title: "Why this profile?",
      grind_title: "Grind Hint",
      coach_title: "Dial-In Coach (Last Shot)",
      coach_adapt: "Adapt to Last Shot",
      coach_grinder_label: "Grinder",
      coach_grind_finer_um: (um, next) => `Current grind ${um} µm: try ~8–12 µm finer (toward ${next} µm).`,
      coach_grind_ok_finer_um: (um, next) => `Current grind ${um} µm: try ~3–5 µm finer (toward ${next} µm).`,
      coach_grind_coarser_um: (um, next) => `Current grind ${um} µm: try ~8–12 µm coarser (toward ${next} µm).`,
      coach_grind_ok_coarser_um: (um, next) => `Current grind ${um} µm: try ~3–5 µm coarser (toward ${next} µm).`,
      coach_grind_finer_generic: (val, unit) => `Current grinder setting ${val}${unit ? ` ${unit}` : ""}: dial slightly finer.`,
      coach_grind_ok_finer_generic: (val, unit) => `Current grinder setting ${val}${unit ? ` ${unit}` : ""}: dial a touch finer.`,
      coach_grind_coarser_generic: (val, unit) => `Current grinder setting ${val}${unit ? ` ${unit}` : ""}: dial slightly coarser.`,
      coach_grind_ok_coarser_generic: (val, unit) => `Current grinder setting ${val}${unit ? ` ${unit}` : ""}: dial a touch coarser.`,
      coach_grind_perfect: (val, unit) => `Current grind ${val}${unit ? ` ${unit}` : ""} is already in the sweet spot.`,
      coach_adapted_toast: "Profile adapted to your last shot!",
      copy_profile: "Text",
      copy_forum: "Forum MD",
      copied: "Copied!",
      copy_failed: "Copy blocked",
      save_fav: "Save",
      save_placeholder: "Recipe name (e.g. Ethiopia Blooming)",
      save_confirm: "Save",
      save_cancel: "Cancel",
      delete_preset: "Delete",
      preset_error: "Could not save favorites. Please check browser storage.",
      preset_conflict: "This recipe changed in another tab. Please check the updated list.",
      preset_full: "All 12 favorites are in use. Delete a recipe first.",
      default_preset_prefix: "Profile",
      favs_label: "Saved Recipes",
      reset: "Reset",
      sync_ha_dose: "from HA",
      synced_ha_dose: "HA dose",
      active_bean: "Active",
      hover_hint: "Hover/drag over curve for exact values",
      hover_actual: "Actual",
      ft_target: "Target",
      ft_trans: "Ramp",
      ft_limit: "Limit",
      ft_stop: "Stop",
      ft_less: (what) => `Decrease ${what}`,
      ft_more: (what) => `Increase ${what}`,
      export_title: "MARO Model 1 Profile",
      export_cols: ["#", "Stage", "Mode", "Transition & Limit", "Stop"],
      export_meta: (p, s) => `Dose: ${p.dose} g · Ratio: 1:${p.ratio} · Stop Weight: ${p.stopWeight} g · Temp: ${p.temp} °C · Shot Time: ~${s.totalTime} s`,
      stage_names: {
        pi: "Pre-Infusion",
        bloom: "Bloom / Soak",
        sat: "Saturation",
        main: "Main Extraction",
        dec: "Decline",
      },
      stage_notes: {
        pi: "Gentle wetting & headroom fill while puck pressure builds passively",
        bloom: "Zero-flow soak phase for even saturation on light roasts",
        sat: "Build pressure and saturate the puck evenly",
        main_flow: "Main extraction with steady flow control up to finish tail",
        main_pressure: "Main extraction at peak target pressure up to finish tail",
        main_lever: "Classic lever-style declining pressure ramp up to finish tail",
        main_turbo: "Fast 6-bar turbo extraction with high flow and low channeling risk",
        dec: "Gentle lever-style decline straight to exact Stop Weight",
      },
      stop_labels: {
        time: "Stop Time",
        pressure: "Stop Pressure",
        flow: "Stop Flow",
        weight: "Stop Weight",
      },
      sentence_first: (target, trans, limit) => `${target} in ${trans} with a limit of ${limit}`,
      sentence_next: (target, trans, limit) => `Transition from last value to ${target} in ${trans} with a limit of ${limit}`,
      notes: {
        arch_blooming: "Blooming archetype: fast fill, zero-flow soak, and gentle flow extraction for high clarity & sweetness.",
        arch_turbo: "Turbo Shot archetype (6 bar): lower pressure and higher flow reduce channeling and boost extraction yield.",
        arch_lever: "Lever / Londonium archetype: soft low-pressure pre-infusion, full peak, and classic declining finish.",
        arch_slayer: "Slayer-Style archetype: ultra-slow needle-valve pre-infusion (1.2 ml/s) before ramping to full brew pressure.",
        roast_light: "Light roast: +2.0 °C, longer pre-infusion, and softer peak to penetrate dense beans.",
        roast_light_no_pi: "Light roast: +2.0 °C and softer peak for dense beans.",
        roast_dark: "Dark roast: -2.0 °C and gentler peak pressure to prevent bitter notes.",
        proc_washed: "Washed process: +0.5 °C for clean clarity and balanced acidity.",
        proc_natural: "Natural process: -0.5 °C and -0.3 bar to avoid harsh over-extracted ferment notes.",
        proc_honey: "Honey process: -0.3 °C for syrupy sweetness without astringency.",
        proc_anaerobic: "Anaerobic / Experimental: -1.5 °C, -0.8 bar, and shorter pre-infusion for porous, fast-extracting beans.",
        proc_anaerobic_no_pi: "Anaerobic / Experimental: -1.5 °C and -0.8 bar for porous, fast-extracting beans.",
        proc_decaf: "Decaf: -1.5 °C and -1.0 bar to protect the fragile, porous puck against channeling.",
        qual_under: "Underdeveloped roast: +1.0 °C to tame sharp acidity.",
        qual_smoky: "Smoky / over-roasted beans: -1.5 °C and lower pressure to reduce bitterness.",
        robusta_high: (pct) => `High Robusta share (${pct}%): lower temp and softer peak to keep crema smooth.`,
        robusta_low: (pct) => `Robusta share (${pct}%): slightly cooler and gentler extraction (more cellulose, less oil).`,
        hl_body: "Highlight body: pressure-driven profile with higher peak pressure and exact stop weight.",
        hl_body_param: "Highlight body: slightly higher target pressure (+0.5 bar) for fuller mouthfeel.",
        hl_sweet: "Highlight sweetness & acidity: flow-driven profile at moderate pressure.",
        hl_sweet_param: "Highlight sweetness & acidity: gentler peak pressure (-0.5 bar) for cleaner sweetness.",
        hl_floral: "Highlight floral / fruity notes: lower pressure, lower flow, and extended pre-infusion.",
        hl_floral_param: "Highlight floral / fruity notes: softer peak pressure (-1.0 bar) to preserve delicate aromatics.",
        hl_choco: "Highlight chocolate & nuts: slightly higher pressure and richer mouthfeel.",
        avoid_sour: "Avoid sourness: +0.5 °C and longer pre-infusion to increase extraction.",
        avoid_sour_no_pi: "Avoid sourness: +0.5 °C to increase extraction.",
        avoid_bitter: "Avoid bitterness: -0.5 °C, lower peak, and smooth declining finish to exact Stop Weight.",
        puck_bad: "Weaker puck prep: gentler pressure and flow to reduce channeling risk.",
        puck_excellent: "Excellent puck prep: profile can safely target peak extraction.",
        fresh_fresh: "Very fresh beans (< 4 days): longer pre-infusion to degas CO₂ and gentler peak against channeling.",
        fresh_fresh_no_pi: "Very fresh beans (< 4 days): gentler peak against CO₂ channeling.",
        fresh_tired: "Tired beans (open for days): +0.5 °C to compensate for lower extraction yield.",
        fresh_old: "Old beans (> 6 weeks): +1.0 °C and softer pressure against tail-end bitterness.",
        default_balanced: "Balanced 4-stage baseline profile as a starting point for dialing in.",
      },
      grind: {
        fresh: "Fresh beans: grind slightly coarser than usual, as excess CO₂ adds puck resistance.",
        tired: "Tired beans: grind slightly finer to compensate for lower resistance.",
        old: "Old beans: grind noticeably finer, as low CO₂ requires finer particles for proper resistance.",
        turbo: "Turbo Shot (6 bar): grind noticeably coarser (target 15–22 s fast flow with minimal channeling).",
        anaerobic: "Anaerobic beans: start slightly coarser, as porous beans extract very fast.",
        decaf: "Decaf beans: grind finer than regular beans to build sufficient puck resistance.",
      },
      credit_prefix: "100% local · Rules adapted from",
      credit_inspired: "inspired by Stéphane Ribes",
    },
  };

  function pgRound1(x) {
    return Math.round(x * 10) / 10;
  }

  function pgRound2(x) {
    return Math.round(x * 100) / 100;
  }

  function pgSanitizeState(raw) {
    const out = { ...PG_DEFAULTS };
    if (!raw || typeof raw !== "object") return out;
    for (const [k, allowed] of Object.entries(PG_VALID)) {
      if (typeof raw[k] === "string" && allowed.has(raw[k])) {
        out[k] = raw[k];
      }
    }
    const d = Number(raw.dose);
    if (Number.isFinite(d)) {
      out.dose = pgRound1(Math.max(7, Math.min(28, d)));
    }
    return out;
  }

  function pgMdEsc(str) {
    return String(str ?? "")
      .replace(/[\r\n]+/g, " ")
      .replace(/\|/g, "\\|")
      .trim();
  }

  function pgStageBounds(st, idx, stages) {
    const targetMin = st.mode === "pressure" ? 1.0 : 0.1;
    const targetMax = st.mode === "pressure" ? 10.0 : 6.0;
    const transMin = 0.5;
    const transMax = 20.0;
    const limitMin = 1.0;
    const limitMax = st.limit.unit === "bar" ? 10.0 : 6.0;
    let stopMin = st.stop.type === "weight" ? 2.0 : 1.0;
    let stopMax = st.stop.type === "weight" ? 160.0 : 45.0;
    // Enforce stage 3 weight stop strictly below stage 4 weight stop (>= 1.0 g gap)
    if (idx === 2 && st.stop.type === "weight" && stages[3]?.stop?.type === "weight") {
      stopMax = Math.max(stopMin, pgRound1(stages[3].stop.value - 1.0));
    } else if (idx === 3 && st.stop.type === "weight" && stages[2]?.stop?.type === "weight") {
      stopMin = Math.min(stopMax, pgRound1(stages[2].stop.value + 1.0));
    }
    return { targetMin, targetMax, transMin, transMax, limitMin, limitMax, stopMin, stopMax };
  }

  function buildGeneratedProfile(rawState, lang = "en", tweaks = null) {
    const L = PG_I18N[lang] || PG_I18N.en;
    const s = pgSanitizeState(rawState);
    const dose = s.dose;
    const archetype = s.archetype;
    const usesPiTime = archetype !== "turbo";
    const usesModeBias = archetype === "rules";

    let temp = 92.5;
    let peakPressure = 8.5;
    let mainFlow = 2.5;
    let preInfTime = 10;
    const notes = [];
    const grindHints = [];

    if (archetype === "blooming") notes.push(L.notes.arch_blooming);
    else if (archetype === "turbo") {
      notes.push(L.notes.arch_turbo);
      grindHints.push(L.grind.turbo);
    } else if (archetype === "lever") notes.push(L.notes.arch_lever);
    else if (archetype === "slayer") notes.push(L.notes.arch_slayer);

    // Roast level
    if (s.roast === "light") {
      temp += 2.0;
      if (usesPiTime) preInfTime += 4;
      peakPressure -= 0.5;
      notes.push(usesPiTime ? L.notes.roast_light : L.notes.roast_light_no_pi);
    } else if (s.roast === "fullcity") {
      temp -= 2.0;
      peakPressure -= 0.5;
      notes.push(L.notes.roast_dark);
    }

    // Processing method
    if (s.process === "washed") {
      temp += 0.5;
      notes.push(L.notes.proc_washed);
    } else if (s.process === "natural") {
      temp -= 0.5;
      peakPressure -= 0.3;
      notes.push(L.notes.proc_natural);
    } else if (s.process === "honey") {
      temp -= 0.3;
      notes.push(L.notes.proc_honey);
    } else if (s.process === "anaerobic") {
      temp -= 1.5;
      peakPressure -= 0.8;
      if (usesPiTime) preInfTime -= 2;
      notes.push(usesPiTime ? L.notes.proc_anaerobic : L.notes.proc_anaerobic_no_pi);
      grindHints.push(L.grind.anaerobic);
    } else if (s.process === "decaf") {
      temp -= 1.5;
      peakPressure -= 1.0;
      if (usesPiTime) preInfTime -= 1;
      notes.push(L.notes.proc_decaf);
      grindHints.push(L.grind.decaf);
    }

    // Roast quality
    if (s.quality === "under") {
      temp += 1.0;
      notes.push(L.notes.qual_under);
    } else if (s.quality === "smoky") {
      temp -= 1.5;
      peakPressure -= 0.5;
      notes.push(L.notes.qual_smoky);
    }

    // Arabica / Robusta blend
    const robustaMap = { "100a": 0, "80a": 0.2, "70a": 0.3, "60a": 0.4, "50a": 0.5, "20a": 0.8, "0a": 1.0 };
    const robustaShare = robustaMap[s.blend] ?? 0;
    if (robustaShare > 0) {
      temp -= 2.0 * robustaShare;
      peakPressure -= 1.0 * robustaShare;
      if (usesPiTime) preInfTime -= 2 * robustaShare;
      const pct = Math.round(robustaShare * 100);
      notes.push(robustaShare >= 0.5 ? L.notes.robusta_high(pct) : L.notes.robusta_low(pct));
    }

    // Highlight (accurate wording for both rules and fixed-mode archetypes)
    let modeBias = "mixed";
    if (s.highlight === "body") {
      peakPressure += 0.5;
      modeBias = "pressure";
      notes.push(usesModeBias ? L.notes.hl_body : L.notes.hl_body_param);
    } else if (s.highlight === "sweet") {
      peakPressure -= 0.5;
      mainFlow = 1.8;
      modeBias = "flow";
      notes.push(usesModeBias ? L.notes.hl_sweet : L.notes.hl_sweet_param);
    } else if (s.highlight === "floral") {
      peakPressure -= 1.0;
      mainFlow = 1.7;
      if (usesPiTime) preInfTime += 2;
      modeBias = "flow";
      notes.push(usesModeBias ? L.notes.hl_floral : L.notes.hl_floral_param);
    } else if (s.highlight === "choco") {
      peakPressure += 0.3;
      mainFlow = 2.2;
      modeBias = "pressure";
      notes.push(L.notes.hl_choco);
    }

    // Avoid
    if (s.avoid === "sour") {
      temp += 0.5;
      if (usesPiTime) preInfTime += 1;
      notes.push(usesPiTime ? L.notes.avoid_sour : L.notes.avoid_sour_no_pi);
    } else if (s.avoid === "bitter") {
      peakPressure -= 0.3;
      temp -= 0.5;
      notes.push(L.notes.avoid_bitter);
    }

    // Intensity -> brew ratio
    const ratioMap = { allonge: 5.0, low: 2.8, medium: 2.2, high: 1.8, ristretto: 1.5 };
    const ratio = ratioMap[s.intensity] ?? 2.2;

    // Puck prep
    if (s.puck === "bad") {
      peakPressure -= 0.5;
      mainFlow -= 0.2;
      notes.push(L.notes.puck_bad);
    } else if (s.puck === "excellent") {
      notes.push(L.notes.puck_excellent);
    }

    // Bean freshness
    if (s.freshness === "fresh") {
      if (usesPiTime) preInfTime += 3;
      peakPressure -= 0.3;
      grindHints.push(L.grind.fresh);
      notes.push(usesPiTime ? L.notes.fresh_fresh : L.notes.fresh_fresh_no_pi);
    } else if (s.freshness === "tired") {
      temp += 0.5;
      if (usesPiTime) preInfTime -= 1;
      grindHints.push(L.grind.tired);
      notes.push(L.notes.fresh_tired);
    } else if (s.freshness === "old") {
      temp += 1.0;
      peakPressure -= 0.4;
      if (usesPiTime) preInfTime -= 2;
      grindHints.push(L.grind.old);
      notes.push(L.notes.fresh_old);
    }

    if (notes.length === 0) {
      notes.push(L.notes.default_balanced);
    }

    // Clamp physical safety bounds
    temp = pgRound1(Math.max(84.0, Math.min(98.0, temp)));
    peakPressure = pgRound1(Math.max(4.5, Math.min(10.0, peakPressure)));
    mainFlow = pgRound1(Math.max(1.0, Math.min(4.5, mainFlow)));
    preInfTime = pgRound1(Math.max(5.0, preInfTime));
    const stopWeight = pgRound1(dose * ratio);

    // Tail weight for Stage 4 Decline so Stage 3 + Stage 4 ALWAYS finish cleanly on stopWeight
    const tailWeight = pgRound1(Math.max(3.5, Math.min(12.0, stopWeight * 0.18)));
    const mainStopWeight = pgRound1(Math.max(2.0, stopWeight - tailWeight));

    let stages = [];
    if (archetype === "blooming") {
      const bloomSec = pgRound1(Math.max(8, Math.min(18, preInfTime + 2)));
      const bloomPeak = pgRound1(Math.min(peakPressure, 7.8));
      const bloomFlow = pgRound1(Math.max(1.6, Math.min(2.3, mainFlow)));
      stages = [
        {
          name: L.stage_names.pi,
          mode: "flow",
          target: { value: 3.5, unit: "ml/s" },
          transitionTime: 2.0,
          limit: { value: 3.0, unit: "bar" },
          stop: { type: "time", value: 4.5, unit: "s" },
          notes: L.stage_notes.pi,
        },
        {
          name: L.stage_names.bloom,
          mode: "flow",
          target: { value: 0.1, unit: "ml/s" },
          transitionTime: 1.0,
          limit: { value: 2.5, unit: "bar" },
          stop: { type: "time", value: bloomSec, unit: "s" },
          notes: L.stage_notes.bloom,
        },
        {
          name: L.stage_names.main,
          mode: "flow",
          target: { value: bloomFlow, unit: "ml/s" },
          transitionTime: 2.0,
          limit: { value: bloomPeak, unit: "bar" },
          stop: { type: "weight", value: mainStopWeight, unit: "g" },
          notes: L.stage_notes.main_flow,
        },
        {
          name: L.stage_names.dec,
          mode: "pressure",
          target: { value: 4.5, unit: "bar" },
          transitionTime: 2.0,
          limit: { value: 4.0, unit: "ml/s" },
          stop: { type: "weight", value: stopWeight, unit: "g" },
          notes: L.stage_notes.dec,
        },
      ];
    } else if (archetype === "turbo") {
      const turboPeak = pgRound1(Math.max(5.5, Math.min(6.5, peakPressure - 1.8)));
      stages = [
        {
          name: L.stage_names.pi,
          mode: "flow",
          target: { value: 4.0, unit: "ml/s" },
          transitionTime: 1.5,
          limit: { value: 3.0, unit: "bar" },
          stop: { type: "time", value: 4.0, unit: "s" },
          notes: L.stage_notes.pi,
        },
        {
          name: L.stage_names.sat,
          mode: "pressure",
          target: { value: turboPeak, unit: "bar" },
          transitionTime: 1.5,
          limit: { value: 5.0, unit: "ml/s" },
          stop: { type: "time", value: 4.0, unit: "s" },
          notes: L.stage_notes.sat,
        },
        {
          name: L.stage_names.main,
          mode: "pressure",
          target: { value: turboPeak, unit: "bar" },
          transitionTime: 1.0,
          limit: { value: 4.8, unit: "ml/s" },
          stop: { type: "weight", value: mainStopWeight, unit: "g" },
          notes: L.stage_notes.main_turbo,
        },
        {
          name: L.stage_names.dec,
          mode: "pressure",
          target: { value: 4.5, unit: "bar" },
          transitionTime: 1.5,
          limit: { value: 4.5, unit: "ml/s" },
          stop: { type: "weight", value: stopWeight, unit: "g" },
          notes: L.stage_notes.dec,
        },
      ];
    } else if (archetype === "lever") {
      const leverPeak = pgRound1(Math.max(7.5, Math.min(9.5, peakPressure + 0.5)));
      const leverMid = pgRound1(Math.max(5.5, leverPeak - 2.2));
      const leverEnd = pgRound1(Math.max(3.8, leverPeak - 4.2));
      stages = [
        {
          name: L.stage_names.pi,
          mode: "pressure",
          target: { value: 3.0, unit: "bar" },
          transitionTime: 3.0,
          limit: { value: 3.5, unit: "ml/s" },
          stop: { type: "time", value: preInfTime, unit: "s" },
          notes: L.stage_notes.pi,
        },
        {
          name: L.stage_names.sat,
          mode: "pressure",
          target: { value: leverPeak, unit: "bar" },
          transitionTime: 2.0,
          limit: { value: 4.5, unit: "ml/s" },
          stop: { type: "time", value: 6.0, unit: "s" },
          notes: L.stage_notes.sat,
        },
        {
          name: L.stage_names.main,
          mode: "pressure",
          target: { value: leverMid, unit: "bar" },
          transitionTime: 8.0,
          limit: { value: 4.5, unit: "ml/s" },
          stop: { type: "weight", value: mainStopWeight, unit: "g" },
          notes: L.stage_notes.main_lever,
        },
        {
          name: L.stage_names.dec,
          mode: "pressure",
          target: { value: leverEnd, unit: "bar" },
          transitionTime: 4.0,
          limit: { value: 4.5, unit: "ml/s" },
          stop: { type: "weight", value: stopWeight, unit: "g" },
          notes: L.stage_notes.dec,
        },
      ];
    } else if (archetype === "slayer") {
      const slayerPeak = pgRound1(Math.max(7.5, Math.min(9.2, peakPressure + 0.3)));
      const slayerPi = pgRound1(Math.max(10.0, preInfTime + 3));
      stages = [
        {
          name: L.stage_names.pi,
          mode: "flow",
          target: { value: 1.2, unit: "ml/s" },
          transitionTime: 3.0,
          limit: { value: 2.5, unit: "bar" },
          stop: { type: "time", value: slayerPi, unit: "s" },
          notes: L.stage_notes.pi,
        },
        {
          name: L.stage_names.sat,
          mode: "pressure",
          target: { value: slayerPeak, unit: "bar" },
          transitionTime: 2.5,
          limit: { value: 4.5, unit: "ml/s" },
          stop: { type: "time", value: 6.0, unit: "s" },
          notes: L.stage_notes.sat,
        },
        {
          name: L.stage_names.main,
          mode: "pressure",
          target: { value: slayerPeak, unit: "bar" },
          transitionTime: 1.0,
          limit: { value: 4.5, unit: "ml/s" },
          stop: { type: "weight", value: mainStopWeight, unit: "g" },
          notes: L.stage_notes.main_pressure,
        },
        {
          name: L.stage_names.dec,
          mode: "pressure",
          target: { value: 5.0, unit: "bar" },
          transitionTime: 2.5,
          limit: { value: 4.5, unit: "ml/s" },
          stop: { type: "weight", value: stopWeight, unit: "g" },
          notes: L.stage_notes.dec,
        },
      ];
    } else {
      const satPressure = pgRound1(Math.max(4.5, peakPressure - 3.0));
      const declinePressure = pgRound1(Math.max(4.5, peakPressure - 3.0));
      stages = [
        {
          name: L.stage_names.pi,
          mode: "flow",
          target: { value: 2.5, unit: "ml/s" },
          transitionTime: 5.0,
          limit: { value: 3.5, unit: "bar" },
          stop: { type: "time", value: preInfTime, unit: "s" },
          notes: L.stage_notes.pi,
        },
        {
          name: L.stage_names.sat,
          mode: "pressure",
          target: { value: satPressure, unit: "bar" },
          transitionTime: 1.5,
          limit: { value: 5.0, unit: "ml/s" },
          stop: { type: "time", value: 6.0, unit: "s" },
          notes: L.stage_notes.sat,
        },
        modeBias === "flow"
          ? {
              name: L.stage_names.main,
              mode: "flow",
              target: { value: mainFlow, unit: "ml/s" },
              transitionTime: 1.5,
              limit: { value: peakPressure, unit: "bar" },
              stop: { type: "weight", value: mainStopWeight, unit: "g" },
              notes: L.stage_notes.main_flow,
            }
          : {
              name: L.stage_names.main,
              mode: "pressure",
              target: { value: peakPressure, unit: "bar" },
              transitionTime: 1.5,
              limit: { value: 5.0, unit: "ml/s" },
              stop: { type: "weight", value: mainStopWeight, unit: "g" },
              notes: L.stage_notes.main_pressure,
            },
        {
          name: L.stage_names.dec,
          mode: "pressure",
          target: { value: declinePressure, unit: "bar" },
          transitionTime: 1.5,
          limit: { value: 5.0, unit: "ml/s" },
          stop: { type: "weight", value: stopWeight, unit: "g" },
          notes: L.stage_notes.dec,
        },
      ];
    }

    // Snapshot un-tweaked base values so fine-tune deltas can be cleanly clamped
    const baseTemp = temp;
    const baseStages = stages.map((st) => ({
      mode: st.mode,
      target: st.target.value,
      targetUnit: st.target.unit,
      trans: st.transitionTime,
      limit: st.limit.value,
      limitUnit: st.limit.unit,
      stop: st.stop.value,
      stopType: st.stop.type,
    }));

    // Apply optional live fine-tune overrides (dropping unit/mode mismatches!)
    if (tweaks && typeof tweaks === "object") {
      if (Number.isFinite(Number(tweaks.tempDelta))) {
        temp = pgRound1(Math.max(84.0, Math.min(98.0, temp + Number(tweaks.tempDelta))));
      }
      if (tweaks.stages && typeof tweaks.stages === "object") {
        // Apply Stage 4 stop first so Stage 3 can respect Stage 4's tweaked stop cleanly
        const order = [0, 1, 3, 2];
        for (const idx of order) {
          const st = stages[idx];
          const ov = tweaks.stages[idx];
          if (!st || !ov || typeof ov !== "object") continue;
          const b = pgStageBounds(st, idx, stages);
          if (
            Number.isFinite(Number(ov.targetDelta)) &&
            (!ov.targetUnit || ov.targetUnit === st.target.unit)
          ) {
            st.target.value = pgRound1(
              Math.max(b.targetMin, Math.min(b.targetMax, st.target.value + Number(ov.targetDelta)))
            );
          }
          if (Number.isFinite(Number(ov.transDelta))) {
            st.transitionTime = pgRound1(
              Math.max(b.transMin, Math.min(b.transMax, st.transitionTime + Number(ov.transDelta)))
            );
          }
          if (
            Number.isFinite(Number(ov.limitDelta)) &&
            (!ov.limitUnit || ov.limitUnit === st.limit.unit)
          ) {
            st.limit.value = pgRound1(
              Math.max(b.limitMin, Math.min(b.limitMax, st.limit.value + Number(ov.limitDelta)))
            );
          }
          if (
            Number.isFinite(Number(ov.stopDelta)) &&
            (!ov.stopType || ov.stopType === st.stop.type)
          ) {
            const bNow = pgStageBounds(st, idx, stages);
            st.stop.value = pgRound1(
              Math.max(bNow.stopMin, Math.min(bNow.stopMax, st.stop.value + Number(ov.stopDelta)))
            );
          }
        }
        // Final invariant guard: Stage 3 weight stop strictly <= Stage 4 weight stop - 1.0 g
        if (stages[2]?.stop?.type === "weight" && stages[3]?.stop?.type === "weight") {
          if (stages[2].stop.value > stages[3].stop.value - 1.0) {
            stages[2].stop.value = pgRound1(Math.max(2.0, stages[3].stop.value - 1.0));
          }
        }
      }
    }

    const finalStage = stages[stages.length - 1];
    const effectiveStopWeight =
      finalStage?.stop?.type === "weight" ? finalStage.stop.value : stopWeight;
    const effectivePeakPressure = pgRound1(
      Math.max(
        ...stages.map((st) => (st.mode === "pressure" ? st.target.value : st.limit.value))
      )
    );

    return {
      archetype,
      dose,
      temp,
      baseTemp,
      ratio: pgRound2(effectiveStopWeight / dose),
      stopWeight: effectiveStopWeight,
      peakPressure: effectivePeakPressure,
      preInfTime: stages[0]?.stop?.type === "time" ? stages[0].stop.value : preInfTime,
      mainFlow,
      stages,
      baseStages,
      notes,
      grindHint: grindHints.join(" "),
    };
  }

  function simulateGeneratedProfile(profile, dose, archetype = "rules") {
    // Realistic MARO Model 1 physical approximation:
    // 1) Headroom Filling (~5.5 ml chamber): water fills freely while pressure builds softly (no early spike!).
    // 2) Progressive Puck Wetting: dry puck resistance scales smoothly from 0.18x -> 1.0x as water traverses it
    //    (~dose * 0.62 ml to breakthrough so first drops hit the cup ~5–10 s into a real MARO shot).
    // 3) Puck Erosion: after saturation, hydraulic resistance softens up to ~25% across extraction.
    const points = [];
    let t = 0;
    const dt = 0.2;
    const safeDose = Math.max(7, Math.min(28, Number(dose) || 18));
    const headspaceVol = 5.5;
    const puckAbsorbVol = safeDose * 0.62;
    const baseResistance = archetype === "turbo" ? 1.85 : 3.25;

    let totalVolume = 0;
    let weight = 0;
    let firstDrip = null;
    let lastPressure = 0;
    let lastFlow = 0;

    for (const stage of profile.stages) {
      let stageT = 0;
      const startPressure = lastPressure;
      const startFlow = lastFlow;
      const targetVal = stage.target.value;
      const trans = Math.max(0.2, stage.transitionTime || 1);

      const st = stage.stop;
      const stageLimit = st.type === "time" ? Math.min(120, pgRound1(st.value)) : 120;
      while (stageT < stageLimit && t < 180) {
        const step = Math.min(dt, stageLimit - stageT, 180 - t);
        const ramp = Math.min(stageT / trans, 1);
        const headspaceFilled = Math.min(1.0, totalVolume / headspaceVol);
        const wetFrac = Math.min(1.0, Math.max(0, (totalVolume - headspaceVol) / puckAbsorbVol));
        const erodedRatio = Math.min(0.25, Math.max(0, weight / Math.max(18, profile.stopWeight)) * 0.25);
        // Resistance grows smoothly during dry-puck saturation, then erodes gently during extraction
        const saturationFactor = 0.18 + 0.82 * Math.sqrt(wetFrac);
        const resistance = Math.max(0.65, baseResistance * saturationFactor * (1.0 - erodedRatio));

        let p;
        let f;
        if (stage.mode === "pressure") {
          const desiredP = startPressure + (targetVal - startPressure) * ramp;
          if (headspaceFilled < 1.0) {
            f = Math.min(stage.limit.value, Math.max(2.4, stage.limit.value * 0.78));
            p = Math.min(desiredP, 0.25 + headspaceFilled * headspaceFilled * Math.min(desiredP, 1.8));
          } else {
            const unlimF = desiredP / resistance;
            if (unlimF > stage.limit.value) {
              // Flow limit binds: pressure settles to what produces limit flow through puck
              f = stage.limit.value;
              p = Math.min(desiredP, Math.max(0.1, f * resistance));
            } else {
              p = desiredP;
              f = Math.max(0.1, unlimF);
            }
          }
        } else {
          const desiredF = startFlow + (targetVal - startFlow) * ramp;
          if (headspaceFilled < 1.0) {
            // Pure headspace fill: never falls into full puck resistance below 0.8 ml/s!
            f = desiredF;
            p = Math.min(stage.limit.value, 0.15 + headspaceFilled * headspaceFilled * Math.min(stage.limit.value, 1.2));
          } else if (desiredF <= 0.15) {
            // Blooming soak: gentle pressure decay
            f = desiredF;
            p = Math.min(stage.limit.value, Math.max(0.35, lastPressure * 0.965));
          } else {
            const naturalP = desiredF * resistance;
            if (naturalP > stage.limit.value) {
              p = stage.limit.value;
              f = Math.min(desiredF, Math.max(0.1, p / resistance));
            } else {
              f = desiredF;
              p = Math.max(0.1, naturalP);
            }
          }
        }

        points.push({
          t: pgRound1(t),
          p: pgRound1(p),
          f: pgRound1(f),
          w: pgRound1(weight),
          stage: stage.name,
        });
        lastPressure = p;
        lastFlow = f;

        totalVolume += f * step;
        t = pgRound1(t + step);
        stageT = pgRound1(stageT + step);
        weight = Math.max(0, totalVolume - (headspaceVol + puckAbsorbVol));
        if (firstDrip === null && weight >= 0.3) {
          firstDrip = pgRound1(t);
        }

        if (st.type === "pressure" && p >= st.value) break;
        if (st.type === "flow" && f >= st.value) break;
        if (st.type === "weight" && weight >= st.value) break;
      }
    }

    if (points.length) {
      points.push({ ...points[points.length - 1], t, w: pgRound1(weight) });
    }
    return {
      points,
      totalTime: pgRound1(t),
      finalWeight: pgRound1(weight),
      firstDrip: firstDrip ?? pgRound1(Math.min(t, 6.0)),
    };
  }

  class MaroProfileGeneratorCard extends MaroBaseCard {
    static getConfigElement() {
      return document.createElement("maro-profile-generator-card-editor");
    }

    static getStubConfig() {
      return {};
    }

    constructor() {
      super();
      const saved = this._loadSavedState();
      this._pg = saved.pg;
      this._tweaks = saved.tweaks;
      this._presets = this._loadPresets();
      this._presetError = "";
      this._onPresetStorage = (event) => {
        if (event.key === PG_PRESETS_KEY || event.key === null) {
          this._presets = this._loadPresets();
          this._render();
        }
      };
      this._viewMode = "extreme"; // 'extreme' | 'expert'
      this._showFineTune = false;
      this._showOverlay = false;
      this._showSaveBar = false;
      this._presetDraftName = "";
      this._checkedStages = new Set();
      this._doseAutoApplied = false;
      this._draggingDose = false;
      this._copiedTimer = null;
      this._copiedMode = null;
      this._copyFailed = false;
      this._coachToast = "";
      this._lastSim = null;
      this._lastProfile = null;
      this._chartMeta = null;
      this._lastExtStamp = "";
    }

    connectedCallback() {
      window.addEventListener("storage", this._onPresetStorage);
      if (this.shadowRoot && !this.shadowRoot.innerHTML) {
        this._render();
      }
    }

    disconnectedCallback() {
      window.removeEventListener("storage", this._onPresetStorage);
      this._draggingDose = false;
      this._copiedMode = null;
      this._copyFailed = false;
      if (this._copiedTimer) {
        clearTimeout(this._copiedTimer);
        this._copiedTimer = null;
      }
    }

    getCardSize() {
      return 11;
    }

    getGridOptions() {
      return { columns: "full", min_columns: 8 };
    }

    setConfig(config) {
      this._setConfig(config);
      if (this._config.default_dose !== undefined && !this._hasSavedState()) {
        const d = Number(this._config.default_dose);
        if (Number.isFinite(d) && d >= 7 && d <= 28) {
          this._pg.dose = pgRound1(d);
        }
      }
      this._render();
    }

    // Live value of the Mahlkönig E64 WS first, then the last known setting.
    _grindSensors(hass) {
      if (!this._grinderIds || this._grinderIds.entities !== hass.entities) {
        const found = findEntities(hass, GRINDER_DOMAIN);
        this._grinderIds = {
          entities: hass.entities,
          ids: [...(found["sensor.grind_setting_live"] || []), ...(found["sensor.grind_setting"] || [])],
        };
      }
      return this._grinderIds.ids;
    }

    _computeExternalSensorStamp(hass) {
      if (!hass?.states) return "";
      const ids = [];
      if (this._config?.dose_entity) ids.push(this._config.dose_entity);
      if (this._config?.grinder_entity) ids.push(this._config.grinder_entity);
      ids.push(...this._grindSensors(hass));
      return ids
        .map((id) => {
          const st = hass.states[id];
          return st ? `${id}:${st.state}` : "";
        })
        .filter(Boolean)
        .join("|");
    }

    set hass(hass) {
      const first = !this._hass;
      this._hass = hass;
      const maroStamp = this._computeEntityStamp(hass);
      const extStamp = this._computeExternalSensorStamp(hass);
      if (first) {
        this._lastEntityStamp = maroStamp;
        this._lastExtStamp = extStamp;
        this._tryAutoSyncDose();
        this._render();
        this._fetchBootstrap(true);
      } else if (maroStamp && maroStamp !== this._lastEntityStamp) {
        this._lastEntityStamp = maroStamp;
        this._lastExtStamp = extStamp;
        this._fetchBootstrap(true);
      } else if (extStamp !== this._lastExtStamp) {
        this._lastExtStamp = extStamp;
        // Live grinder dial or dose entity changed -> re-render Coach & badge without extra WS call
        this._render();
      } else {
        this._updateLiveHeaderBadges();
      }
    }

    async _onStateLoaded() {
      this._tryAutoSyncDose();
    }

    _hasSavedState() {
      try {
        return Boolean(
          window.localStorage.getItem(PG_STORAGE_KEY) ||
            window.localStorage.getItem(PG_STORAGE_KEY_V1)
        );
      } catch {
        return false;
      }
    }

    _loadSavedState() {
      try {
        let raw = window.localStorage.getItem(PG_STORAGE_KEY);
        if (!raw) {
          const legacy = window.localStorage.getItem(PG_STORAGE_KEY_V1);
          if (legacy) {
            const parsedV1 = JSON.parse(legacy);
            const migrated = { pg: pgSanitizeState(parsedV1), tweaks: {} };
            window.localStorage.setItem(PG_STORAGE_KEY, JSON.stringify(migrated));
            return migrated;
          }
          return { pg: { ...PG_DEFAULTS }, tweaks: {} };
        }
        const parsed = JSON.parse(raw);
        if (parsed && typeof parsed === "object") {
          const srcPg = parsed.pg && typeof parsed.pg === "object" ? parsed.pg : parsed;
          const srcTw = parsed.tweaks && typeof parsed.tweaks === "object" ? parsed.tweaks : {};
          return { pg: pgSanitizeState(srcPg), tweaks: srcTw };
        }
      } catch {
        // Ignore storage errors or corrupted JSON
      }
      return { pg: { ...PG_DEFAULTS }, tweaks: {} };
    }

    _saveState() {
      try {
        window.localStorage.setItem(
          PG_STORAGE_KEY,
          JSON.stringify({ pg: this._pg, tweaks: this._tweaks })
        );
      } catch {
        // Ignore storage errors
      }
    }

    _loadPresets(strict = false) {
      try {
        const raw = window.localStorage.getItem(PG_PRESETS_KEY);
        const parsed = raw ? JSON.parse(raw) : [];
        if (!Array.isArray(parsed) || (strict && parsed.length > 12)) {
          throw new Error("Invalid preset list");
        }
        return parsed
          .filter((pr) => pr && typeof pr === "object" && typeof pr.name === "string" && pr.name.trim())
          .map((pr) => ({
            name: pr.name.trim().slice(0, 48),
            pg: pgSanitizeState(pr.pg),
            tweaks: pr.tweaks && typeof pr.tweaks === "object" ? pr.tweaks : {},
          }))
          .slice(0, 12);
      } catch (err) {
        if (strict) throw err;
        return [];
      }
    }

    async _updatePreset(name, next, expected) {
      try {
        this._presetError = await withPresetLock(() => {
          const latest = this._loadPresets(true);
          this._presets = latest;
          const existing = latest.find((p) => p.name === name);
          if (JSON.stringify(existing) !== JSON.stringify(expected)) return "preset_conflict";
          if (next && !existing && latest.length >= 12) return "preset_full";
          const updated = latest.filter((p) => p.name !== name);
          if (next) updated.unshift(next);
          window.localStorage.setItem(PG_PRESETS_KEY, JSON.stringify(updated));
          this._presets = updated;
          return "";
        });
      } catch {
        this._presetError = "preset_error";
      }
      if (next && !this._presetError) {
        this._showSaveBar = false;
        this._presetDraftName = "";
      }
      this._render();
    }

    _hasTweaks(profile) {
      if (!profile) return false;
      if (Math.abs(profile.temp - profile.baseTemp) > 0.01) return true;
      return profile.stages.some((st, idx) => {
        const bs = profile.baseStages[idx];
        return (
          bs &&
          (Math.abs(st.target.value - bs.target) > 0.01 ||
            Math.abs(st.transitionTime - bs.trans) > 0.01 ||
            Math.abs(st.limit.value - bs.limit) > 0.01 ||
            Math.abs(st.stop.value - bs.stop) > 0.01)
        );
      });
    }

    _applyTweak(stageIdx, key, delta) {
      const lang = getLang(this._labels);
      const cur = buildGeneratedProfile(this._pg, lang, this._tweaks);
      if (stageIdx === null) {
        const nextTemp = pgRound1(Math.max(84.0, Math.min(98.0, cur.temp + delta)));
        const effDelta = pgRound1(nextTemp - cur.baseTemp);
        if (effDelta === 0) delete this._tweaks.tempDelta;
        else this._tweaks.tempDelta = effDelta;
      } else {
        const st = cur.stages[stageIdx];
        const bs = cur.baseStages[stageIdx];
        if (!st || !bs) return;
        const b = pgStageBounds(st, stageIdx, cur.stages);
        this._tweaks.stages = this._tweaks.stages || {};
        const ov = (this._tweaks.stages[stageIdx] = this._tweaks.stages[stageIdx] || {});

        if (key === "targetDelta") {
          const nextVal = pgRound1(Math.max(b.targetMin, Math.min(b.targetMax, st.target.value + delta)));
          const eff = pgRound1(nextVal - bs.target);
          if (eff === 0) {
            delete ov.targetDelta;
            delete ov.targetUnit;
          } else {
            ov.targetDelta = eff;
            ov.targetUnit = st.target.unit;
          }
        } else if (key === "transDelta") {
          const nextVal = pgRound1(Math.max(b.transMin, Math.min(b.transMax, st.transitionTime + delta)));
          const eff = pgRound1(nextVal - bs.trans);
          if (eff === 0) delete ov.transDelta;
          else ov.transDelta = eff;
        } else if (key === "limitDelta") {
          const nextVal = pgRound1(Math.max(b.limitMin, Math.min(b.limitMax, st.limit.value + delta)));
          const eff = pgRound1(nextVal - bs.limit);
          if (eff === 0) {
            delete ov.limitDelta;
            delete ov.limitUnit;
          } else {
            ov.limitDelta = eff;
            ov.limitUnit = st.limit.unit;
          }
        } else if (key === "stopDelta") {
          const nextVal = pgRound1(Math.max(b.stopMin, Math.min(b.stopMax, st.stop.value + delta)));
          const eff = pgRound1(nextVal - bs.stop);
          if (eff === 0) {
            delete ov.stopDelta;
            delete ov.stopType;
          } else {
            ov.stopDelta = eff;
            ov.stopType = st.stop.type;
          }
        }
        this._checkedStages.delete(stageIdx);
      }
      this._saveState();
      this._render();
    }

    _getHaDose() {
      const entId = this._config?.dose_entity;
      if (entId && this._hass?.states?.[entId]) {
        const val = Number(this._hass.states[entId].state);
        if (Number.isFinite(val) && val >= 7 && val <= 28) return pgRound1(val);
      }
      const wsDose = Number(this._state?.latest_shot?.dose);
      if (Number.isFinite(wsDose) && wsDose >= 7 && wsDose <= 28) return pgRound1(wsDose);
      if (this._hass?.states) {
        const key = findEntities(this._hass, DOMAIN)["sensor.last_shot_dose"]?.[0];
        if (this._hass.states[key]) {
          const val = Number(this._hass.states[key].state);
          if (Number.isFinite(val) && val >= 7 && val <= 28) return pgRound1(val);
        }
      }
      return null;
    }

    _getHaGrindSetting() {
      const entId = this._config?.grinder_entity;
      if (entId && this._hass?.states?.[entId]) {
        const st = this._hass.states[entId];
        const val = Number(st.state);
        if (Number.isFinite(val) && val > 0) {
          return {
            value: pgRound1(val),
            unit: String(st.attributes?.unit_of_measurement || "").trim(),
          };
        }
      }
      if (this._hass?.states) {
        for (const id of this._grindSensors(this._hass)) {
          const st = this._hass.states[id];
          if (st) {
            const val = Number(st.state);
            if (Number.isFinite(val) && val > 0) {
              return {
                value: pgRound1(val),
                unit: String(st.attributes?.unit_of_measurement || "µm").trim(),
              };
            }
          }
        }
      }
      return null;
    }

    _getActiveBeanLabel() {
      const lp = this._state?.local?.active_profile;
      if (lp && (lp.roaster || lp.coffee)) {
        return [lp.roaster, lp.coffee].filter(Boolean).join(" · ");
      }
      const ls = this._state?.latest_shot;
      if (ls && (ls.roaster || ls.coffee)) {
        return [nestedName(ls.roaster), nestedName(ls.coffee)].filter(Boolean).join(" · ");
      }
      return "";
    }

    _tryAutoSyncDose() {
      if (this._doseAutoApplied || this._hasSavedState() || this._config?.default_dose !== undefined) {
        return;
      }
      const haDose = this._getHaDose();
      if (haDose !== null) {
        this._pg.dose = haDose;
        this._doseAutoApplied = true;
      }
    }

    _updateLiveHeaderBadges() {
      const haDose = this._getHaDose();
      const syncBtn = this.shadowRoot?.getElementById("btn-sync-dose");
      if (syncBtn && haDose !== null) {
        const lang = getLang(this._labels);
        const L = PG_I18N[lang] || PG_I18N.en;
        const same = Math.abs(haDose - Number(this._pg.dose)) < 0.05;
        syncBtn.textContent = same
          ? `✓ ${haDose.toFixed(1)} g (${L.synced_ha_dose})`
          : `⚡ ${haDose.toFixed(1)} g ${L.sync_ha_dose}`;
        syncBtn.classList.toggle("ok-pill", same);
      }
    }

    _adaptFromLastShot(L) {
      const shot = this._state?.latest_shot;
      const ana = this._state?.latest_analytics;
      if (!shot) return;

      const d = Number(shot.dose);
      if (Number.isFinite(d) && d >= 7 && d <= 28) {
        this._pg.dose = pgRound1(d);
      }
      const ratio = Number(ana?.brew_ratio ?? brewRatio(shot));
      if (Number.isFinite(ratio) && ratio > 0) {
        if (ratio <= 1.65) this._pg.intensity = "ristretto";
        else if (ratio <= 2.0) this._pg.intensity = "high";
        else if (ratio <= 2.5) this._pg.intensity = "medium";
        else if (ratio <= 3.6) this._pg.intensity = "low";
        else this._pg.intensity = "allonge";
      }
      if (
        ana?.channeling_level === "high" ||
        ana?.channeling_level === "severe" ||
        ana?.channeling_level === "moderate"
      ) {
        this._pg.puck = "bad";
      }
      if (ana?.flow_category === "turbo" && (ana?.brew_ratio || 2) >= 2.2) {
        this._pg.avoid = "sour";
      } else if (ana?.flow_category === "restricted") {
        this._pg.avoid = "bitter";
      }
      this._tweaks = {};
      this._checkedStages.clear();
      this._showOverlay = true;
      this._coachToast = L.coach_adapted_toast;
      this._saveState();
      this._render();
      setTimeout(() => {
        this._coachToast = "";
        const el = this.shadowRoot?.getElementById("pg-coach-toast");
        if (el) el.remove();
      }, 2600);
    }

    _buildSvgChart(sim, profile, L) {
      const W = 680;
      const H = 236;
      const pad = { l: 38, r: 38, t: 22, b: 26 };
      const innerW = W - pad.l - pad.r;
      const innerH = H - pad.t - pad.b;

      const actualShot = this._showOverlay ? this._state?.latest_shot : null;
      const actTimes = actualShot?.time || [];
      const actPress = actualShot?.pressure || [];
      const actFlow = actualShot?.flow || [];
      const hasActual = actTimes.length > 1;
      const actDuration = hasActual ? Number(actTimes[actTimes.length - 1]) || 0 : 0;

      const tMax = Math.max(sim.totalTime, hasActual ? actDuration : 0, 1);
      const pMax = 12;
      let maxObservedFlow = 6.0;
      for (const pt of sim.points) {
        if (pt.f > maxObservedFlow) maxObservedFlow = pt.f;
      }
      if (hasActual) {
        for (let i = 0; i < actFlow.length; i++) {
          const fv = Number(actFlow[i]);
          if (Number.isFinite(fv) && fv > maxObservedFlow) maxObservedFlow = fv;
        }
      }
      const fMax = Math.ceil(Math.min(10, maxObservedFlow));
      const wMax = Math.max(profile.stopWeight * 1.12, 20);

      const xs = (t) => pad.l + (t / tMax) * innerW;
      const ysP = (p) => H - pad.b - (Math.min(Math.max(0, p), pMax) / pMax) * innerH;
      const ysF = (f) => H - pad.b - (Math.min(Math.max(0, f), fMax) / fMax) * innerH;
      const ysW = (w) => H - pad.b - (Math.min(Math.max(0, w), wMax) / wMax) * innerH;

      this._chartMeta = { W, H, pad, innerW, innerH, tMax, pMax, fMax, wMax, hasActual };

      const boundaries = [];
      let prevStage = sim.points[0]?.stage || "";
      for (let i = 1; i < sim.points.length; i++) {
        if (sim.points[i].stage !== prevStage) {
          boundaries.push({ t: sim.points[i].t, next: sim.points[i].stage });
          prevStage = sim.points[i].stage;
        }
      }

      let bands = "";
      let labels = "";
      let segStart = 0;
      let segName = sim.points[0]?.stage || "";
      const allSegs = [...boundaries, { t: sim.totalTime, next: "" }];
      allSegs.forEach((b, idx) => {
        const x1 = xs(segStart);
        const x2 = xs(b.t);
        if (idx % 2 === 0) {
          bands += `<rect x="${x1.toFixed(1)}" y="${pad.t}" width="${Math.max(0, x2 - x1).toFixed(1)}" height="${innerH}" fill="rgba(197,91,197,0.06)"/>`;
        }
        if (idx > 0) {
          bands += `<line x1="${x1.toFixed(1)}" y1="${pad.t}" x2="${x1.toFixed(1)}" y2="${H - pad.b}" stroke="rgba(197,91,197,0.22)" stroke-width="1" stroke-dasharray="3,3"/>`;
        }
        if (x2 - x1 > 34) {
          const mid = (x1 + x2) / 2;
          labels += `<text x="${mid.toFixed(1)}" y="${pad.t - 6}" fill="var(--maro-muted)" font-size="9.5" font-weight="700" text-anchor="middle" letter-spacing="0.4">${esc(segName.toUpperCase())}</text>`;
        }
        segStart = b.t;
        segName = b.next;
      });

      let grid = "";
      for (let i = 0; i <= 4; i++) {
        const y = pad.t + (i / 4) * innerH;
        const pv = pMax - (i / 4) * pMax;
        const fv = fMax - (i / 4) * fMax;
        grid += `<line x1="${pad.l}" y1="${y.toFixed(1)}" x2="${W - pad.r}" y2="${y.toFixed(1)}" stroke="var(--maro-border)" stroke-width="1"/>`;
        grid += `<text x="${pad.l - 7}" y="${(y + 3.5).toFixed(1)}" fill="var(--maro-accent-text)" font-size="10" font-weight="600" text-anchor="end">${pv.toFixed(0)}</text>`;
        grid += `<text x="${W - pad.r + 7}" y="${(y + 3.5).toFixed(1)}" fill="var(--maro-flow-text)" font-size="10" font-weight="600" text-anchor="start">${fv.toFixed(1)}</text>`;
      }
      const xTicks = 6;
      for (let i = 0; i <= xTicks; i++) {
        const x = pad.l + (i / xTicks) * innerW;
        const tv = (i / xTicks) * tMax;
        grid += `<text x="${x.toFixed(1)}" y="${H - 6}" fill="var(--maro-muted)" font-size="10" text-anchor="middle">${tv.toFixed(0)}s</text>`;
      }

      let actualPaths = "";
      if (hasActual) {
        const step = Math.max(1, Math.floor(actTimes.length / 160));
        const apPts = [];
        const afPts = [];
        for (let i = 0; i < actTimes.length; i += step) {
          const tv = Number(actTimes[i]);
          if (!Number.isFinite(tv)) continue;
          const x = xs(tv).toFixed(1);
          if (actPress[i] != null) apPts.push(`${x},${ysP(Number(actPress[i]) || 0).toFixed(1)}`);
          if (actFlow[i] != null) afPts.push(`${x},${ysF(Number(actFlow[i]) || 0).toFixed(1)}`);
        }
        if (apPts.length > 1) {
          actualPaths += `<path d="M ${apPts.join(" L ")}" fill="none" stroke="#ffffff" stroke-width="1.8" stroke-dasharray="5,3" opacity="0.65"/>`;
        }
        if (afPts.length > 1) {
          actualPaths += `<path d="M ${afPts.join(" L ")}" fill="none" stroke="var(--maro-teal)" stroke-width="1.5" stroke-dasharray="3,3" opacity="0.65"/>`;
        }
      }

      const pPts = sim.points.map((pt) => `${xs(pt.t).toFixed(1)},${ysP(pt.p).toFixed(1)}`);
      const fPts = sim.points.map((pt) => `${xs(pt.t).toFixed(1)},${ysF(pt.f).toFixed(1)}`);
      const wPts = sim.points.map((pt) => `${xs(pt.t).toFixed(1)},${ysW(pt.w).toFixed(1)}`);

      const pPath = pPts.length ? `M ${pPts.join(" L ")}` : "";
      const fPath = fPts.length ? `M ${fPts.join(" L ")}` : "";
      const wPath = wPts.length ? `M ${wPts.join(" L ")}` : "";
      const pArea =
        pPts.length > 1
          ? `M ${xs(sim.points[0].t).toFixed(1)},${H - pad.b} L ${pPts.join(" L ")} L ${xs(sim.points[sim.points.length - 1].t).toFixed(1)},${H - pad.b} Z`
          : "";

      return `
        <svg id="pg-svg" viewBox="0 0 ${W} ${H}" width="100%" style="display:block;height:auto;cursor:crosshair;touch-action:pan-y;" role="img" aria-label="${esc(L.chart_title)}">
          <defs>
            <linearGradient id="pg-press-fill" x1="0" y1="0" x2="0" y2="1">
              <stop offset="0%" stop-color="#c55bc5" stop-opacity="0.26"/>
              <stop offset="100%" stop-color="#c55bc5" stop-opacity="0.01"/>
            </linearGradient>
          </defs>
          ${bands}
          ${grid}
          ${labels}
          ${pArea ? `<path d="${pArea}" fill="url(#pg-press-fill)"/>` : ""}
          ${actualPaths}
          ${wPath ? `<path d="${wPath}" fill="none" stroke="var(--maro-gold)" stroke-width="1.6" stroke-dasharray="4,3" opacity="0.8"/>` : ""}
          ${fPath ? `<path d="${fPath}" fill="none" stroke="var(--maro-flow)" stroke-width="2.2" stroke-linejoin="round"/>` : ""}
          ${pPath ? `<path d="${pPath}" fill="none" stroke="var(--maro-accent-bright)" stroke-width="2.6" stroke-linejoin="round"/>` : ""}
          <g id="pg-hover-layer"></g>
        </svg>
      `;
    }

    _updateHoverCrosshair(clientX, L) {
      const svg = this.shadowRoot?.getElementById("pg-svg");
      const hoverLayer = this.shadowRoot?.getElementById("pg-hover-layer");
      const readout = this.shadowRoot?.getElementById("pg-hover-readout");
      const sim = this._lastSim;
      const meta = this._chartMeta;
      if (!svg || !hoverLayer || !sim || !meta || !sim.points.length) return;

      const rect = svg.getBoundingClientRect();
      if (rect.width < 10) return;
      const svgX = ((clientX - rect.left) / rect.width) * meta.W;
      const rel = Math.max(0, Math.min(1, (svgX - meta.pad.l) / Math.max(1, meta.innerW)));
      const hoverT = rel * meta.tMax;
      const x = meta.pad.l + (hoverT / meta.tMax) * meta.innerW;

      const inSimRange = hoverT <= sim.totalTime + 0.15;
      let simPt = null;
      if (inSimRange) {
        let bestDist = Infinity;
        for (const pt of sim.points) {
          const d = Math.abs(pt.t - hoverT);
          if (d < bestDist) {
            bestDist = d;
            simPt = pt;
          }
        }
      }

      // Sample actual overlay shot at hoverT if enabled
      let actP = null;
      let actF = null;
      if (meta.hasActual && this._state?.latest_shot?.time?.length > 1) {
        const at = this._state.latest_shot.time;
        const ap = this._state.latest_shot.pressure || [];
        const af = this._state.latest_shot.flow || [];
        if (hoverT <= Number(at[at.length - 1]) + 0.2) {
          let bestIdx = 0;
          let bestD = Infinity;
          for (let i = 0; i < at.length; i++) {
            const d = Math.abs(Number(at[i]) - hoverT);
            if (d < bestD) {
              bestD = d;
              bestIdx = i;
            }
          }
          if (ap[bestIdx] != null) actP = Number(ap[bestIdx]);
          if (af[bestIdx] != null) actF = Number(af[bestIdx]);
        }
      }

      const ysP = (p) => meta.H - meta.pad.b - (Math.min(Math.max(0, p), meta.pMax) / meta.pMax) * meta.innerH;
      const ysF = (f) => meta.H - meta.pad.b - (Math.min(Math.max(0, f), meta.fMax) / meta.fMax) * meta.innerH;
      const ysW = (w) => meta.H - meta.pad.b - (Math.min(Math.max(0, w), meta.wMax) / meta.wMax) * meta.innerH;

      let markers = `<line x1="${x.toFixed(1)}" y1="${meta.pad.t}" x2="${x.toFixed(1)}" y2="${meta.H - meta.pad.b}" stroke="rgba(255,255,255,0.45)" stroke-width="1"/>`;
      if (simPt) {
        const sx = meta.pad.l + (simPt.t / meta.tMax) * meta.innerW;
        markers += `
          <circle cx="${sx.toFixed(1)}" cy="${ysP(simPt.p).toFixed(1)}" r="4" fill="#c55bc5" stroke="#fff" stroke-width="1.2"/>
          <circle cx="${sx.toFixed(1)}" cy="${ysF(simPt.f).toFixed(1)}" r="3.5" fill="#5ea3f7" stroke="#fff" stroke-width="1.2"/>
          <circle cx="${sx.toFixed(1)}" cy="${ysW(simPt.w).toFixed(1)}" r="3" fill="#ffc452" stroke="#18121b" stroke-width="1"/>
        `;
      }
      if (actP !== null) {
        markers += `<circle cx="${x.toFixed(1)}" cy="${ysP(actP).toFixed(1)}" r="3.5" fill="#ffffff" stroke="#18121b" stroke-width="1"/>`;
      }
      hoverLayer.innerHTML = markers;

      if (readout) {
        const parts = [`<span><strong>${hoverT.toFixed(1)} s</strong></span>`];
        if (simPt) {
          parts.push(`<span style="color:var(--maro-accent-text)">${simPt.p.toFixed(1)} bar</span>`);
          parts.push(`<span style="color:var(--maro-flow-text)">${simPt.f.toFixed(1)} ml/s</span>`);
          parts.push(`<span style="color:var(--maro-gold-text)">${simPt.w.toFixed(1)} g</span>`);
          parts.push(`<span style="color:var(--maro-muted)">${esc(simPt.stage)}</span>`);
        }
        if (actP !== null) {
          parts.push(
            `<span style="color:var(--maro-text)">${esc(L.hover_actual)}: ${actP.toFixed(1)} bar${actF !== null ? ` · ${actF.toFixed(1)} ml/s` : ""}</span>`
          );
        }
        readout.innerHTML = parts.join("");
      }
    }

    _clearHoverCrosshair(L) {
      const hoverLayer = this.shadowRoot?.getElementById("pg-hover-layer");
      const readout = this.shadowRoot?.getElementById("pg-hover-readout");
      if (hoverLayer) hoverLayer.innerHTML = "";
      if (readout) readout.textContent = L.hover_hint;
    }

    async _writeClipboardSafe(text) {
      if (navigator.clipboard?.writeText) {
        try {
          await navigator.clipboard.writeText(text);
          return true;
        } catch {
          // Fall through to execCommand fallback for plain-HTTP HA instances
        }
      }
      try {
        if (document.body && typeof document.execCommand === "function") {
          const ta = document.createElement("textarea");
          ta.value = text;
          ta.setAttribute("readonly", "");
          ta.style.position = "fixed";
          ta.style.opacity = "0";
          document.body.appendChild(ta);
          ta.select();
          const ok = document.execCommand("copy");
          document.body.removeChild(ta);
          return Boolean(ok);
        }
      } catch {
        return false;
      }
      return false;
    }

    async _copyProfileToClipboard(profile, sim, L, format = "text") {
      const bean = this._getActiveBeanLabel();
      let text = "";
      if (format === "markdown") {
        const cols = L.export_cols;
        const rows = profile.stages.map((st, i) => {
          const modeLabel = st.mode === "pressure" ? L.mode_pressure : L.mode_flow;
          const targetTxt = `${st.target.value} ${st.target.unit}`;
          const limitTxt = `${st.limit.value} ${st.limit.unit}`;
          const transTxt = `${st.transitionTime}s`;
          const sentence =
            i === 0
              ? L.sentence_first(targetTxt, transTxt, limitTxt)
              : L.sentence_next(targetTxt, transTxt, limitTxt);
          const stopLbl = L.stop_labels[st.stop.type] || st.stop.type;
          return `| ${i + 1} | **${pgMdEsc(st.name)}** | ${pgMdEsc(modeLabel)} | ${pgMdEsc(sentence)} | ${pgMdEsc(stopLbl)}: **${st.stop.value} ${pgMdEsc(st.stop.unit)}** |`;
        });
        text = [
          `### ${L.export_title}${bean ? `: ${pgMdEsc(bean)}` : ""}`,
          L.export_meta(profile, sim),
          "",
          `| ${cols.join(" | ")} |`,
          "| :-: | :--- | :--- | :--- | :--- |",
          ...rows,
          ...(profile.grindHint ? ["", `> **${L.grind_title}:** ${pgMdEsc(profile.grindHint)}`] : []),
        ].join("\n");
      } else {
        const lines = [
          `${L.export_title}${bean ? ` (${bean})` : ""}`,
          L.export_meta(profile, sim),
          "",
        ];
        profile.stages.forEach((st, i) => {
          const modeLabel = st.mode === "pressure" ? L.mode_pressure : L.mode_flow;
          const targetTxt = `${st.target.value} ${st.target.unit}`;
          const limitTxt = `${st.limit.value} ${st.limit.unit}`;
          const transTxt = `${st.transitionTime}s`;
          const sentence =
            i === 0
              ? L.sentence_first(targetTxt, transTxt, limitTxt)
              : L.sentence_next(targetTxt, transTxt, limitTxt);
          const stopLbl = L.stop_labels[st.stop.type] || st.stop.type;
          lines.push(`${i + 1}. ${st.name} [${modeLabel}]: ${sentence} | ${stopLbl}: ${st.stop.value} ${st.stop.unit}`);
        });
        if (profile.grindHint) lines.push("", `${L.grind_title}: ${profile.grindHint}`);
        text = lines.join("\n");
      }

      const ok = await this._writeClipboardSafe(text);
      this._copiedMode = ok ? format : null;
      this._copyFailed = !ok;
      const btnId = format === "markdown" ? "btn-copy-forum" : "btn-copy-profile";
      const btn = this.shadowRoot?.getElementById(btnId);
      if (btn) btn.textContent = ok ? `✓ ${L.copied}` : `! ${L.copy_failed}`;
      if (this._copiedTimer) clearTimeout(this._copiedTimer);
      this._copiedTimer = setTimeout(() => {
        this._copiedMode = null;
        this._copyFailed = false;
        const b1 = this.shadowRoot?.getElementById("btn-copy-profile");
        const b2 = this.shadowRoot?.getElementById("btn-copy-forum");
        if (b1) b1.textContent = L.copy_profile;
        if (b2) b2.textContent = L.copy_forum;
      }, 2000);
    }

    _renderPills(field, options, activeVal, label) {
      return `
        <div class="pg-pills" data-field="${field}" role="group" aria-label="${esc(label)}">
          ${options
            .map(([val, lbl, hint]) => {
              const on = val === activeVal;
              const hintHtml = hint ? `<span class="pg-pill-hint">${esc(hint)}</span>` : "";
              return `<button type="button" class="pg-pill${on ? " active" : ""}" data-field="${field}" data-val="${esc(val)}" aria-pressed="${on}">${esc(lbl)}${hintHtml}</button>`;
            })
            .join("")}
        </div>
      `;
    }

    _renderCoachPanel(L, lang) {
      const shot = this._state?.latest_shot;
      const ana = this._state?.latest_analytics;
      if (!shot || !ana) return "";

      const bean = [nestedName(shot.roaster), nestedName(shot.coffee)].filter(Boolean).join(" · ");
      const profName = nestedName(shot.profile);
      const gfKey = ana.grind_feedback_label;
      const gfText = I18N[lang]?.gf?.[gfKey] || gfKey || "–";
      const gfBadgeClass = gfKey === "perfect" ? "ok" : gfKey?.startsWith("ok_") ? "warn" : "danger";
      const chLvl = ana.channeling_level || "low";
      const chText = I18N[lang]?.ch?.[chLvl] || chLvl;
      const chClass = chLvl === "low" ? "ok" : chLvl === "moderate" ? "warn" : "danger";

      // Read real ShotAnalytics.to_dict() keys: duration_s & peak_pressure_bar
      const durVal = ana.duration_s ?? ana.duration_seconds;
      const peakBar = ana.peak_pressure_bar ?? ana.peak_pressure;

      const grinder = this._getHaGrindSetting();
      let grinderAdvice = "";
      if (grinder) {
        const val = grinder.value;
        const unit = grinder.unit;
        const isMicron = unit === "µm" || unit.toLowerCase() === "um";
        if (gfKey === "finer") {
          grinderAdvice = isMicron
            ? L.coach_grind_finer_um(val, pgRound1(Math.max(20, val - 10)))
            : L.coach_grind_finer_generic(val, unit);
        } else if (gfKey === "ok_finer") {
          grinderAdvice = isMicron
            ? L.coach_grind_ok_finer_um(val, pgRound1(Math.max(20, val - 4)))
            : L.coach_grind_ok_finer_generic(val, unit);
        } else if (gfKey === "coarser") {
          grinderAdvice = isMicron
            ? L.coach_grind_coarser_um(val, pgRound1(val + 10))
            : L.coach_grind_coarser_generic(val, unit);
        } else if (gfKey === "ok_coarser") {
          grinderAdvice = isMicron
            ? L.coach_grind_ok_coarser_um(val, pgRound1(val + 4))
            : L.coach_grind_ok_coarser_generic(val, unit);
        } else if (gfKey === "perfect") {
          grinderAdvice = L.coach_grind_perfect(val, unit);
        }
      }

      const summary = lang === "de" ? ana.summary_de : ana.summary_en;

      return `
        <div class="pg-box pg-coach">
          <div class="pg-box-head" style="margin-bottom:6px;">
            <div class="pg-box-title">
              ${esc(L.coach_title)}
              ${bean ? `<span style="font-weight:500;color:var(--maro-muted);text-transform:none;margin-left:6px;">${esc(bean)}${profName ? ` · ${esc(profName)}` : ""}</span>` : ""}
            </div>
            <button type="button" id="btn-adapt-shot" class="btn">${esc(L.coach_adapt)}</button>
          </div>
          <div class="pg-coach-badges">
            <span class="badge">${fmtNum(durVal, 1)} s · ${fmtNum(shot.yield, 1)} g (1:${fmtNum(ana.brew_ratio, 1)}) · ${fmtNum(peakBar, 1)} bar</span>
            ${gfKey ? `<span class="badge ${gfBadgeClass}">${esc(t(this._labels, "grind"))}: ${esc(gfText)}</span>` : ""}
            <span class="badge ${chClass}">${esc(t(this._labels, "channeling"))}: ${esc(chText)}</span>
            ${grinder ? `<span class="badge gold">${esc(L.coach_grinder_label)}: ${grinder.value}${grinder.unit ? ` ${esc(grinder.unit)}` : ""}</span>` : ""}
          </div>
          ${summary ? `<div class="pg-coach-summary">${esc(summary)}</div>` : ""}
          ${grinderAdvice ? `<div class="pg-coach-grinder">${esc(grinderAdvice)}</div>` : ""}
          ${this._coachToast ? `<div id="pg-coach-toast" class="pg-coach-toast">✓ ${esc(this._coachToast)}</div>` : ""}
        </div>
      `;
    }

    _render() {
      if (!this.shadowRoot || this._draggingDose) return;
      // Preserve in-progress preset name input if user is typing during a background HA refresh
      const activeInp = this.shadowRoot.getElementById("inp-preset-name");
      if (this._showSaveBar && activeInp) {
        this._presetDraftName = activeInp.value;
        if (this.shadowRoot.activeElement === activeInp) {
          return;
        }
      }

      const lang = getLang(this._labels);
      const L = PG_I18N[lang] || PG_I18N.en;
      const profile = buildGeneratedProfile(this._pg, lang, this._tweaks);
      const sim = simulateGeneratedProfile(profile, this._pg.dose, this._pg.archetype);
      this._lastProfile = profile;
      this._lastSim = sim;

      const haDose = this._getHaDose();
      const activeBean = this._getActiveBeanLabel();
      const title = this._config.title || L.title;
      const doseSame = haDose !== null && Math.abs(haDose - Number(this._pg.dose)) < 0.05;
      const hasActualShot = Boolean(this._state?.latest_shot?.time?.length > 1);
      const hasTweaks = this._hasTweaks(profile);

      const piWord =
        profile.preInfTime <= 8
          ? L.expert_pi_short
          : profile.preInfTime >= 13
          ? L.expert_pi_long
          : L.expert_pi_med;

      const stageCardsHtml = profile.stages
        .map((st, i) => {
          const isPress = st.mode === "pressure";
          const modeLabel = isPress ? L.mode_pressure : L.mode_flow;
          const targetCol = isPress ? "var(--maro-accent-text)" : "var(--maro-flow-text)";
          const limitCol = isPress ? "var(--maro-flow-text)" : "var(--maro-accent-text)";
          const targetHtml = `<strong style="color:${targetCol}">${st.target.value} ${esc(st.target.unit)}</strong>`;
          const limitHtml = `<strong style="color:${limitCol}">${st.limit.value} ${esc(st.limit.unit)}</strong>`;
          const transHtml = `<strong>${st.transitionTime}s</strong>`;
          const sentence =
            i === 0
              ? L.sentence_first(targetHtml, transHtml, limitHtml)
              : L.sentence_next(targetHtml, transHtml, limitHtml);
          const stopLbl = L.stop_labels[st.stop.type] || st.stop.type;
          const checked = this._checkedStages.has(i);
          const b = pgStageBounds(st, i, profile.stages);

          // At a limit the button stays focusable, _applyTweak keeps the value in range.
          const step = (key, delta, name, atLimit) =>
            `<button type="button" class="pg-step" data-st="${i}" data-k="${key}" data-d="${delta}" aria-label="${esc(`${name}, ${i + 1}. ${st.name}`)}"${atLimit ? ' aria-disabled="true"' : ""}>${delta < 0 ? "−" : "+"}</button>`;
          const steps = (label, key, delta, value, min, max) =>
            `<div class="pg-ft-ctrl"><span>${esc(label)}</span>${step(key, -delta, L.ft_less(label), value <= min)}${step(key, delta, L.ft_more(label), value >= max)}</div>`;

          const ftHtml = this._showFineTune
            ? `<div class="pg-ft-row">
                 ${steps(L.ft_target, "targetDelta", 0.2, st.target.value, b.targetMin, b.targetMax)}
                 ${steps(L.ft_trans, "transDelta", 0.5, st.transitionTime, b.transMin, b.transMax)}
                 ${steps(L.ft_limit, "limitDelta", 0.5, st.limit.value, b.limitMin, b.limitMax)}
                 ${steps(L.ft_stop, "stopDelta", 1, st.stop.value, b.stopMin, b.stopMax)}
               </div>`
            : "";

          return `
            <div class="pg-stage${checked ? " done" : ""}">
              <button type="button" class="pg-stage-num${checked ? " checked" : ""}" data-check-stage="${i}" aria-pressed="${checked}" aria-label="${esc(`${i + 1}. ${st.name}`)}" title="${esc(L.checklist_hint)}">${checked ? "✓" : i + 1}</button>
              <div class="pg-stage-body">
                <div class="pg-stage-head">
                  <span class="pg-stage-name">${esc(st.name)}</span>
                  <span class="pg-mode-badge ${st.mode}">${esc(modeLabel)}</span>
                </div>
                <div class="pg-stage-sentence">${sentence}</div>
                <div class="pg-stage-stop">
                  <span class="pg-stop-lbl">${esc(stopLbl)}:</span>
                  <strong style="color:var(--maro-gold-text)">${st.stop.value} ${esc(st.stop.unit)}</strong>
                </div>
                ${ftHtml}
                <div class="pg-stage-note">${esc(st.notes)}</div>
              </div>
            </div>
          `;
        })
        .join("");

      const expertViewHtml = `
        <div class="pg-expert-grid">
          <div class="pg-expert-item">
            <div class="kpi-label">${esc(L.expert_pi)}</div>
            <div class="kpi-val">${esc(piWord)} (${profile.preInfTime} s)</div>
          </div>
          <div class="pg-expert-item">
            <div class="kpi-label">${esc(L.expert_pressure)}</div>
            <div class="kpi-val" style="color:var(--maro-accent-text)">${profile.peakPressure} bar</div>
          </div>
          <div class="pg-expert-item">
            <div class="kpi-label">${esc(L.expert_temp)}</div>
            <div class="kpi-val">${profile.temp} °C</div>
          </div>
          <div class="pg-expert-item">
            <div class="kpi-label">${esc(L.expert_target)}</div>
            <div class="kpi-val" style="color:var(--maro-gold-text)">${profile.stopWeight} g · ~${sim.totalTime} s</div>
          </div>
        </div>
      `;

      // Event handlers must use the exact version the user saw.
      const renderedPresets = this._presets;
      const presetsHtml =
        renderedPresets.length > 0
          ? `<div class="pg-favs-bar">
               <span class="pg-favs-lbl">★ ${esc(L.favs_label)}:</span>
              ${renderedPresets
                 .map(
                   (pr, idx) => `
                     <span class="pg-fav-chip">
                       <button type="button" class="pg-fav-load" data-load-preset="${idx}" data-name="${esc(pr.name)}">${esc(pr.name)}</button>
                       <button type="button" class="pg-fav-del" data-del-preset="${idx}" data-name="${esc(pr.name)}" data-return="btn-toggle-save" aria-label="${esc(`${L.delete_preset}: ${pr.name}`)}">×</button>
                     </span>`
                 )
                 .join("")}
             </div>`
          : "";

      const defaultPresetName = activeBean
        ? `${activeBean} (${this._pg.archetype})`
        : `${L.default_preset_prefix} 1:${profile.ratio}`;
      const saveBarHtml = this._showSaveBar
        ? `<div class="pg-save-bar">
             <input id="inp-preset-name" data-return="btn-toggle-save" class="inp" style="flex:1;min-width:180px;" type="text" maxlength="48" placeholder="${esc(L.save_placeholder)}" value="${esc(this._presetDraftName || defaultPresetName)}">
             <button type="button" id="btn-save-confirm" data-return="btn-toggle-save" class="btn active">${esc(L.save_confirm)}</button>
             <button type="button" id="btn-save-cancel" data-return="btn-toggle-save" class="btn">${esc(L.save_cancel)}</button>
           </div>`
        : "";

      const grindBlock = profile.grindHint
        ? `<div class="pg-grind-box">
             <div class="pg-grind-title">${esc(L.grind_title)}</div>
             <div>${esc(profile.grindHint)}</div>
           </div>`
        : "";

      this._paint(`
        <style>
          ${BASE_STYLES}
          ha-card {
            container-type: inline-size;
          }
          .pg-layout {
            display: grid;
            grid-template-columns: minmax(265px, 340px) minmax(0, 1fr);
            gap: 16px;
            align-items: start;
          }
          @container (max-width: 760px) {
            .pg-layout { grid-template-columns: 1fr; }
          }
          @media (max-width: 840px) {
            .pg-layout { grid-template-columns: 1fr; }
          }
          .pg-panel {
            background: rgba(127, 127, 127, 0.05);
            border: 1px solid var(--maro-border);
            border-radius: 14px;
            padding: 14px;
          }
          .pg-sec-title {
            font-size: 0.72rem;
            font-weight: 700;
            letter-spacing: 0.1em;
            text-transform: uppercase;
            color: var(--maro-accent-text);
            margin: 0 0 10px;
          }
          .pg-sec-title.spaced {
            margin-top: 15px;
            padding-top: 13px;
            border-top: 1px solid var(--maro-border);
          }
          .pg-field { margin-bottom: 10px; }
          .pg-field:last-child { margin-bottom: 0; }
          .pg-label {
            display: flex;
            justify-content: space-between;
            align-items: center;
            font-size: 0.74rem;
            font-weight: 600;
            color: var(--maro-muted);
            margin-bottom: 5px;
          }
          .pg-pills { display: flex; flex-wrap: wrap; gap: 5px; }
          .pg-pill {
            font: inherit;
            font-size: 0.75rem;
            padding: 5px 8.5px;
            border-radius: 9px;
            border: 1px solid var(--maro-border);
            background: rgba(127, 127, 127, 0.08);
            color: var(--maro-text);
            cursor: pointer;
            transition: all 0.14s ease;
            display: inline-flex;
            align-items: center;
            gap: 4px;
            line-height: 1.25;
          }
          .pg-pill:hover {
            border-color: var(--maro-accent-bright);
            background: rgba(144, 33, 138, 0.14);
          }
          .pg-pill.active {
            background: var(--maro-accent);
            border-color: var(--maro-accent-bright);
            color: #ffffff;
            font-weight: 600;
          }
          .pg-pill-hint { font-size: 0.65rem; opacity: 0.72; }
          .pg-select {
            width: 100%;
            font: inherit;
            font-size: 0.8rem;
            padding: 7px 10px;
            border-radius: 10px;
            border: 1px solid var(--maro-border);
            background: var(--maro-surface);
            color: var(--maro-text);
            cursor: pointer;
          }
          .pg-dose-row { display: flex; align-items: center; gap: 10px; }
          .pg-range { flex: 1; accent-color: var(--maro-accent-bright); cursor: pointer; }
          .pg-dose-val {
            min-width: 52px;
            text-align: right;
            font-weight: 700;
            font-size: 0.88rem;
            color: var(--maro-gold-text);
            font-variant-numeric: tabular-nums;
          }
          .pg-results { display: flex; flex-direction: column; gap: 12px; min-width: 0; }
          .pg-box {
            background: rgba(127, 127, 127, 0.05);
            border: 1px solid var(--maro-border);
            border-radius: 14px;
            padding: 13px 14px;
          }
          .pg-coach {
            background: rgba(144, 33, 138, 0.07);
            border-color: rgba(197, 91, 197, 0.28);
          }
          .pg-coach-badges { display: flex; flex-wrap: wrap; gap: 6px; margin-bottom: 6px; }
          .pg-coach-summary { font-size: 0.79rem; color: var(--maro-text); line-height: 1.4; }
          .pg-coach-grinder {
            margin-top: 6px;
            font-size: 0.78rem;
            color: var(--maro-gold-text);
            font-weight: 600;
          }
          .pg-coach-toast {
            margin-top: 6px;
            font-size: 0.76rem;
            color: var(--maro-ok-text);
            font-weight: 600;
          }
          .pg-box-head {
            display: flex;
            justify-content: space-between;
            align-items: center;
            gap: 8px;
            flex-wrap: wrap;
            margin-bottom: 8px;
          }
          .pg-box-title {
            font-size: 0.8rem;
            font-weight: 700;
            letter-spacing: 0.04em;
            text-transform: uppercase;
            color: var(--maro-text);
          }
          .pg-legend {
            display: flex;
            gap: 11px;
            flex-wrap: wrap;
            font-size: 0.71rem;
            color: var(--maro-muted);
          }
          .pg-legend span { display: inline-flex; align-items: center; gap: 5px; }
          .pg-dot { width: 8px; height: 8px; border-radius: 50%; display: inline-block; }
          .pg-hover-bar {
            display: flex;
            flex-wrap: wrap;
            gap: 12px;
            align-items: center;
            min-height: 20px;
            font-size: 0.75rem;
            color: var(--maro-muted);
            margin-bottom: 6px;
            font-variant-numeric: tabular-nums;
          }
          .pg-stages {
            display: grid;
            grid-template-columns: repeat(auto-fit, minmax(235px, 1fr));
            gap: 9px;
          }
          .pg-stage {
            display: flex;
            gap: 10px;
            padding: 10px 11px;
            border-radius: 12px;
            background: rgba(127, 127, 127, 0.06);
            border: 1px solid var(--maro-border);
            transition: opacity 0.16s ease, border-color 0.16s ease;
          }
          .pg-stage.done {
            border-color: rgba(74, 222, 128, 0.45);
            opacity: 0.78;
          }
          .pg-stage-num {
            width: 26px;
            height: 26px;
            border-radius: 50%;
            background: rgba(144, 33, 138, 0.24);
            border: 1px solid rgba(197, 91, 197, 0.45);
            color: var(--maro-accent-text);
            font: inherit;
            font-size: 0.76rem;
            font-weight: 700;
            display: flex;
            align-items: center;
            justify-content: center;
            flex-shrink: 0;
            margin-top: 1px;
            cursor: pointer;
          }
          .pg-stage-num.checked {
            background: rgba(34, 197, 94, 0.22);
            border-color: rgba(74, 222, 128, 0.6);
            color: var(--maro-ok-text);
          }
          .pg-stage-body { min-width: 0; flex: 1; }
          .pg-stage-head {
            display: flex;
            justify-content: space-between;
            align-items: center;
            gap: 6px;
            margin-bottom: 4px;
          }
          .pg-stage-name { font-weight: 700; font-size: 0.84rem; }
          .pg-mode-badge {
            font-size: 0.65rem;
            font-weight: 700;
            text-transform: uppercase;
            letter-spacing: 0.05em;
            padding: 2px 7px;
            border-radius: 999px;
          }
          .pg-mode-badge.pressure {
            background: rgba(144, 33, 138, 0.2);
            color: var(--maro-accent-text);
            border: 1px solid rgba(197, 91, 197, 0.35);
          }
          .pg-mode-badge.flow {
            background: rgba(94, 163, 247, 0.18);
            color: var(--maro-flow-text);
            border: 1px solid rgba(94, 163, 247, 0.35);
          }
          .pg-stage-sentence { font-size: 0.79rem; line-height: 1.4; margin-bottom: 5px; }
          .pg-stage-stop { font-size: 0.76rem; margin-bottom: 4px; }
          .pg-stop-lbl { color: var(--maro-muted); }
          .pg-stage-note {
            font-size: 0.71rem;
            color: var(--maro-muted);
            line-height: 1.35;
            border-top: 1px dashed var(--maro-border);
            padding-top: 5px;
            margin-top: 5px;
          }
          .pg-ft-row {
            display: flex;
            flex-wrap: wrap;
            gap: 6px;
            margin: 6px 0 4px;
            padding-top: 5px;
            border-top: 1px solid var(--maro-border);
          }
          .pg-ft-ctrl {
            display: inline-flex;
            align-items: center;
            gap: 3px;
            font-size: 0.69rem;
            color: var(--maro-muted);
          }
          .pg-step {
            font: inherit;
            width: 21px;
            height: 21px;
            border-radius: 6px;
            border: 1px solid var(--maro-border);
            background: rgba(127, 127, 127, 0.14);
            color: var(--maro-text);
            cursor: pointer;
            font-weight: 700;
            line-height: 1;
            padding: 0;
          }
          .pg-step:hover:not([aria-disabled="true"]) {
            border-color: var(--maro-accent-bright);
            background: rgba(144, 33, 138, 0.2);
          }
          .pg-step[aria-disabled="true"] {
            opacity: 0.35;
            cursor: not-allowed;
          }
          .pg-expert-grid {
            display: grid;
            grid-template-columns: repeat(auto-fit, minmax(150px, 1fr));
            gap: 10px;
          }
          .pg-expert-item {
            background: rgba(127, 127, 127, 0.06);
            border: 1px solid var(--maro-border);
            border-radius: 12px;
            padding: 11px 12px;
          }
          .pg-favs-bar {
            display: flex;
            flex-wrap: wrap;
            align-items: center;
            gap: 6px;
            margin-bottom: 12px;
            font-size: 0.75rem;
          }
          .pg-favs-lbl { color: var(--maro-gold-text); font-weight: 700; }
          .pg-fav-chip {
            display: inline-flex;
            align-items: center;
            border-radius: 999px;
            border: 1px solid var(--maro-border);
            background: rgba(127, 127, 127, 0.09);
            overflow: hidden;
          }
          .pg-fav-load, .pg-fav-del {
            font: inherit;
            font-size: 0.74rem;
            background: transparent;
            border: none;
            color: var(--maro-text);
            cursor: pointer;
            padding: 4px 8px;
          }
          .pg-fav-load:hover { background: rgba(144, 33, 138, 0.2); }
          .pg-fav-del { color: var(--maro-muted); padding: 4px 7px 4px 2px; }
          .pg-fav-del:hover { color: var(--maro-danger-text); }
          .pg-fav-load:focus-visible, .pg-fav-del:focus-visible { outline-offset: -2px; border-radius: 999px; }
          .pg-save-bar {
            display: flex;
            flex-wrap: wrap;
            gap: 8px;
            margin-bottom: 12px;
            padding: 10px 12px;
            border-radius: 12px;
            background: rgba(144, 33, 138, 0.1);
            border: 1px solid rgba(197, 91, 197, 0.35);
          }
          .pg-notes {
            margin: 0;
            padding-left: 18px;
            font-size: 0.79rem;
            line-height: 1.5;
            color: var(--maro-text);
          }
          .pg-notes li { margin-bottom: 4px; }
          .pg-grind-box {
            margin-top: 10px;
            padding: 10px 12px;
            border-radius: 10px;
            background: rgba(245, 158, 11, 0.12);
            border: 1px solid rgba(245, 158, 11, 0.35);
            color: var(--maro-gold-text);
            font-size: 0.79rem;
            line-height: 1.45;
          }
          .pg-grind-title {
            font-size: 0.68rem;
            font-weight: 700;
            letter-spacing: 0.08em;
            text-transform: uppercase;
            margin-bottom: 3px;
          }
          .pg-footer {
            margin-top: 12px;
            padding-top: 10px;
            border-top: 1px solid var(--maro-border);
            font-size: 0.7rem;
            color: var(--maro-muted);
            display: flex;
            justify-content: space-between;
            flex-wrap: wrap;
            gap: 8px;
          }
          button.btn.ok-pill {
            border-color: rgba(74, 222, 128, 0.4);
            color: var(--maro-ok-text);
            background: rgba(34, 197, 94, 0.12);
          }
          .pg-temp-kpi {
            display: flex;
            flex-wrap: wrap;
            align-items: center;
            justify-content: space-between;
            gap: 4px;
          }
        </style>
        <ha-card>
          <div class="header-row">
            <div>
              <div class="kicker">
                <span>${esc(L.kicker)}</span>
                ${activeBean ? `<span class="badge">${esc(L.active_bean)}: ${esc(activeBean)}</span>` : ""}
              </div>
              <h2 class="title">${esc(title)}</h2>
              <div class="subtitle">${esc(L.subtitle)}</div>
            </div>
            <div class="controls">
              ${
                haDose !== null
                  ? `<button type="button" id="btn-sync-dose" class="btn${doseSame ? " ok-pill" : ""}">${
                      doseSame ? `✓ ${haDose.toFixed(1)} g (${esc(L.synced_ha_dose)})` : `⚡ ${haDose.toFixed(1)} g ${esc(L.sync_ha_dose)}`
                    }</button>`
                  : ""
              }
              <button type="button" id="btn-toggle-save" class="btn" aria-expanded="${this._showSaveBar}">★ ${esc(L.save_fav)}</button>
              <button type="button" id="btn-copy-profile" class="btn active">${this._copiedMode === "text" ? `✓ ${esc(L.copied)}` : esc(L.copy_profile)}</button>
              <button type="button" id="btn-copy-forum" class="btn">${this._copiedMode === "markdown" ? `✓ ${esc(L.copied)}` : esc(L.copy_forum)}</button>
              <button type="button" id="btn-reset-profile" class="btn">${esc(L.reset)}</button>
            </div>
          </div>

          ${saveBarHtml}
          ${this._presetError ? `<div role="alert">${esc(L[this._presetError])}</div>` : ""}
          ${presetsHtml}

          <div class="pg-layout">
            <div class="pg-panel">
              <div class="pg-sec-title">${esc(L.sec_beans)}</div>

              <div class="pg-field">
                <div class="pg-label"><span>${esc(L.archetype)}</span></div>
                ${this._renderPills("archetype", L.archetype_opts, this._pg.archetype, L.archetype)}
              </div>

              <div class="pg-field">
                <div class="pg-label"><span>${esc(L.roast)}</span></div>
                ${this._renderPills("roast", L.roast_opts, this._pg.roast, L.roast)}
              </div>

              <div class="pg-field">
                <div class="pg-label"><span>${esc(L.process)}</span></div>
                ${this._renderPills("process", L.process_opts, this._pg.process, L.process)}
              </div>

              <div class="pg-field">
                <div class="pg-label"><span>${esc(L.quality)}</span></div>
                ${this._renderPills("quality", L.quality_opts, this._pg.quality, L.quality)}
              </div>

              <div class="pg-field">
                <label class="pg-label" for="sel-blend">${esc(L.blend)}</label>
                <select id="sel-blend" class="pg-select">
                  ${L.blend_opts
                    .map(([v, lbl]) => `<option value="${esc(v)}"${v === this._pg.blend ? " selected" : ""}>${esc(lbl)}</option>`)
                    .join("")}
                </select>
              </div>

              <div class="pg-field">
                <div class="pg-label"><span>${esc(L.highlight)}</span></div>
                ${this._renderPills("highlight", L.highlight_opts, this._pg.highlight, L.highlight)}
              </div>

              <div class="pg-field">
                <div class="pg-label"><span>${esc(L.avoid)}</span></div>
                ${this._renderPills("avoid", L.avoid_opts, this._pg.avoid, L.avoid)}
              </div>

              <div class="pg-sec-title spaced">${esc(L.sec_shot)}</div>

              <div class="pg-field">
                <label class="pg-label" for="sel-intensity">${esc(L.intensity)}</label>
                <select id="sel-intensity" class="pg-select">
                  ${L.intensity_opts
                    .map(([v, lbl]) => `<option value="${esc(v)}"${v === this._pg.intensity ? " selected" : ""}>${esc(lbl)}</option>`)
                    .join("")}
                </select>
              </div>

              <div class="pg-field">
                <label class="pg-label" for="rng-dose">${esc(L.dose)}</label>
                <div class="pg-dose-row">
                  <input id="rng-dose" class="pg-range" type="range" min="7" max="28" step="0.5" value="${esc(this._pg.dose)}">
                  <span id="val-dose" class="pg-dose-val">${Number(this._pg.dose).toFixed(1)} g</span>
                </div>
              </div>

              <div class="pg-field">
                <div class="pg-label"><span>${esc(L.puck)}</span></div>
                ${this._renderPills("puck", L.puck_opts, this._pg.puck, L.puck)}
              </div>

              <div class="pg-field">
                <div class="pg-label"><span>${esc(L.freshness)}</span></div>
                ${this._renderPills("freshness", L.freshness_opts, this._pg.freshness, L.freshness)}
              </div>
            </div>

            <div class="pg-results">
              <div class="kpi-grid" style="margin-bottom:0;">
                <div class="kpi">
                  <div class="kpi-label">${esc(L.kpi_ratio)}</div>
                  <div class="kpi-val">1:${profile.ratio}</div>
                </div>
                <div class="kpi">
                  <div class="kpi-label">${esc(L.kpi_weight)}</div>
                  <div class="kpi-val" style="color:var(--maro-gold-text)">${profile.stopWeight} g</div>
                </div>
                <div class="kpi">
                  <div class="kpi-label">${esc(L.kpi_temp)}</div>
                  <div class="pg-temp-kpi">
                    <span class="kpi-val" style="color:var(--maro-accent-text)">${profile.temp} °C</span>
                    ${
                      this._showFineTune
                        ? `<span style="display:inline-flex;gap:3px;"><button type="button" class="pg-step" data-temp-d="-0.5" aria-label="${esc(L.ft_less(L.kpi_temp))}"${profile.temp <= 84 ? ' aria-disabled="true"' : ""}>−</button><button type="button" class="pg-step" data-temp-d="0.5" aria-label="${esc(L.ft_more(L.kpi_temp))}"${profile.temp >= 98 ? ' aria-disabled="true"' : ""}>+</button></span>`
                        : ""
                    }
                  </div>
                </div>
                <div class="kpi">
                  <div class="kpi-label">${esc(L.kpi_time)}</div>
                  <div class="kpi-val">~${sim.totalTime} s</div>
                </div>
                <div class="kpi">
                  <div class="kpi-label">${esc(L.kpi_first_drip)}</div>
                  <div class="kpi-val">~${sim.firstDrip} s</div>
                </div>
              </div>

              ${this._renderCoachPanel(L, lang)}

              <div class="pg-box">
                <div class="pg-box-head">
                  <div class="pg-box-title">${esc(L.chart_title)}</div>
                  <div class="controls">
                    ${
                      hasActualShot
                        ? `<button type="button" id="btn-toggle-overlay" class="btn${this._showOverlay ? " active" : ""}" aria-pressed="${this._showOverlay}">${esc(L.overlay_btn)}</button>`
                        : ""
                    }
                  </div>
                </div>
                <div class="pg-legend" style="margin-bottom:6px;">
                  <span><i class="pg-dot" style="background:var(--maro-accent-bright)"></i>${esc(L.leg_pressure)}</span>
                  <span><i class="pg-dot" style="background:var(--maro-flow)"></i>${esc(L.leg_flow)}</span>
                  <span><i class="pg-dot" style="background:var(--maro-gold)"></i>${esc(L.leg_weight)}</span>
                  ${
                    this._showOverlay && hasActualShot
                      ? `<span><i class="pg-dot" style="background:#ffffff"></i>${esc(L.leg_actual_p)}</span>
                         <span><i class="pg-dot" style="background:var(--maro-teal)"></i>${esc(L.leg_actual_f)}</span>`
                      : ""
                  }
                </div>
                <div id="pg-hover-readout" class="pg-hover-bar">${esc(L.hover_hint)}</div>
                ${this._buildSvgChart(sim, profile, L)}
              </div>

              <div class="pg-box">
                <div class="pg-box-head">
                  <div>
                    <div class="pg-box-title">${esc(L.stages_title)}</div>
                    <div style="font-size:0.71rem;color:var(--maro-muted);margin-top:2px;">${esc(this._viewMode === "extreme" ? L.checklist_hint : L.expert_hint)}</div>
                  </div>
                  <div class="controls">
                    <button type="button" id="btn-mode-extreme" class="btn${this._viewMode === "extreme" ? " active" : ""}" aria-pressed="${this._viewMode === "extreme"}">${esc(L.mode_extreme)}</button>
                    <button type="button" id="btn-mode-expert" class="btn${this._viewMode === "expert" ? " active" : ""}" aria-pressed="${this._viewMode === "expert"}">${esc(L.mode_expert)}</button>
                    <button type="button" id="btn-toggle-ft" class="btn${this._showFineTune ? " active" : ""}" aria-pressed="${this._showFineTune}">✎ ${esc(L.finetune_btn)}</button>
                    ${hasTweaks ? `<button type="button" id="btn-clear-ft" class="btn danger">${esc(L.finetune_reset)}</button>` : ""}
                  </div>
                </div>
                ${this._viewMode === "extreme" ? `<div class="pg-stages">${stageCardsHtml}</div>` : expertViewHtml}
              </div>

              <div class="pg-box">
                <div class="pg-box-head" style="margin-bottom:6px;">
                  <div class="pg-box-title">${esc(L.why_title)}</div>
                </div>
                <ul class="pg-notes">
                  ${profile.notes.map((n) => `<li>${esc(n)}</li>`).join("")}
                </ul>
                ${grindBlock}
              </div>
            </div>
          </div>

          <div class="pg-footer">
            <span>
              ${esc(L.credit_prefix)}
              <a class="link" href="https://github.com/ElFerminador/maro-profile-generator" target="_blank" rel="noopener noreferrer">ElFerminador/maro-profile-generator</a> (MIT),
              ${esc(L.credit_inspired)}
            </span>
          </div>
        </ha-card>
      `);

      // Bind interactive listeners
      this.shadowRoot.querySelectorAll(".pg-pill").forEach((btn) => {
        btn.addEventListener("click", () => {
          const field = btn.getAttribute("data-field");
          const val = btn.getAttribute("data-val");
          if (field && val !== null) {
            this._pg[field] = val;
            if (field === "archetype") this._tweaks = {};
            this._checkedStages.clear();
            this._saveState();
            this._render();
          }
        });
      });

      this.shadowRoot.getElementById("sel-blend")?.addEventListener("change", (ev) => {
        this._pg.blend = ev.target.value;
        this._checkedStages.clear();
        this._saveState();
        this._render();
      });

      this.shadowRoot.getElementById("sel-intensity")?.addEventListener("change", (ev) => {
        this._pg.intensity = ev.target.value;
        this._checkedStages.clear();
        this._saveState();
        this._render();
      });

      // Hardened dose slider drag handling: ALWAYS clear _draggingDose on every pointer/blur exit!
      const rngDose = this.shadowRoot.getElementById("rng-dose");
      if (rngDose) {
        const endDrag = () => {
          if (!this._draggingDose) return;
          this._draggingDose = false;
          const next = pgRound1(Math.max(7, Math.min(28, Number(rngDose.value) || 18)));
          const changed = next !== this._pg.dose;
          this._pg.dose = next;
          if (changed) this._checkedStages.clear();
          this._saveState();
          this._render();
        };
        rngDose.addEventListener("pointerdown", () => {
          this._draggingDose = true;
        });
        rngDose.addEventListener("input", (ev) => {
          this._pg.dose = pgRound1(Math.max(7, Math.min(28, Number(ev.target.value) || 18)));
          const valEl = this.shadowRoot.getElementById("val-dose");
          if (valEl) valEl.textContent = `${this._pg.dose.toFixed(1)} g`;
        });
        rngDose.addEventListener("change", () => {
          this._draggingDose = false;
          this._pg.dose = pgRound1(Math.max(7, Math.min(28, Number(rngDose.value) || 18)));
          this._checkedStages.clear();
          this._saveState();
          this._render();
        });
        rngDose.addEventListener("pointerup", endDrag);
        rngDose.addEventListener("pointercancel", endDrag);
        rngDose.addEventListener("lostpointercapture", endDrag);
        rngDose.addEventListener("blur", endDrag);
      }

      this.shadowRoot.getElementById("btn-sync-dose")?.addEventListener("click", () => {
        const d = this._getHaDose();
        if (d !== null) {
          this._pg.dose = d;
          this._checkedStages.clear();
          this._saveState();
          this._render();
        }
      });

      this.shadowRoot.getElementById("btn-adapt-shot")?.addEventListener("click", () => {
        this._adaptFromLastShot(L);
      });

      this.shadowRoot.getElementById("btn-toggle-overlay")?.addEventListener("click", () => {
        this._showOverlay = !this._showOverlay;
        this._render();
      });

      this.shadowRoot.getElementById("btn-mode-extreme")?.addEventListener("click", () => {
        this._viewMode = "extreme";
        this._render();
      });
      this.shadowRoot.getElementById("btn-mode-expert")?.addEventListener("click", () => {
        this._viewMode = "expert";
        this._render();
      });
      this.shadowRoot.getElementById("btn-toggle-ft")?.addEventListener("click", () => {
        this._showFineTune = !this._showFineTune;
        this._render();
      });
      this.shadowRoot.getElementById("btn-clear-ft")?.addEventListener("click", () => {
        this._tweaks = {};
        this._checkedStages.clear();
        this._saveState();
        this._render();
      });

      this.shadowRoot.querySelectorAll("[data-temp-d]").forEach((btn) => {
        btn.addEventListener("click", () => {
          this._applyTweak(null, "tempDelta", Number(btn.getAttribute("data-temp-d")));
        });
      });

      this.shadowRoot.querySelectorAll("[data-st]").forEach((btn) => {
        btn.addEventListener("click", () => {
          this._applyTweak(
            Number(btn.getAttribute("data-st")),
            btn.getAttribute("data-k"),
            Number(btn.getAttribute("data-d"))
          );
        });
      });

      this.shadowRoot.querySelectorAll("[data-check-stage]").forEach((btn) => {
        btn.addEventListener("click", () => {
          const idx = Number(btn.getAttribute("data-check-stage"));
          if (this._checkedStages.has(idx)) this._checkedStages.delete(idx);
          else this._checkedStages.add(idx);
          this._render();
        });
      });

      // Favorites save/load/delete
      this.shadowRoot.getElementById("btn-toggle-save")?.addEventListener("click", () => {
        this._showSaveBar = !this._showSaveBar;
        if (!this._showSaveBar) this._presetDraftName = "";
        this._render();
      });
      this.shadowRoot.getElementById("inp-preset-name")?.addEventListener("input", (ev) => {
        this._presetDraftName = ev.target.value;
      });
      this.shadowRoot.getElementById("btn-save-cancel")?.addEventListener("click", () => {
        this._showSaveBar = false;
        this._presetDraftName = "";
        this._render();
      });
      this.shadowRoot.getElementById("btn-save-confirm")?.addEventListener("click", () => {
        const inp = this.shadowRoot.getElementById("inp-preset-name");
        const name = (inp?.value || "").trim().slice(0, 48) || `${L.default_preset_prefix} 1:${profile.ratio}`;
        const next = {
          name,
          pg: { ...this._pg },
          tweaks: JSON.parse(JSON.stringify(this._tweaks || {})),
        };
        this._updatePreset(name, next, renderedPresets.find((pr) => pr.name === name));
      });

      this.shadowRoot.querySelectorAll("[data-load-preset]").forEach((btn) => {
        btn.addEventListener("click", () => {
          const idx = Number(btn.getAttribute("data-load-preset"));
          const pr = renderedPresets[idx];
          if (pr && pr.pg) {
            this._pg = pgSanitizeState(pr.pg);
            this._tweaks = pr.tweaks && typeof pr.tweaks === "object" ? JSON.parse(JSON.stringify(pr.tweaks)) : {};
            this._checkedStages.clear();
            this._saveState();
            this._render();
          }
        });
      });

      this.shadowRoot.querySelectorAll("[data-del-preset]").forEach((btn) => {
        btn.addEventListener("click", () => {
          const idx = Number(btn.getAttribute("data-del-preset"));
          const pr = renderedPresets[idx];
          if (pr) this._updatePreset(pr.name, null, pr);
        });
      });

      // Clipboard exports
      this.shadowRoot.getElementById("btn-copy-profile")?.addEventListener("click", () => {
        this._copyProfileToClipboard(profile, sim, L, "text");
      });
      this.shadowRoot.getElementById("btn-copy-forum")?.addEventListener("click", () => {
        this._copyProfileToClipboard(profile, sim, L, "markdown");
      });

      this.shadowRoot.getElementById("btn-reset-profile")?.addEventListener("click", () => {
        this._pg = { ...PG_DEFAULTS };
        this._tweaks = {};
        this._checkedStages.clear();
        if (this._config.default_dose !== undefined) {
          const d = Number(this._config.default_dose);
          if (Number.isFinite(d) && d >= 7 && d <= 28) this._pg.dose = pgRound1(d);
        }
        try {
          window.localStorage.removeItem(PG_STORAGE_KEY);
          window.localStorage.removeItem(PG_STORAGE_KEY_V1);
        } catch {
          // Ignore
        }
        this._render();
      });

      // 60-FPS Interactive SVG hover & touch crosshair (no full DOM re-render!)
      const svg = this.shadowRoot.getElementById("pg-svg");
      if (svg) {
        svg.addEventListener("mousemove", (ev) => this._updateHoverCrosshair(ev.clientX, L));
        svg.addEventListener(
          "touchstart",
          (ev) => {
            if (ev.touches[0]) this._updateHoverCrosshair(ev.touches[0].clientX, L);
          },
          { passive: true }
        );
        svg.addEventListener(
          "touchmove",
          (ev) => {
            if (ev.touches[0]) this._updateHoverCrosshair(ev.touches[0].clientX, L);
          },
          { passive: true }
        );
        svg.addEventListener("mouseleave", () => this._clearHoverCrosshair(L));
        svg.addEventListener("touchend", () => this._clearHoverCrosshair(L));
      }
    }
  }

  // ===========================================================================
  // Automatic dashboard
  // ===========================================================================
  const DASHBOARD_I18N = {
    de: {
      cockpit: "Cockpit",
      statistics: "Statistik",
      library: "Bibliothek",
      generator: "Profil-Generator",
      grinder: "Mühle",
      status: "Status",
      today: "Heute",
      coffee_today: "Kaffee heute",
      tank_empty: "Wassertank leer",
      fault: "Störung",
      backflush_due: "Rückspülen fällig",
      descale_due: "Entkalken fällig",
      analysis: "Extraktionsanalyse",
      machine: "Maschine",
      choose_profile: "Brühprofil wählen",
      roaster: "Röster",
      coffee: "Kaffee",
      profile: "Profil",
      details: "Details",
      brew_time: "Letzte Bezugszeit",
      brew_count: "Bezüge lokal gezählt",
      brew_event: "Letzter Bezug",
      auto_sleep: "Auto-Standby (0 = aus)",
      refresh: "Aktualisieren",
      firmware: "Firmware",
      last_shot: "Letzter Bezug",
      shared: "Geteilt",
      recipe: "Rezept",
      shot_stats: "Bezüge & Kaffee",
      favorites: "Favoriten (30 Tage)",
      usage: "Strom & Wasser",
      energy: "Energie (kWh)",
      water: "Wasser (L)",
      shot_library: "Bezüge, Profile & Röster",
      maintenance: "Wartung & Konto",
      backflush_every: "Rückspülen nach",
      descale_every: "Entkalken nach",
      reload_catalog: "Katalog neu laden",
      refresh_account: "Konto aktualisieren",
      news: "Neues von MARO",
      video: "Video",
      changelog: "Changelog",
      library_count: "Gespeicherte Bezüge",
      cloud_off: "**Die MARO Cloud ist nicht verfügbar.** Prüfe die Verbindung im [Cockpit]({path}).",
      not_found: "**Kein MARO Model 1 gefunden.** Richte die [Integration]({path}) ein oder prüfe, ob sie geladen ist.",
      gbs: "Grind-by-Sync",
      auto_sync: "Autom. senden",
      predicted: "Prognose",
      local_recipe: "Mühlenrezept",
      signals: "Manuelle Signale an die Mühle",
      signal_ready: "Bezugsbereit",
      signal_tank: "Wassertank voll",
      grind_history: "Mahlverlauf",
      grind_trend: "Mahlgrad (7 Tage)",
      grind_setting: "Mahlgrad",
      target: "Sollwert",
      live: "Livewerte",
      scale: "Waage",
      grinder_state: "Status",
      motor_temperature: "Motor",
      targets: "Rezeptvorgaben",
      dose: "Dosis",
      dose_deviation: "Abweichung",
      brew_time_target: "Bezugszeit",
      recipe_mode: "Modus",
      recipe_slot: "Slot",
      recipes: "Rezepte",
      grinder_care: "Mühlenwartung",
      burr_health: "Mahlscheiben",
      connection: "Verbindung",
    },
    en: {
      cockpit: "Cockpit",
      statistics: "Statistics",
      library: "Library",
      generator: "Profile generator",
      grinder: "Grinder",
      status: "Status",
      today: "Today",
      coffee_today: "Coffee today",
      tank_empty: "Water tank empty",
      fault: "Machine fault",
      backflush_due: "Backflush due",
      descale_due: "Descaling due",
      analysis: "Extraction analysis",
      machine: "Machine",
      choose_profile: "Choose a brew profile",
      roaster: "Roaster",
      coffee: "Coffee",
      profile: "Profile",
      details: "Details",
      brew_time: "Last brew time",
      brew_count: "Shots counted locally",
      brew_event: "Last brew",
      auto_sleep: "Auto-standby (0 = off)",
      refresh: "Refresh",
      firmware: "Firmware",
      last_shot: "Last shot",
      shared: "Shared",
      recipe: "Recipe",
      shot_stats: "Shots and coffee",
      favorites: "Favorites (30 days)",
      usage: "Energy and water",
      energy: "Energy (kWh)",
      water: "Water (L)",
      shot_library: "Shots, profiles and roasters",
      maintenance: "Maintenance and account",
      backflush_every: "Backflush after",
      descale_every: "Descale after",
      reload_catalog: "Reload catalog",
      refresh_account: "Refresh account",
      news: "News from MARO",
      video: "Video",
      changelog: "Changelog",
      library_count: "Saved shots",
      cloud_off: "**The MARO Cloud is not available.** Check the connection in the [cockpit]({path}).",
      not_found: "**No MARO Model 1 found.** Set up the [integration]({path}) or check whether it is loaded.",
      gbs: "Grind-by-Sync",
      auto_sync: "Send automatically",
      predicted: "Prediction",
      local_recipe: "Grinder recipe",
      signals: "Manual signals to the grinder",
      signal_ready: "Ready to brew",
      signal_tank: "Tank full",
      grind_history: "Grind history",
      grind_trend: "Grind setting (7 days)",
      grind_setting: "Grind setting",
      target: "Target",
      live: "Live values",
      scale: "Scale",
      grinder_state: "Status",
      motor_temperature: "Motor",
      targets: "Recipe targets",
      dose: "Dose",
      dose_deviation: "Deviation",
      brew_time_target: "Brew time",
      recipe_mode: "Mode",
      recipe_slot: "Slot",
      recipes: "Recipes",
      grinder_care: "Grinder maintenance",
      burr_health: "Burrs",
      connection: "Connection",
    },
  };

  // Views for one MARO entry. `maro` and `grinder` map translation keys to entity
  // IDs. Everything the installation lacks stays out of the dashboard.
  function dashboardViews({ L, maro, grinder, entry, language, title, suffix }) {
    const m = (key) => maro[key]?.[0];
    const g = (key) => grinder?.[key]?.[0];
    const path = (name) => `${name}${suffix}`;
    const when = (entity, state) => (entity ? { visibility: [{ condition: "state", entity, state }] } : {});
    const online = when(m("binary_sensor.cloud_available"), "on");
    const hasCloud = Boolean(m("sensor.shots_today"));
    const hasLocal = Boolean(m("sensor.machine_status"));

    const heading = (text, icon, more) => ({ type: "heading", heading: text, icon, ...more });
    const wide = { grid_options: { columns: "full" } };
    const maroCard = (name, more) => ({
      type: `custom:maro-${name}-card`,
      ...(entry && { entry_id: entry }), ...(language && { language }), ...more, ...wide,
    });
    const grinderCard = (name, more) => ({ type: `custom:mahlkoenig-e64-ws-${name}-card`, ...more, ...wide });
    const badge = (entity, name, more) => entity && { type: "entity", entity, name, show_name: true, ...more };
    const alert = (entity, name) => badge(entity, name, { color: "red", ...when(entity, "on") });
    const tile = (entity, name, color, more) => entity && { type: "tile", entity, name, color, ...more };
    const press = (entity, name) => tile(entity, name, "teal", {
      hide_state: true,
      tap_action: { action: "perform-action", perform_action: "button.press", target: { entity_id: entity } },
    });
    const rows = (more, ...list) => {
      const entities = list.filter(([entity]) => entity).map(([entity, name]) => ({ entity, name }));
      return entities.length && { type: "entities", entities, ...wide, ...more };
    };
    const graph = (entities, name) => entities?.length && {
      type: "statistics-graph", title: name, entities, stat_types: ["change"],
      period: "day", days_to_show: 14, chart_type: "bar", ...wide,
    };
    // A heading needs at least one card below it.
    const group = (head, ...cards) => {
      const list = cards.filter(Boolean);
      return list.length ? [head, ...list] : [];
    };
    const section = (span, groups, more) => {
      const cards = groups.flat();
      return cards.length && { type: "grid", column_span: span, cards, ...more };
    };
    const view = (name, icon, columns, sections, more) => ({
      // A tab shows its icon instead of the title. With several machines only the title tells them apart.
      ...(title ? { title: `${L[name]} · ${title}` } : { title: L[name], icon }), path: path(name), type: "sections",
      max_columns: columns, sections: sections.filter(Boolean), ...more,
    });
    const offline = m("binary_sensor.cloud_available") && section(2, [[{
      type: "markdown", content: L.cloud_off.replace("{path}", `./${path("cockpit")}`), ...wide,
    }]], when(m("binary_sensor.cloud_available"), "off"));

    // Beside the shot card these two share a row, on a phone they stack.
    const half = { grid_options: { columns: 12 } };
    const profile = rows({ title: L.choose_profile, ...half },
      [m("select.profile_roaster"), L.roaster], [m("select.profile_coffee"), L.coffee], [m("select.profile_name"), L.profile]);
    const details = rows({ title: L.details, ...half },
      [m("event.brew"), L.brew_event], [m("sensor.last_brew_duration"), L.brew_time],
      [m("sensor.local_shots_total"), L.brew_count], [m("number.auto_sleep_minutes"), L.auto_sleep]);

    // The machine comes first, so that its buttons are at the top on a phone.
    const views = [view("cockpit", "mdi:coffee-maker", hasCloud ? 3 : 2, [
      section(1, [
        [heading(L.machine, "mdi:coffee-maker-check"), maroCard("maintenance", title && { title })],
        [press(m("button.force_refresh"), L.refresh), tile(m("update.firmware"), L.firmware, "blue", online)].filter(Boolean),
        group(heading(L.last_shot, "mdi:coffee", online),
          tile(m("binary_sensor.last_shot_shared"), L.shared, "indigo", online),
          tile(m("binary_sensor.last_shot_recipe"), L.recipe, "amber", online)),
      ]),
      hasCloud ? section(2, [
        [heading(L.analysis, "mdi:chart-bell-curve-cumulative", online), maroCard("shot", online)],
        [profile, details].filter(Boolean),
      ], hasLocal ? {} : online) : section(1, [[profile, details].filter(Boolean)]),
    ], {
      badges: [
        badge(m("sensor.machine_status"), L.status),
        badge(m("sensor.shots_today"), L.today, online),
        badge(m("sensor.coffee_dose_today"), L.coffee_today, online),
        alert(m("binary_sensor.water_tank_empty"), L.tank_empty),
        alert(m("binary_sensor.machine_fault"), L.fault),
        alert(m("binary_sensor.backflush_due"), L.backflush_due),
        alert(m("binary_sensor.descale_due"), L.descale_due),
      ].filter(Boolean),
    })];

    if (grinder) {
      views.push(view("grinder", "mdi:grain", 3, [
        section(2, [
          hasCloud ? [heading(L.gbs, "mdi:sync-circle", online), grinderCard("gbs", online)] : [],
          [
            tile(g("switch.maro_auto_sync"), L.auto_sync, "purple", hasCloud ? online : {}),
            tile(g("sensor.gbs_predicted_grind_size"), L.predicted, "teal", hasCloud ? online : {}),
            tile(g("select.local_recipe"), L.local_recipe, "amber", { features: [{ type: "select-options" }], ...wide }),
          ].filter(Boolean),
          group(heading(L.signals, "mdi:transit-connection-variant"),
            tile(g("switch.gbs_machine_ready"), L.signal_ready, "indigo"),
            tile(g("switch.gbs_tank_full"), L.signal_tank, "indigo")),
          [heading(L.grind_history, "mdi:chart-line"), grinderCard("history", { title: L.grind_history, limit: 15 })],
          group(heading(L.grind_trend, "mdi:history"), g("sensor.grind_setting") && {
            type: "history-graph", hours_to_show: 168, ...wide,
            entities: [[g("sensor.grind_setting"), L.grind_setting], [g("sensor.grind_setting_target"), L.target]]
              .filter(([entity]) => entity).map(([entity, name]) => ({ entity, name })),
          }),
        ]),
        section(1, [
          [grinderCard("overview")],
          group(heading(L.live, "mdi:dialpad"),
            tile(g("sensor.grind_setting_live"), L.grind_setting, "amber"),
            tile(g("sensor.live_scale_weight"), L.scale, "teal"),
            tile(g("sensor.live_grinder_state"), L.grinder_state, "blue"),
            tile(g("sensor.motor_temperature"), L.motor_temperature, "orange")),
          group(heading(L.targets, "mdi:bullseye-arrow"),
            tile(g("sensor.dose_target"), L.dose, "amber"),
            tile(g("sensor.dose_deviation"), L.dose_deviation, "orange"),
            tile(g("sensor.grind_setting_target"), L.grind_setting, "purple"),
            tile(g("sensor.brew_time_target"), L.brew_time_target, "teal"),
            tile(g("sensor.recipe_mode"), L.recipe_mode, "blue"),
            tile(g("sensor.recipe_index"), L.recipe_slot, "indigo")),
          [heading(L.recipes, "mdi:book-open-variant"), grinderCard("recipes", { title: L.recipes })],
          group(heading(L.grinder_care, "mdi:wrench"),
            press(g("button.force_refresh"), L.refresh),
            tile(g("update.firmware"), L.firmware, "blue"),
            tile(g("sensor.disc_health"), L.burr_health, "green"),
            tile(g("binary_sensor.gbs_grinder_connected"), L.connection, "green")),
        ]),
      ]));
    }

    if (hasCloud) {
      views.push(view("statistics", "mdi:chart-bar", 3, [
        offline,
        section(2, [[heading(L.shot_stats, "mdi:chart-areaspline"), maroCard("stats")]], online),
        section(1, [
          group(heading(L.favorites, "mdi:trophy-outline"),
            tile(m("sensor.favorite_roaster_30d"), L.roaster, "purple"),
            tile(m("sensor.favorite_coffee_30d"), L.coffee, "amber"),
            tile(m("sensor.favorite_profile_30d"), L.profile, "teal")),
          group(heading(L.usage, "mdi:lightning-bolt"),
            graph(maro["sensor.energy_used_total"], L.energy), graph(maro["sensor.water_used_total"], L.water)),
        ], online),
      ]), view("library", "mdi:book-open-variant", 3, [
        offline,
        section(2, [[heading(L.shot_library, "mdi:database-search"), maroCard("explore")]], online),
        section(1, [
          group(heading(L.maintenance, "mdi:account-cog"), rows({},
            [m("number.backflush_interval"), L.backflush_every], [m("number.descale_interval"), L.descale_every],
            [m("button.full_sync"), L.reload_catalog], [m("button.refresh_claims"), L.refresh_account])),
          group(heading(L.news, "mdi:bullhorn-outline"), rows({},
            [m("sensor.latest_video"), L.video], [m("sensor.latest_changelog"), L.changelog],
            [m("sensor.shots_library_total"), L.library_count])),
        ], online),
      ]));
    }

    const dose = g("sensor.dose_target") || m("sensor.last_shot_dose");
    const grind = g("sensor.grind_setting_live") || g("sensor.grind_setting");
    views.push(view("generator", "mdi:tune-variant", 2, [
      section(2, [[maroCard("profile-generator", { ...(dose && { dose_entity: dose }), ...(grind && { grinder_entity: grind }) })]]),
    ]));
    return views;
  }

  // Home Assistant calls generate() when the dashboard opens and again after
  // shouldRegenerate(), for example once new firmware adds an entity.
  class MaroDashboardStrategy extends HTMLElement {
    static getConfigElement() {
      return document.createElement("maro-dashboard-editor");
    }

    static getCreateSuggestions() {
      return { title: "MARO Model 1", icon: "mdi:coffee-maker" };
    }

    static shouldRegenerate(_config, before, after) {
      return before.entities !== after.entities || before.devices !== after.devices || getLang(before) !== getLang(after);
    }

    static async generate(config, hass) {
      const language = ["de", "en"].includes(config?.language) ? config.language : null;
      const L = DASHBOARD_I18N[getLang(language ? { language } : hass)];
      // A device can also belong to other integrations, for example a router. Ask which entries are MARO.
      let entries = await hass.callWS({ type: "config_entries/get", domain: DOMAIN });
      if (config?.entry_id) entries = entries.filter((entry) => entry.entry_id === config.entry_id);
      const machines = entries.map((entry) => ({
        entry,
        maro: findEntities(hass, DOMAIN, (device) => device?.config_entries.includes(entry.entry_id)),
      })).filter(({ maro }) => Object.keys(maro).length);
      if (!machines.length) {
        const content = L.not_found.replace("{path}", `/config/integrations/integration/${DOMAIN}`);
        return { views: [{ title: "MARO Model 1", cards: [{ type: "markdown", content }] }] };
      }

      // Without a choice, the first grinder goes with the first machine.
      const grinderDevice = Object.values(hass.entities).find((meta) => meta.platform === GRINDER_DOMAIN)?.device_id;
      const grinder = grinderDevice && findEntities(hass, GRINDER_DOMAIN, (device) => device?.id === grinderDevice);
      const several = machines.length > 1;
      return {
        views: machines.flatMap(({ entry, maro }, i) => dashboardViews({
          L, maro, language,
          grinder: i === 0 && grinder,
          entry: several || config?.entry_id ? entry.entry_id : null,
          title: several ? entry.title : "",
          suffix: i ? `-${i + 1}` : "",
        })),
      };
    }
  }

  // ===========================================================================
  // Visual Card Config Editors (Home Assistant native <ha-form>, zero YAML!)
  // ===========================================================================
  const EDITOR_LABELS = {
    de: {
      title: "Kartentitel (optional)",
      language: "Sprache",
      only_entry: "Nur diese Maschine anzeigen (optional)",
      entry_id: "MARO Model 1 Integration (bei mehreren Einträgen erforderlich)",
      power_switch: "Smart-Plug Schalter (optional)",
      power_sensor: "Smart-Plug Leistungssensor in Watt (optional)",
      default_days: "Standard-Zeitraum",
      default_tab: "Standard-Tab",
      tab_library: "Bezugsdatenbank",
      tab_profiles: "Profilsuche",
      tab_roasters: "Kaffees & Röster",
      dose_entity: "Dosis-Sensor / Mühlen-Entität für Auto-Sync (optional)",
      grinder_entity: "Mahlgrad-Sensor (z. B. Mahlkönig E64 WS, optional)",
      default_dose: "Standard-Dosis in Gramm (optional)",
    },
    en: {
      title: "Card title (optional)",
      language: "Language",
      only_entry: "Show only this machine (optional)",
      entry_id: "MARO Model 1 entry (required for multiple entries)",
      power_switch: "Smart Plug switch entity (optional)",
      power_sensor: "Smart Plug power sensor in Watts (optional)",
      default_days: "Default time range",
      default_tab: "Default tab",
      tab_library: "Shot Library",
      tab_profiles: "Profile Search",
      tab_roasters: "Coffees & Roasters",
      dose_entity: "Dose sensor / grinder entity for auto-sync (optional)",
      grinder_entity: "Grind setting sensor (e.g. Mahlkönig E64 WS, optional)",
      default_dose: "Default dose in grams (optional)",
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
          const key = schema.label || schema.name;
          return EDITOR_LABELS[lang]?.[key] || EDITOR_LABELS.en[key] || key;
        };
        form.addEventListener("value-changed", (ev) => {
          ev.stopPropagation();
          const raw = ev.detail?.value || {};
          const next = { ...this._config };
          for (const [key, val] of Object.entries(raw)) {
            if (val === "" || val === undefined || val === null) {
              delete next[key];
            } else if (key === "default_days" || key === "default_dose") {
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
          this._form.schema = [
            ...schemaFactory(lang),
            { name: "language", selector: { select: { options: [
              { value: "auto", label: "Home Assistant" },
              { value: "de", label: "Deutsch" },
              { value: "en", label: "English" },
            ] } } },
          ];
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
    "maro-dashboard-editor": () => [
      { name: "entry_id", label: "only_entry", selector: { config_entry: { integration: DOMAIN } } },
    ],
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
    "maro-profile-generator-card-editor": () => [
      { name: "title", selector: { text: {} } },
      { name: "entry_id", selector: { config_entry: { integration: DOMAIN } } },
      { name: "dose_entity", selector: { entity: { domain: ["sensor", "number", "input_number"] } } },
      { name: "grinder_entity", selector: { entity: { domain: ["sensor", "number"] } } },
      { name: "default_dose", selector: { number: { min: 7, max: 28, step: 0.5, unit_of_measurement: "g", mode: "box" } } },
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
    ["maro-profile-generator-card", MaroProfileGeneratorCard, "MARO Model 1: Profile Generator", "MARO Profile Studio: 5 archetypes, process rules, headroom/erosion physics, live last-shot overlay, Dial-In Coach, stage fine-tuning & favorites"],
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

  // "Add dashboard" lists this entry from Home Assistant 2026.5 on. Older versions
  // need `strategy: {type: custom:maro-model-1}` in the raw configuration editor.
  if (!customElements.get("ll-strategy-dashboard-maro-model-1")) {
    customElements.define("ll-strategy-dashboard-maro-model-1", MaroDashboardStrategy);
    (window.customStrategies ||= []).push({
      type: "maro-model-1", strategyType: "dashboard", name: "MARO Model 1",
      description: "Cockpit, statistics, library and profile generator for your espresso machine",
      documentationURL: "https://github.com/ressl/maro-model-1#dashboards",
    });
  }

  console.info(`%c MARO MODEL 1 CARDS %c v${VERSION} `, "background:#90218A;color:#fff;font-weight:700;padding:2px 6px;border-radius:4px 0 0 4px;", "background:#221c27;color:#ffc452;font-weight:700;padding:2px 6px;border-radius:0 4px 4px 0;");
})();
