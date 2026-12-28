// Behaviour checks for the bundled cards. Prints {name: error or null} as JSON.
// Usage: node tests/js/cards.js path/to/maro-model-1-cards.js
"use strict";

const assert = require("node:assert/strict");
const { readFileSync } = require("node:fs");
const vm = require("node:vm");
const { Element, Node, page } = require("./dom.js");

const script = new vm.Script(readFileSync(process.argv[2], "utf8"));
const checks = [];
const check = (name, run) => checks.push([name, run]);
const settle = async () => {
  for (let i = 0; i < 4; i++) await new Promise(setImmediate);
};

// --- environment -----------------------------------------------------------

function load() {
  const registry = new Map();
  const storage = new Map();
  const frames = [];
  const observers = [];
  const windowEvents = new Node();
  const window = {
    customCards: [],
    devicePixelRatio: 1,
    localStorage: {
      getItem: (key) => storage.get(key) ?? null,
      setItem: (key, value) => storage.set(key, String(value)),
      removeItem: (key) => storage.delete(key),
    },
    addEventListener: (type, listener) => windowEvents.addEventListener(type, listener),
    removeEventListener: (type, listener) => windowEvents.removeEventListener(type, listener),
    dispatchEvent: (event) => windowEvents.fire(event.type, { detail: event.detail }),
    ResizeObserver: class {
      constructor(callback) { Object.assign(this, { callback, targets: new Set() }); observers.push(this); }
      observe(target) { this.targets.add(target); }
      disconnect() { this.targets.clear(); }
    },
  };
  script.runInNewContext({
    console: { info() {}, warn() {}, error() {} },
    HTMLElement: class extends Element {},
    customElements: { define: (tag, card) => registry.set(tag, card), get: (tag) => registry.get(tag) },
    window,
    document: { createElement: (name) => new Element(name), body: page.body },
    navigator: { locks: { request: async (_, update) => update() } },
    CustomEvent: class { constructor(type, init) { Object.assign(this, { type, detail: init?.detail }); } },
    FormData: class {
      constructor(form) {
        this.fields = form.querySelectorAll("input, select")
          .filter((el) => el.name && !el.disabled && (el.type !== "checkbox" || el.checked))
          .map((el) => [el.name, el.value]);
      }
      get(name) { return this.fields.find(([key]) => key === name)?.[1] ?? null; }
      [Symbol.iterator]() { return this.fields[Symbol.iterator](); }
    },
    requestAnimationFrame: (draw) => frames.push(draw),
    cancelAnimationFrame() {},
    // No check waits for time to pass.
    setTimeout: () => 1, clearTimeout() {}, setInterval: () => 1, clearInterval() {},
    performance: { now: () => 0 },
    TextEncoder, URL,
  });
  return {
    window, observers,
    draw: () => { for (const frame of frames.splice(0)) frame(0); },
    async mount(tag, hass, config = {}) {
      const card = new (registry.get(tag))();
      card.setConfig(config);
      page.body.appendChild(card);
      card.connectedCallback();
      card.hass = hass;
      await settle();
      return card;
    },
  };
}

const $ = (card, selector) => card.shadowRoot.querySelector(selector);
const focused = (card) => card.shadowRoot.activeElement;
const text = (el) => el.textContent.replace(/\s+/g, " ").trim();

const shot = (shotId, more = {}) => ({
  shotId, roaster: { name: "Roaster" }, coffee: { name: "Coffee" }, profile: { name: "Profile" },
  date: "27.11.26 09:53", dose: 18, yield: 36, duration: 28, brew_temp: 92,
  time: [0, 10, 20, 28], pressure: [0, 9, 9, 6], flow: [3, 1, 2, 2], weight: [0, 1, 20, 36], ...more,
});

const state = (more = {}) => ({
  ready: true, entry_id: "one", cloud_enabled: true, cloud_configured: true, cloud_available: true,
  local_enabled: true, write_actions_enabled: true, morning: null,
  local: {
    host: "machine", available: true, status: "idle", is_awake: true, active_profile_id: "a",
    active_profile: { mode: "expert" }, profiles: [{ id: "a", label: "A" }, { id: "b", label: "B" }],
  },
  machines: [{
    machine_id: "1", version: "2.2", shots_total: 5, water_used_l: 1, energy_kwh: 1, on_time_seconds: 60,
    shots_since_backflush: 1, backflush_threshold: 10, shots_since_descale: 1, descale_threshold: 10,
  }],
  smart_plug: { switch_entity: "switch.plug", power_entity: "sensor.power" },
  latest_shot: shot("s1"), latest_analytics: null, recent_shots: [shot("s1"), shot("s2")],
  total_shots_library: 45, today_date: "2026-12-28",
  shot_stats: { daily: [{ date: "2026-12-28", recordCount: 2, totalDose: 36, totalOutput: 72 }], coffee: [] },
  ...more,
});

