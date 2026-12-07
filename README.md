# MARO Model 1 for Home Assistant

[![Open your Home Assistant instance and open a repository inside the Home Assistant Community Store.](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=ressl&repository=maro-model-1&category=integration)
[![HACS Custom](https://img.shields.io/badge/HACS-Custom-41BDF5.svg)](https://hacs.xyz/)
[![Home Assistant](https://img.shields.io/badge/Home%20Assistant-2024.12%2B-18BCF2.svg)](https://www.home-assistant.io/)
[![Validate](https://github.com/ressl/maro-model-1/actions/workflows/validate.yml/badge.svg)](https://github.com/ressl/maro-model-1/actions/workflows/validate.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-purple.svg)](LICENSE)

Full-featured **Home Assistant Custom Integration**, **4 zero-dependency Custom Lovelace Cards**, **Barista Dashboards**, and **Automation Blueprints** for the **MARO Model 1** espresso machine — **Local-First via Firmware 2.2+ Local REST API**, with optional **[MARO Home](https://home.maro.coffee) Cloud** integration for shot curves, extraction analytics, maintenance counters, and Energy/Water dashboards.

> **Community Project:** This is an unofficial community integration and is **not affiliated with, endorsed by, or supported by MARO Coffee Engineering GmbH**. Please do not contact MARO support for issues with this integration.

---

## Features

### 1. Local-First REST API (Firmware 2.2+, 100 % Local — No Cloud Required)
Connects directly to your MARO Model 1 over LAN HTTPS (port 443, TLS 1.3, Bearer API token from *Settings → System → API Token*):
- **Live Machine Status (`sensor.maro_model_1_machine_status`)**: Polls locally every **10 seconds** (configurable 2–300 s) across all 17 machine states (`sleeping`, `starting`, `idle`, `circulating`, `brewing`, `cleaning`, `hotwater`, `steaming`, `cooling`, `flushing`, `water_empty`, `water_full`, `preheating`, `preheated`, `panic`, `shutting_down`, `service`).
- **Remote Wake/Preheat & Sleep Control**:
  - `switch.maro_model_1_power` — Turn ON to wake & preheat (`POST /api/action {"action": "preheat"}`), turn OFF to put to sleep & switch off display (`{"action": "sleep"}`).
  - `button.maro_model_1_preheat` & `button.maro_model_1_sleep` — Explicit automation/dashboard buttons.
- **Active Brew Profile Inspection & Switching**:
  - `select.maro_model_1_active_brew_profile` — Lists every diary profile on your machine (`Roaster · Coffee — Profile (Mode)`) and switches the active recipe & UI mode directly via `POST /api/profiles`.
  - Dedicated sensors for `active_profile`, `active_coffee`, `active_roaster`, and `active_mode` (`explorer` / `expert` / `extreme`).
- **Live Alert & Activity Binary Sensors**:
  - `binary_sensor.maro_model_1_water_tank_empty`, `binary_sensor.maro_model_1_machine_fault`, `binary_sensor.maro_model_1_brewing`, and `binary_sensor.maro_model_1_ready`.
- **Events & Local Services**:
  - Fires **`maro_model_1_status_changed`** on every machine state transition (`old_status`, `new_status`, `active_profile_id`, `host`).
  - Services: `maro_model_1.preheat`, `maro_model_1.sleep`, `maro_model_1.select_profile`, `maro_model_1.get_local_profiles`.

### 2. Optional MARO Home Cloud & Hybrid Synergy
MARO's Firmware 2.2 local API focuses on live machine status, preheat/sleep, and profile switching — shot curves, lifetime stats, and analytics live in MARO Home Cloud. You can run **Local-only**, **Cloud-only**, or **Hybrid (Local + Cloud)**:
- **Instant Post-Brew Cloud Sync (Hybrid)**: When the local API detects `brewing` finishing, the integration automatically schedules a lightweight cloud shot check (+8 s / +22 s) so your new 10 Hz curve, grind feedback, and `maro_model_1_new_shot` event arrive seconds after the shot finishes.
- **Sleep-Aware Cloud Throttling (Hybrid)**: While the local API reports `sleeping` (or a linked Smart Plug is OFF), cloud background polling drops to an hourly heartbeat.
- **Independent Availability**: If the machine is powered off at a smart plug, only local entities become unavailable — your cloud shot history, 30-day stats, and Energy/Water sensors stay online.
- **Machine Lifetime, Maintenance & Energy Dashboard Sensors**:
  - Total shots, shots since backflush, shots since descale (with configurable `number` thresholds & `problem` binary sensors).
  - Total water (`L`), water since descale (`L`) — **natively compatible with Home Assistant's Water/Energy Dashboard**.
  - Total energy (`kWh`) — **natively compatible with Home Assistant's Energy Dashboard**.
  - Total on-time (`h`), firmware version, and an **`update.firmware`** entity tracking MARO's changelog release notes.
- **Latest Shot & Local Extraction Analytics (10 Hz)**:
  - Roaster, coffee, profile, UI mode, dose, yield, brew ratio & style (`Ristretto` / `Normale` / `Lungo` / `Allongé`), duration, brew temp, grind size, grind feedback (`coarser` → `perfect` → `finer`), peak pressure, peak flow, first drip time, average puck resistance, profile adherence, and **channeling score & detection**.
  - Fires **`maro_model_1_new_shot`** on every newly synced shot.
- **Safe by Default (Cloud Read-Only)**: Destructive cloud actions are never exposed; non-destructive cloud writes (`share_shot`, `mark_as_recipe`, `create_coffee`, `change_display_name`) remain opt-in and **HA Admin only**.

---

## Bundled Lovelace Custom Cards & Dashboards

The integration automatically serves and registers **`/maro_model_1/maro-model-1-cards.js`** — **no extra HACS frontend cards required**:

| Card | Mode | Description |
| :--- | :--- | :--- |
| `custom:maro-maintenance-card` | Local / Hybrid / Cloud | **Machine Cockpit** with live color-coded status badge, **Preheat & Sleep buttons**, **Active Brew Profile dropdown**, SVG Backflush & Descale progress rings, firmware badge, lifetime water/energy/on-time KPIs, and optional Smart Plug control. |
| `custom:maro-shot-card` | Hybrid / Cloud | Interactive **10 Hz canvas shot graph** (pressure, flow, targets, Bluetooth/virtual scale, puck resistance, stage shading), shot-vs-shot comparison, animated playback, 5-zone grind feedback bar, channeling badge, offline SVG QR sharing, and stage breakdown. |
| `custom:maro-stats-card` | Hybrid / Cloud | Selectable **7 / 30 / 90-day** daily bar chart + expandable Top Roasters, Top Coffees, and Top Profiles leaderboards. |
| `custom:maro-explore-card` | Hybrid / Cloud | 3-tab explorer for your Shot Library, Community & Curated Profile Search (with scannable QR codes), and Coffees & Roasters. |

Ready-to-import dashboard YAMLs are included in [`dashboards/`](dashboards/):
- [`dashboards/maro_model_1_local_dashboard.yaml`](dashboards/maro_model_1_local_dashboard.yaml) — **100 % Local Firmware 2.2+ Cockpit Dashboard** (no cloud needed)
- [`dashboards/maro_model_1_dashboard.yaml`](dashboards/maro_model_1_dashboard.yaml) — 3-view Hybrid Home Assistant Sections Dashboard (Desktop & Tablet)
- [`dashboards/maro_model_1_mobile.yaml`](dashboards/maro_model_1_mobile.yaml) — Compact Mobile / Wall-Tablet View
- [`dashboards/maro_model_1_with_mahlkoenig_dashboard.yaml`](dashboards/maro_model_1_with_mahlkoenig_dashboard.yaml) — 4-view Combined Espresso Bar Dashboard pairing MARO Model 1 with [Mahlkönig E64 WS](https://github.com/ressl/mahlkoenig-e64-ws)

---

## Automation Blueprints

Included in [`blueprints/automation/maro_model_1/`](blueprints/automation/maro_model_1/):
- **`local_machine_alerts.yaml`** *(100 % local)* — Push notifications when preheated (`preheated`), water tank is empty (`water_empty`), or a fault (`panic`) occurs.
- **`barista_coach_notification.yaml`** *(Cloud/Hybrid)* — Post-shot push notification with dose/yield/ratio, grind adjustment tip, and channeling alert.
- **`maintenance_reminder.yaml`** *(Cloud/Hybrid)* — Daily reminder when Backflush or Descale hits your configured shot interval.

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

## Setup & Upgrading from v1.x

### New Installation (Local-First)
1. On your MARO Model 1 (Firmware 2.2+), open **Settings → System → API Token** to see your IP address / hostname and API token.
2. In Home Assistant, go to **Settings → Devices & Services → Add Integration → MARO Model 1**.
3. Choose **Local API — Firmware 2.2+ (Recommended)**, enter your machine's IP/hostname and API token (leave SSL verification off for MARO's self-signed `MARO Root CA` certificate).
4. *(Optional)* Enable **"Also connect MARO Home Cloud"** to link shot curves, maintenance counters, and Energy/Water dashboards in the same entry.

### Upgrading an Existing v1.x Cloud Entry to Hybrid (or Switching Modes)
1. Go to **Settings → Devices & Services → MARO Model 1 → ⋮ → Reconfigure**.
2. Select **Configure / Update Local REST API (Host & API Token)** and enter your Firmware 2.2+ IP/hostname and API token.
3. All existing Cloud entities & Recorder history remain untouched, and all local status, preheat/sleep, and profile entities are added directly to the same **MARO Model 1** device!
4. You can also connect/disconnect MARO Home Cloud or Local API at any time via **Reconfigure**.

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
