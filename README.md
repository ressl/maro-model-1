# MARO Model 1 for Home Assistant

[![Open your Home Assistant instance and open a repository inside the Home Assistant Community Store.](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=ressl&repository=maro-model-1&category=integration)
[![HACS Custom](https://img.shields.io/badge/HACS-Custom-41BDF5.svg)](https://hacs.xyz/)
[![Home Assistant](https://img.shields.io/badge/Home%20Assistant-2024.12%2B-18BCF2.svg)](https://www.home-assistant.io/)
[![Validate](https://github.com/ressl/maro-model-1/actions/workflows/validate.yml/badge.svg)](https://github.com/ressl/maro-model-1/actions/workflows/validate.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-purple.svg)](LICENSE)

Full-featured **Home Assistant Custom Integration**, **4 zero-dependency Custom Lovelace Cards**, **Barista Dashboards**, and **Automation Blueprints** for the **MARO Model 1** espresso machine via [MARO Home](https://home.maro.coffee).

> **Community Project:** This is an unofficial community integration and is **not affiliated with, endorsed by, or supported by MARO Coffee Engineering GmbH**. Please do not contact MARO support for issues with this integration.

---

## Features

### Read-Only by Default, Admin-Guarded Optional Writes & Server-Friendly Sync
- **Safe by Default (Read-Only):** Destructive account/data operations (`delete_shot`, `register_machine`, `remove_machine`) are intentionally **not exposed** in Home Assistant — manage those directly in `home.maro.coffee`. Non-destructive write actions (`share_shot`, `mark_as_recipe`, `create_coffee`, `change_display_name` + Share/Recipe switches & Display Name text entity) are **disabled by default** and require both explicit opt-in in Options and **Home Assistant Admin** privileges.
- **Server-Friendly Two-Stage Polling:** Background checks default to **5 minutes** (min. 60 s) using a single lightweight metadata probe (`pageSize=1`) with HTTP `ETag` (`If-None-Match` / `304`) and `429 Retry-After` backoff support. Heavy 10 Hz shot curves (`/shots/latest`), recent lists, and `shotStat` are only downloaded when a new shot actually appears; when a linked **Smart Plug** is off, cloud polling drops to an hourly heartbeat.
- **Flexible OAuth 2.0 PKCE Authentication:** Choose **Manual Browser Login (PKCE)** (stores only OAuth tokens, no password saved — 24 h Entra SPA limit) or optionally **Email & Password** for automatic 24 h renewal *(note: Home Assistant stores integration config in plaintext `.storage/core.config_entries` — use encrypted HA backups if you opt into credential storage)*.
- **Machine Lifetime, Maintenance & Energy Dashboard Sensors**:
  - Total shots, shots since backflush, shots since descale (with configurable thresholds & `problem` binary sensors).
  - Total water (`L`), water since descale (`L`) — **natively compatible with Home Assistant's Water/Energy Dashboard**.
  - Total energy (`kWh`) — **natively compatible with Home Assistant's Energy Dashboard**.
  - Total on-time (`h`), firmware version, and a **`update.firmware`** entity tracking MARO's changelog release notes.
- **Latest Shot & Local Extraction Analytics (10 Hz)**:
  - Roaster, coffee, profile, UI mode (`Explorer` / `Expert` / `Extreme`), dose, yield, brew ratio & style (`Ristretto` / `Normale` / `Lungo` / `Allongé`), duration, brew temp, grind size, grind feedback (`coarser` → `perfect` → `finer`), peak pressure, peak flow, first drip time, average puck resistance, profile adherence, and **channeling score & detection**.
  - Fires a **`maro_model_1_new_shot`** Home Assistant event on every newly synced shot for instant automations.
- **Daily & 30-Day Statistics**:
  - Shots, coffee dose (`g`), espresso yield (`ml`) for today and the last 30 days, plus Top Roaster, Top Coffee, and Top Profile leaderboards.
- **Entities & Services**:
  - `number`: Persistent Backflush & Descale maintenance reminder thresholds.
  - `button`: Manual refresh (rate-limited), catalog/changelog refresh, refresh account claims.
  - `select`: Switch between your 20 most recent shots.
  - `switch` & `text` *(opt-in, HA Admin only)*: Share/Unshare latest shot, Mark/Unmark as recipe, update MARO display name.
  - **6 Read/Query Services** (`get_shot_detail`, `list_shots`, `get_shot_stats`, `get_profile_template`, `search_profiles`, `search_coffees`) + **4 Opt-In Admin Write Services** (`share_shot`, `mark_as_recipe`, `create_coffee`, `change_display_name`).

> **Note on Remote Control:** `home.maro.coffee` is MARO's cloud telemetry, shot library, statistics, and recipe platform — it does **not** provide remote machine power or brew-start endpoints. For optional power control and live wattage monitoring in the dashboard, configure any Home Assistant **Smart Plug** (`switch` + `power` sensor) in the integration's Options dialog.

---

## Bundled Lovelace Custom Cards & Dashboards

The integration automatically serves and registers **`/maro_model_1/maro-model-1-cards.js`** — **no extra HACS frontend cards required**:

| Card | Description |
| :--- | :--- |
| `custom:maro-shot-card` | Interactive **10 Hz canvas shot graph** (pressure, flow, targets, Bluetooth/virtual scale, puck resistance, stage shading), **shot-vs-shot comparison**, **animated shot playback**, 5-zone **grind feedback bar**, channeling badge, offline **SVG QR code sharing**, stage breakdown, and opt-in Admin Share / Recipe controls. |
| `custom:maro-stats-card` | Selectable **7 / 30 / 90-day** daily bar chart + expandable **Top Roasters**, **Top Coffees** (with total & average dose), and **Top Profiles** leaderboards. |
| `custom:maro-maintenance-card` | Machine cockpit with color-coded SVG **Backflush & Descale progress rings**, firmware status badge, lifetime water/energy/on-time KPIs, and optional **Smart Plug power toggle + live wattage**. |
| `custom:maro-explore-card` | 3-tab explorer for your **Shot Library** (click any shot to open in `maro-shot-card`), **Community & Curated Profile Search** (with scannable QR codes), and **Coffees & Roasters** (including an inline **Add Coffee** form). |

Ready-to-import dashboard YAMLs are included in [`dashboards/`](dashboards/):
- [`dashboards/maro_model_1_dashboard.yaml`](dashboards/maro_model_1_dashboard.yaml) — 3-view Home Assistant Sections Dashboard (Desktop & Tablet)
- [`dashboards/maro_model_1_mobile.yaml`](dashboards/maro_model_1_mobile.yaml) — Compact Mobile / Wall-Tablet View
- [`dashboards/maro_model_1_with_mahlkoenig_dashboard.yaml`](dashboards/maro_model_1_with_mahlkoenig_dashboard.yaml) — **4-view Combined Espresso Bar Dashboard** pairing MARO Model 1 with [Mahlkönig E64 WS](https://github.com/ressl/mahlkoenig-e64-ws) (including Closed-Loop Grind-by-Sync!)

---

## Automation Blueprints

Included in [`blueprints/automation/maro_model_1/`](blueprints/automation/maro_model_1/):
- **`barista_coach_notification.yaml`** — Sends a push notification after every shot with dose/yield/ratio, grind adjustment tip, and channeling alert.
- **`maintenance_reminder.yaml`** — Daily reminder when Backflush or Descale hits your configured shot interval.

---

## Installation

### Option 1: HACS (Recommended)
1. Open **HACS → Integrations → ⋮ → Custom repositories**.
2. Add this repository URL with category **Integration**.
3. Search for **MARO Model 1**, click **Download**, and **restart Home Assistant**.

### Option 2: Manual Installation
1. Copy `custom_components/maro_model_1` into `<HA_CONFIG>/custom_components/maro_model_1`.
2. Restart Home Assistant.

---

## Setup (Manual Browser PKCE or Optional Email & Password)

1. Go to **Settings → Devices & Services → Add Integration → MARO Model 1**.
2. Choose **Manual Browser Login (PKCE)** if you want **no password stored** in Home Assistant (sign in via browser and paste the `http://localhost:4200/?code=...` callback URL; Entra SPA tokens expire after 24 hours).
3. *(Optional)* Choose **Email & Password** if you want automatic background renewal past Microsoft Entra's 24-hour SPA refresh-token cap (`AADSTS700084`). Note that Home Assistant stores config entry data in plaintext in `.storage/core.config_entries` — use encrypted Home Assistant backups.
4. *(Optional)* Click **Configure** on the integration to adjust polling intervals, maintenance thresholds, link a Smart Plug switch & wattage sensor (also pauses frequent polling while the machine is off), or explicitly opt into **Admin Write Actions**.

---

## Development & Testing

```bash
uv sync --dev
uv run ruff check custom_components tests
uv run pytest tests/ -v --cov=custom_components/maro_model_1
node --check custom_components/maro_model_1/frontend/maro-model-1-cards.js
```

---

## Disclaimer

This is an unofficial community integration and is not affiliated with, endorsed by, or supported by MARO Coffee Engineering GmbH.