// `api` answers WebSocket messages by type. Tests change `backend.state` between updates.
function connect(api = {}, more = {}) {
  const backend = { calls: [], services: [], state: state(), service: async () => {} };
  let stamp = 0;
  backend.hass = {
    language: "en", user: { is_admin: true },
    entities: { "sensor.status": { platform: "maro_model_1", translation_key: "machine_status" } },
    states: {
      "sensor.status": { state: "idle", last_updated: "0" },
      "switch.plug": { state: "on", attributes: {} },
      "sensor.power": { state: "100", attributes: { unit_of_measurement: "W" } },
    },
    callWS: async (msg) => {
      const type = msg.type.split("/")[1];
      backend.calls.push({ ...msg, type });
      if (api[type]) return api[type](msg);
      if (type === "get_state") return { ...backend.state };
      if (type === "shot_stats") return { stats: { daily: [] }, end_date: backend.state.today_date };
      return {};
    },
    callService: async (domain, service, data) => {
      backend.services.push([domain, service, data]);
      return backend.service(service, data);
    },
    ...more,
  };
  backend.count = (type) => backend.calls.filter((call) => call.type === type).length;
  // Any tracked entity change makes the cards fetch their state again.
  backend.update = async (card, states = {}) => {
    const status = { state: "idle", last_updated: String(++stamp) };
    backend.hass = { ...backend.hass, states: { ...backend.hass.states, "sensor.status": status, ...states } };
    card.hass = backend.hass;
    await settle();
  };
  // Other entities, such as the power sensor, do not.
  backend.set = (card, states) => {
    backend.hass = { ...backend.hass, states: { ...backend.hass.states, ...states } };
    card.hass = backend.hass;
  };
  return backend;
}

const watts = (value) => ({ "sensor.power": { state: value, attributes: { unit_of_measurement: "W" } } });

function plan(more = {}) {
  const days = Array.from({ length: 8 }, (_, i) => ({
    day: new Date(Date.UTC(2026, 11, 28 + i)).toISOString().slice(0, 10), time: "07:15", block: null, guard: null,
  }));
  return {
    settings: {
      learn: false, time: "07:15", lead: 15, days: [0, 1, 2, 3, 4, 5, 6], holiday: "", vacation: false,
      from_date: "", through_date: "", away: "", presence: "",
    },
    enabled: false, revision: "r1", days, minimum_samples: 3, recorded_today: false, last: null, seeded: [],
    sample_count: 0, can_seed: false, zone: "Europe/Zurich", ...more,
  };
}

async function openMorning(more) {
  const morning = { reply: async () => plan() };
  const backend = connect({ morning: (msg) => morning.reply(msg) }, more);
  backend.state = state({ morning: plan() });
  const card = await load().mount("maro-maintenance-card", backend.hass);
  const details = $(card, "#morning details");
  details.open = true;
  details.ontoggle({ target: details });
  await settle();
  return {
    card, morning,
    poll: async () => { await card._morning.refresh(); await settle(); },
    type: (time) => {
      const input = $(card, "#morning form").elements.time;
      input.value = time;
      input.fire("input");
    },
    save: async () => { $(card, "#morning form").fire("submit"); await settle(); },
    saves: () => backend.calls.filter((call) => call.action === "save"),
    time: () => $(card, "#morning form").elements.time.value,
    notice: () => $(card, "#notice").textContent,
    buttons: () => $(card, "#controls").querySelectorAll("button")
      .map((button) => button.textContent + (button.disabled ? " (disabled)" : "")),
  };
}

const lost = async () => { throw new Error("Connection lost"); };

// --- 1. morning panel ------------------------------------------------------

check("morning_recovers_after_missed_poll", async () => {
  const panel = await openMorning();
  panel.morning.reply = lost;
  await panel.poll();
  assert.equal($(panel.card, "#armed").textContent, "Status unknown");
  assert.match(panel.notice(), /unconfirmed/);
  panel.morning.reply = async () => plan();
  await panel.poll();
  assert.equal($(panel.card, "#armed").textContent, "Auto off");
  assert.equal(panel.notice(), "");
  assert.deepEqual(panel.buttons(), ["Enable automatic start", "Reload"]);
});

check("morning_keeps_and_saves_draft_after_missed_poll", async () => {
  const panel = await openMorning();
  panel.type("06:30");
  panel.morning.reply = lost;
  await panel.poll();
  panel.morning.reply = async () => plan();
  await panel.poll();
  assert.equal(panel.time(), "06:30");
  await panel.save();
  assert.equal(panel.saves().length, 1);
  assert.equal(panel.saves()[0].settings.time, "06:30");
  assert.equal(panel.saves()[0].revision, "r1");
});

check("morning_recovers_through_state_update", async () => {
  const panel = await openMorning();
  panel.morning.reply = lost;
  await panel.poll();
  await panel.card._fetchBootstrap();
  assert.equal(panel.notice(), "");
  assert.deepEqual(panel.buttons(), ["Enable automatic start", "Reload"]);
});

check("morning_failed_save_stays_blocked_until_reload", async () => {
  const panel = await openMorning();
  panel.type("06:30");
  panel.morning.reply = lost;
  await panel.save();
  panel.morning.reply = async () => plan();
  await panel.poll();
  assert.match(panel.notice(), /unconfirmed/);
  await panel.save();
  assert.equal(panel.saves().length, 1);
  assert.ok(!panel.buttons().includes("Enable automatic start"));
  $(panel.card, '[data-action="read"]').click();
  await settle();
  assert.equal(panel.notice(), "");
  panel.type("06:45");
  await panel.save();
  assert.equal(panel.saves().length, 2);
});

check("morning_changed_revision_still_blocks_saving", async () => {
  const panel = await openMorning();
  panel.type("06:30");
  panel.morning.reply = lost;
  await panel.poll();
  panel.morning.reply = async () => plan({ revision: "r2" });
  await panel.poll();
  assert.match(panel.notice(), /plan changed/);
  assert.equal(panel.time(), "06:30");
  await panel.save();
  assert.equal(panel.saves().length, 0);
});

check("morning_focus_leaves_closed_confirmation", async () => {
  const panel = await openMorning();
  $(panel.card, '[data-action="enable"]').click();
  $(panel.card, '[data-action="confirm"]').focus();
  panel.morning.reply = lost;
  await panel.poll();
  assert.equal($(panel.card, '[data-action="confirm"]'), null);
  assert.equal(focused(panel.card)?.dataset.action, "read");
});

// --- 2. unsubmitted input --------------------------------------------------

check("explore_keeps_shot_search_focus_and_caret", async () => {
  const backend = connect();
  const card = await load().mount("maro-explore-card", backend.hass);
  const input = $(card, "#inp-shot-search");
  input.focus();
  input.value = "ethiopia";
  input.setSelectionRange(3, 5);
  await backend.update(card);
  assert.notEqual($(card, "#inp-shot-search"), input);
  assert.equal($(card, "#inp-shot-search").value, "ethiopia");
  assert.equal(focused(card)?.id, "inp-shot-search");
  assert.deepEqual([focused(card).selectionStart, focused(card).selectionEnd], [3, 5]);
});

check("explore_keeps_profile_query_and_filters", async () => {
  const backend = connect({ search_profiles: async () => ({ shots: [] }) });
  const card = await load().mount("maro-explore-card", backend.hass, { default_tab: "profiles" });
  $(card, "#inp-prof-q").value = "blooming";
  $(card, "#chk-recipes").checked = false;
  $(card, "#chk-curated").checked = false;
  $(card, "#chk-curated").focus();
  await backend.update(card);
  assert.equal($(card, "#inp-prof-q").value, "blooming");
  assert.equal($(card, "#chk-recipes").checked, false);
  assert.equal($(card, "#chk-curated").checked, false);
  assert.equal(focused(card)?.id, "chk-curated");
  $(card, "#btn-prof-search").click();
  await settle();
  const { query, recipes_only, curated } = backend.calls.at(-1);
  assert.deepEqual([query, recipes_only, curated], ["blooming", false, false]);
});

async function openCoffeeForm(backend) {
  const card = await load().mount("maro-explore-card", backend.hass, { default_tab: "roasters" });
  $(card, "#btn-add-coffee").click();
  $(card, "#form-coffee").elements.name.value = "My bean";
  $(card, "#form-coffee").elements.origin.value = "Kenya";
  return card;
}

check("explore_keeps_coffee_form", async () => {
  const backend = connect({ coffees: async () => ({ coffees: [{ name: "Other" }] }) });
  const card = await openCoffeeForm(backend);
  $(card, "#form-coffee").elements.origin.focus();
  await backend.update(card);
  assert.equal($(card, "#form-coffee").elements.name.value, "My bean");
  assert.equal($(card, "#form-coffee").elements.origin.value, "Kenya");
  assert.equal(focused(card)?.name, "origin");
});

// --- 3. power readings -----------------------------------------------------

check("cockpit_power_reading_keeps_profile_list", async () => {
  const backend = connect();
  const card = await load().mount("maro-maintenance-card", backend.hass);
  const list = $(card, "#sel-local-profile");
  list.focus();
  backend.set(card, watts("250"));
  assert.match(text($(card, ".plug-bar")), /250 W/);
  assert.equal($(card, "#sel-local-profile"), list);
  assert.equal(focused(card), list);
  // A refresh without visible changes leaves an open list alone, too.
  await backend.update(card);
  assert.equal($(card, "#sel-local-profile"), list);
});

check("cockpit_plug_button_survives_power_reading", async () => {
  const backend = connect();
  const card = await load().mount("maro-maintenance-card", backend.hass);
  $(card, "#btn-plug").focus();
  backend.set(card, watts("250"));
  assert.equal(focused(card)?.id, "btn-plug");
  focused(card).click();
  assert.equal(backend.services.length, 1);
});

check("cockpit_plug_button_follows_configuration", async () => {
  const backend = connect();
  backend.hass.states["switch.other"] = { state: "on", attributes: {} };
  const card = await load().mount("maro-maintenance-card", backend.hass);
  card.setConfig({ power_switch: "switch.other" });
  $(card, "#btn-plug").click();
  assert.deepEqual(backend.services.map(([, , data]) => data.entity_id), ["switch.other"]);
});

// --- 4. add coffee ---------------------------------------------------------

check("explore_shows_failed_coffee_and_keeps_form", async () => {
  const backend = connect();
  const card = await openCoffeeForm(backend);
  let reject;
  backend.service = () => new Promise((_, fail) => { reject = fail; });
  $(card, "#form-coffee").fire("submit");
  $(card, "#form-coffee").fire("submit");
  assert.equal(backend.services.length, 1, "a second submit must not create a duplicate");
  reject(new Error("name <taken>"));
  await settle();
  assert.equal(text($(card, '[role="alert"]')), "Could not save coffee. name <taken>");
  assert.equal($(card, "#form-coffee").elements.name.value, "My bean");
  backend.service = async () => {};
  $(card, "#form-coffee").fire("submit");
  await settle();
  assert.equal(backend.services.length, 2);
  assert.equal($(card, "#form-coffee"), null);
  assert.equal($(card, '[role="alert"]'), null);
});

// --- 5. library pages ------------------------------------------------------

check("explore_failed_page_keeps_list", async () => {
  let reply = async ({ page: number }) => ({ shots: [shot("p" + number)], totalPages: 5 });
  const backend = connect({ shots_list: (msg) => reply(msg) });
  const card = await load().mount("maro-explore-card", backend.hass);
  const works = reply;
  $(card, "#btn-next").click();
  await settle();
  assert.equal($(card, "[data-open-shot]").dataset.openShot, "p2");
  reply = lost;
  $(card, "#btn-next").click();
  await settle();
  assert.equal(text($(card, '[role="alert"]')), "Could not load shots.");
  assert.equal($(card, "[data-open-shot]").dataset.openShot, "p2");
  assert.doesNotMatch(text($(card, ".list")), /No shots/);
  reply = works;
  $(card, "#btn-next").click();
  await settle();
  assert.equal($(card, "[data-open-shot]").dataset.openShot, "p3");
  assert.equal($(card, '[role="alert"]'), null);
});

check("explore_failed_search_keeps_term_and_list", async () => {
  let reply = lost;
  const backend = connect({ shots_list: (msg) => reply(msg) });
  const card = await load().mount("maro-explore-card", backend.hass);
  $(card, "#inp-shot-search").value = "kenya";
  $(card, "#btn-shot-search").click();
  await settle();
  assert.equal($(card, "#inp-shot-search").value, "kenya");
  assert.equal($(card, "[data-open-shot]").dataset.openShot, "s1");
  // The pager belongs to the list on screen, not to the failed search.
  reply = async () => ({ shots: [shot("p2")], totalPages: 5 });
  $(card, "#btn-next").click();
  await settle();
  assert.deepEqual([backend.calls.at(-1).search, backend.calls.at(-1).page], ["", 2]);
});

// --- 6. keyboard and assistive technology ----------------------------------

check("explore_rows_open_with_keyboard", async () => {
  const env = load();
  const card = await env.mount("maro-explore-card", connect().hass);
  const opened = [];
  env.window.addEventListener("maro-select-shot", (event) => opened.push(event.detail.shotId));
  const row = $(card, '[data-open-shot="s2"]');
  row.press();
  assert.equal(focused(card), row);
  assert.deepEqual(opened, ["s2"]);
});

const labelled = (card, el) => el.getAttribute("aria-label") || text($(card, `label[for="${el.id}"]`) || new Element());

check("generator_controls_have_names", async () => {
  const card = await load().mount("maro-profile-generator-card", connect().hass);
  assert.equal(labelled(card, $(card, "#rng-dose")), "Dose (g)");
  assert.equal(labelled(card, $(card, "#sel-blend")), "Arabica / Robusta");
  assert.equal(labelled(card, $(card, "#sel-intensity")), "Intensity");
  $(card, "#btn-toggle-ft").click();
  const names = card.shadowRoot.querySelectorAll(".pg-step").map((button) => button.getAttribute("aria-label"));
  assert.equal(names.length, 34);
  assert.equal(new Set(names).size, names.length, "every step button needs its own name");
  assert.ok(names.includes("Decrease Target, 1. Pre-Infusion"));
  assert.ok(names.includes("Increase Temperature"));
});

check("toggles_report_their_state", async () => {
  const env = load();
  const backend = connect({ search_profiles: async () => ({ shots: [] }) });
  const pressed = (card, selector) => $(card, selector).getAttribute("aria-pressed");
  const cases = [
    ["maro-shot-card", '[data-series="flow"]', "true", "false"],
    ["maro-stats-card", '[data-days="90"]', "false", "true"],
    ["maro-explore-card", '[data-tab="profiles"]', "false", "true"],
    ["maro-profile-generator-card", '[data-val="turbo"]', "false", "true"],
    ["maro-profile-generator-card", "#btn-toggle-ft", "false", "true"],
    ["maro-profile-generator-card", '[data-check-stage="0"]', "false", "true"],
  ];
  for (const [tag, selector, before, after] of cases) {
    const card = await env.mount(tag, backend.hass);
    assert.equal(pressed(card, selector), before, selector);
    $(card, selector).click();
    await settle();
    assert.equal(pressed(card, selector), after, selector);
  }
});

check("focus_survives_activation_in_every_card", async () => {
  const env = load();
  const backend = connect({ search_profiles: async () => ({ shots: [] }) });
  const cases = [
    ["maro-shot-card", '[data-series="flow"]'],
    ["maro-shot-card", "#btn-stages"],
    ["maro-stats-card", '[data-days="90"]'],
    ["maro-maintenance-card", "#btn-preheat"],
    ["maro-explore-card", '[data-tab="profiles"]'],
    ["maro-profile-generator-card", '[data-val="turbo"]'],
    ["maro-profile-generator-card", "#btn-toggle-ft"],
  ];
  for (const [tag, selector] of cases) {
    const card = await env.mount(tag, backend.hass);
    $(card, selector).press();
    await settle();
    assert.ok(focused(card), `${tag} ${selector} lost focus`);
    assert.equal(focused(card), $(card, selector));
  }
  const card = await env.mount("maro-profile-generator-card", backend.hass);
  const slider = $(card, "#rng-dose");
  slider.focus();
  slider.value = "18.5";
  slider.fire("change");
  assert.equal(focused(card)?.id, "rng-dose");
  assert.equal($(card, "#rng-dose").value, "18.5");
});

check("focus_stays_on_button_at_its_limit", async () => {
  const backend = connect({ shots_list: async () => ({ shots: [shot("p")], totalPages: 2 }) });
  const card = await load().mount("maro-explore-card", backend.hass);
  $(card, "#btn-next").press();
  await settle();
  assert.equal(focused(card)?.id, "btn-next");
  assert.equal(focused(card).getAttribute("aria-disabled"), "true");
  focused(card).click();
  assert.equal(backend.count("shots_list"), 1);
});

check("focus_moves_on_when_control_disappears", async () => {
  const env = load();
  const viewer = await env.mount("maro-shot-card", connect({
    shot_detail: async () => ({ shot: shot("s2"), analytics: null }),
  }).hass);
  await viewer._loadShotById("s2");
  $(viewer, "#btn-latest").press();
  await settle();
  assert.equal($(viewer, "#btn-latest"), null);
  assert.equal(focused(viewer)?.id, "sel-shot");

  // Focus must not land on the delete button of the next recipe.
  const studio = await env.mount("maro-profile-generator-card", connect().hass);
  for (const name of ["A", "B"]) {
    $(studio, "#btn-toggle-save").click();
    $(studio, "#inp-preset-name").value = name;
    $(studio, "#btn-save-confirm").click();
    await settle();
  }
  $(studio, '[data-del-preset="0"]').press();
  await settle();
  assert.deepEqual(studio._presets.map((preset) => preset.name).join(), "A");
  assert.equal(focused(studio)?.id, "btn-toggle-save");
});

// --- 7. unknown numbers ----------------------------------------------------

check("unknown_numbers_are_not_zero", async () => {
  const env = load();
  const unknown = { yield: null, duration: null, brew_temp: null };
  const backend = connect();
  backend.state = state({
    latest_shot: shot("s1", unknown), recent_shots: [shot("s1", unknown)],
    latest_analytics: { duration_s: 28, brew_ratio: null, peak_pressure_bar: null, channeling_level: "low" },
    shot_stats: { daily: [{ date: "2026-12-28", recordCount: 1, totalDose: null, totalOutput: null }], coffee: [] },
  });
  const explore = await env.mount("maro-explore-card", backend.hass);
  const row = text($(explore, ".list-row"));
  assert.match(row, /18\.0g → –g/);
  assert.match(row, /–s · –°C/);
  assert.doesNotMatch(row, /1:/);
  const viewer = await env.mount("maro-shot-card", backend.hass);
  assert.match(text($(viewer, ".kpi-grid")), /Yield– g Ratio– Duration– s Temp– °C/);
  const studio = await env.mount("maro-profile-generator-card", backend.hass);
  assert.match(text($(studio, ".pg-coach-badges")), /– g \(1:–\) · – bar/);
  const stats = await env.mount("maro-stats-card", backend.hass);
  assert.match(text($(stats, ".kpi-grid")), /Shots1 Coffee– g Yield– ml/);
});

check("known_numbers_still_add_up", async () => {
  const backend = connect();
  backend.state.shot_stats.daily.push({ date: "2026-12-27", recordCount: 1, totalDose: null, totalOutput: 0 });
  const env = load();
  const stats = await env.mount("maro-stats-card", backend.hass);
  assert.match(text($(stats, ".kpi-grid")), /Shots3 Coffee36 g Yield72 ml/);
  backend.state = state({ shot_stats: { daily: [], coffee: [] } });
  const empty = await env.mount("maro-stats-card", backend.hass);
  assert.match(text($(empty, ".kpi-grid")), /Shots0 Coffee0 g Yield0 ml/);
});

// --- 8. and 9. cockpit controls ---------------------------------------------

check("cockpit_unavailable_plug_is_not_off", async () => {
  const backend = connect();
  const card = await load().mount("maro-maintenance-card", backend.hass);
  backend.set(card, { "switch.plug": { state: "unavailable", attributes: {} } });
  const button = $(card, "#btn-plug");
  assert.match(text(button), /Plug unavailable/);
  assert.equal(button.getAttribute("aria-disabled"), "true");
  button.click();
  assert.equal(backend.services.length, 0);
});

check("cockpit_shows_failed_plug_action", async () => {
  const backend = connect();
  const card = await load().mount("maro-maintenance-card", backend.hass);
  backend.service = async () => { throw new Error("Plug offline"); };
  $(card, "#btn-plug").click();
  await settle();
  assert.equal(text($(card, '#plug [role="alert"]')), "Plug offline");
});

check("cockpit_disabled_controls_look_disabled", async () => {
  const backend = connect();
  backend.state = state({ local: { ...state().local, available: false } });
  const card = await load().mount("maro-maintenance-card", backend.hass);
  assert.equal($(card, "#btn-preheat").disabled, true);
  const css = card.shadowRoot.innerHTML;
  for (const selector of ["button.btn:disabled", "select.sel:disabled", 'button.btn[aria-disabled="true"]']) {
    const rule = css.slice(css.indexOf(selector));
    assert.ok(css.includes(selector), selector);
    assert.match(rule.slice(0, rule.indexOf("}")), /opacity: 0\.5/);
  }
});

// --- 10. statistics requests -----------------------------------------------

check("stats_refetch_only_for_new_data", async () => {
  const backend = connect();
  const card = await load().mount("maro-stats-card", backend.hass, { default_days: 7 });
  assert.equal(backend.count("shot_stats"), 1);
  for (let i = 0; i < 5; i++) await backend.update(card);
  assert.equal(backend.count("shot_stats"), 1, "machine status");
  backend.state.latest_shot = shot("s3");
  await backend.update(card);
  assert.equal(backend.count("shot_stats"), 2, "new shot");
  backend.state.today_date = "2026-12-29";
  await backend.update(card);
  assert.equal(backend.count("shot_stats"), 3, "new day");
  $(card, '[data-days="7"]').click();
  await settle();
  assert.equal(backend.count("shot_stats"), 4, "requested by the user");
  backend.state.entry_id = "two";
  card.setConfig({ default_days: 7, entry_id: "two" });
  await settle();
  assert.equal(backend.count("shot_stats"), 5, "another entry");
});

check("stats_retry_after_failure", async () => {
  let reply = lost;
  const backend = connect({ shot_stats: (msg) => reply(msg) });
  const card = await load().mount("maro-stats-card", backend.hass, { default_days: 7 });
  // The 30-day data from the state fills in, labelled as what it is.
  assert.equal($(card, ".btn.active").dataset.days, "30");
  reply = async () => ({ stats: { daily: [] }, end_date: "2026-12-28" });
  await backend.update(card);
  assert.equal(backend.count("shot_stats"), 2);
  assert.equal($(card, ".btn.active").dataset.days, "7");
  await backend.update(card);
  assert.equal(backend.count("shot_stats"), 2);
});

check("stats_do_not_repeat_running_request", async () => {
  let answer;
  const backend = connect({ shot_stats: () => new Promise((resolve) => { answer = resolve; }) });
  const card = await load().mount("maro-stats-card", backend.hass, { default_days: 90 });
  await backend.update(card);
  await backend.update(card);
  assert.equal(backend.count("shot_stats"), 1);
  answer({ stats: { daily: [] }, end_date: "2026-12-28" });
  await settle();
  assert.equal($(card, ".btn.active").dataset.days, "90");
});

// --- 11. charts --------------------------------------------------------------

check("charts_follow_card_width", async () => {
  const env = load();
  for (const tag of ["maro-shot-card", "maro-stats-card"]) {
    env.observers.length = 0;
    page.width = 1000;
    const card = await env.mount(tag, connect().hass);
    env.draw();
    const { canvas } = $(card, "canvas");
    assert.equal(canvas.width, 1000);
    assert.equal(env.observers.length, 1, `${tag} does not observe its size`);
    const [observer] = env.observers;
    assert.ok(observer.targets.has(card));
    const { draws } = canvas;
    observer.callback();
    assert.equal(canvas.draws, draws, "an unchanged size must not draw");
    page.width = 320;
    observer.callback();
    observer.callback();
    assert.equal(canvas.width, 320);
    assert.equal(canvas.draws, draws + 1);
    card.disconnectedCallback();
    assert.equal(observer.targets.size, 0);
    card.connectedCallback();
    assert.ok(env.observers.at(-1).targets.has(card));
    assert.equal(env.observers.filter(({ targets }) => targets.size).length, 1);
  }
});

// --- 12. entries -------------------------------------------------------------

check("cockpit_error_stays_with_its_entry", async () => {
  const backend = connect();
  const card = await load().mount("maro-maintenance-card", backend.hass, { entry_id: "one" });
  let reject;
  backend.service = () => new Promise((_, fail) => { reject = fail; });
  $(card, "#btn-preheat").click();
  backend.state = state({ entry_id: "two" });
  card.setConfig({ entry_id: "two" });
  await settle();
  reject(new Error("one is offline"));
  await settle();
  assert.equal($(card, ".local-err"), null);
  // The new entry is not blocked by the old request.
  backend.service = async () => {};
  $(card, "#btn-sleep").click();
  await settle();
  assert.equal(backend.services.at(-1)[2].entry_id, "two");
});

check("cockpit_returns_after_failed_entry_change", async () => {
  let reply = async () => state();
  const backend = connect({ get_state: () => reply() });
  const card = await load().mount("maro-maintenance-card", backend.hass, { entry_id: "one" });
  reply = lost;
  card.setConfig({ entry_id: "two" });
  await settle();
  assert.equal($(card, "#btn-preheat"), null);
  reply = async () => state({ entry_id: "two" });
  await backend.update(card);
  assert.ok($(card, "#btn-preheat"));
});

// --- one state request per update -----------------------------------------------

const mountAll = (env, hass, ...tags) => Promise.all(tags.map((tag) => env.mount(tag, hass)));

check("cards_share_the_state_request_of_an_update", async () => {
  const backend = connect();
  const cards = await mountAll(load(), backend.hass,
    "maro-shot-card", "maro-stats-card", "maro-explore-card", "maro-profile-generator-card");
  assert.equal(backend.count("get_state"), 1);
  assert.ok(cards.every((card) => card._state?.entry_id === "one"));
  // The next update needs current data, again only once.
  backend.state = state({ total_shots_library: 46 });
  const status = { state: "idle", last_updated: "later" };
  const hass = { ...backend.hass, states: { ...backend.hass.states, "sensor.status": status } };
  for (const card of cards) card.hass = hass;
  await settle();
  assert.equal(backend.count("get_state"), 2);
  assert.ok(cards.every((card) => card._state.total_shots_library === 46));
});

check("cards_share_only_matching_state_requests", async () => {
  const backend = connect();
  const env = load();
  // Only the cockpit asks for the morning plan. Cards for other machines ask on their own.
  await Promise.all([
    env.mount("maro-shot-card", backend.hass), env.mount("maro-maintenance-card", backend.hass),
    env.mount("maro-stats-card", backend.hass, { entry_id: "two" }),
  ]);
  const asked = backend.calls.filter((call) => call.type === "get_state");
  assert.deepEqual(asked.map((call) => [call.entry_id, call.include_morning]),
    [[undefined, undefined], [undefined, true], ["two", undefined]]);
});

check("cards_do_not_change_shared_state", async () => {
  const backend = connect();
  const shared = state({ morning: plan() });
  const before = JSON.stringify(shared);
  backend.hass.callWS = async (msg) => (msg.type.endsWith("/get_state") ? shared : plan());
  const [first, second] = await mountAll(load(), backend.hass,
    "maro-maintenance-card", "maro-maintenance-card", "maro-shot-card", "maro-explore-card");
  assert.notEqual(first._state, second._state);
  first._state.morning = plan({ revision: "r2" });
  assert.equal(second._state.morning.revision, "r1");
  assert.equal(JSON.stringify(shared), before);
});

check("explicit_refresh_does_not_reuse_an_older_request", async () => {
  const waiting = [];
  const backend = connect({ get_state: () => new Promise((resolve) => waiting.push(resolve)) });
  const card = await load().mount("maro-shot-card", backend.hass);
  const refresh = card._fetchBootstrap();
  await settle();
  assert.equal(waiting.length, 2);
  waiting[1](state({ total_shots_library: 46 }));
  await refresh;
  waiting[0](state());
  await settle();
  assert.equal(card._state.total_shots_library, 46);
});

check("failed_shared_request_is_reported_and_not_kept", async () => {
  let reply = lost;
  const backend = connect({ get_state: () => reply() });
  const cards = await mountAll(load(), backend.hass, "maro-shot-card", "maro-stats-card");
  assert.equal(backend.count("get_state"), 1);
  for (const card of cards) assert.match(card.shadowRoot.innerHTML, /Connection lost/);
  reply = async () => state();
  await cards[0]._fetchBootstrap(true);
  assert.equal(backend.count("get_state"), 2);
  assert.equal(cards[0]._state.entry_id, "one");
});

// --- 13. dates and ranges ------------------------------------------------------

check("stats_dates_follow_locale", async () => {
  // The axis labels every fourth day, the last one is yesterday.
  const cases = [
    ["en", {}, "12/27", "30 days"],
    ["en-GB", {}, "27/12", "30 days"],
    ["de", {}, "27.12.", "30 Tage"],
    ["en-GB", { language: "de" }, "27.12.", "30 Tage"],
    ["en-GB", { language: "en" }, "27/12", "30 days"],
    ["fr", {}, "27/12", "30 days"],
  ];
  for (const [language, config, date, range] of cases) {
    const env = load();
    const card = await env.mount("maro-stats-card", connect({}, { locale: { language } }).hass, config);
    env.draw();
    const { labels } = $(card, "canvas").canvas;
    assert.ok(labels.includes(date), `${language}: ${labels}`);
    assert.equal(text($(card, '[data-days="30"]')), range);
    assert.ok(text($(card, ".title")).endsWith(`(${range})`));
  }
});

check("stats_last_date_stays_inside_chart", async () => {
  page.width = 300;
  const env = load();
  const backend = connect({}, { language: "de" });
  const card = await env.mount("maro-stats-card", backend.hass, { default_days: 90 });
  env.draw();
  const { labels, right } = $(card, "canvas").canvas;
  assert.equal(labels.at(-1), "28.12.");
  assert.ok(right <= page.width, `reaches ${right} of ${page.width}`);
});

check("morning_dates_follow_locale", async () => {
  const first = (panel) => $(panel.card, "#week button").title;
  assert.match(first(await openMorning()), /Mon, Dec 28/);
  assert.match(first(await openMorning({ locale: { language: "en-GB" } })), /Mon,? 28 Dec/);
  // Names must match the English labels.
  assert.match(first(await openMorning({ locale: { language: "fr" } })), /Mon, Dec 28/);
});

// -------------------------------------------------------------------------------

(async () => {
  const results = {};
  let unhandled = null;
  process.on("unhandledRejection", (err) => { unhandled ??= err; });
  for (const [name, run] of checks) {
    page.body.replaceChildren();
    page.active = unhandled = null;
    page.width = 1000;
    try {
      await run();
      await settle();
      if (unhandled) throw unhandled;
      results[name] = null;
    } catch (err) {
      results[name] = String(err?.stack || err);
    }
  }
  console.log(JSON.stringify(results));
})();
