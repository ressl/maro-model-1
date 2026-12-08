# MARO Model 1 for Home Assistant
<!-- ressl-badges -->
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
![Python](https://img.shields.io/badge/Python-3776AB)

[![Open your Home Assistant instance and open a repository inside the Home Assistant Community Store.](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=ressl&repository=maro-model-1&category=integration)
[![GitHub Release](https://badgen.net/github/tag/ressl/maro-model-1?color=90218A&label=release)](https://github.com/ressl/maro-model-1/releases)
[![HACS Custom](https://badgen.net/badge/HACS/Custom/41BDF5)](https://hacs.xyz/)
[![Home Assistant](https://badgen.net/badge/Home%20Assistant/2024.12%2B/18BCF2)](https://www.home-assistant.io/)
[![Validate](https://github.com/ressl/maro-model-1/actions/workflows/validate.yml/badge.svg)](https://github.com/ressl/maro-model-1/actions/workflows/validate.yml)
[![License: MIT](https://badgen.net/badge/License/MIT/purple)](LICENSE)
[![Buy Me a Coffee](https://img.shields.io/badge/Buy%20Me%20a%20Coffee-support-ffdd00?logo=buy-me-a-coffee&logoColor=black)](https://buymeacoffee.com/ressl)

Full-featured **Home Assistant Custom Integration**, **5 zero-dependency Lovelace Custom Cards with visual UI editors**, **Barista Dashboards**, and **Automation Blueprints** for the **MARO Model 1** espresso machine.

Built **Local-First** for MARO **Firmware 2.2+** with **TLS 1.3 certificate pinning**, **automatic DHCP LAN discovery**, **graceful offline handling**, and **optional [MARO Home](https://home.maro.coffee) Cloud** integration for 10 Hz shot curves, extraction analytics, lifetime maintenance counters, and Home Assistant Energy & Water dashboards.

![MARO Model 1 Hybrid Barista Cockpit and 10 Hz Shotviewer](docs/images/cockpit-and-shotviewer.png)

> **Community Project:** Created and maintained by **Robert Ressl** ([ressl.ch](https://ressl.ch)). This is an unofficial community integration and is **not affiliated with, endorsed by, or supported by MARO Coffee Engineering GmbH**. Please do not contact MARO support for issues with this integration.

---

## Choose Your Mode

| Capability | Local-Only (Firmware 2.2+) | Hybrid: Local + Cloud *(Best)* | Cloud-Only |
| :--- | :---: | :---: | :---: |
| **Zero Cloud / 100 % LAN** | ✅ | Local controls + Cloud stats | ❌ |
| **DHCP Auto-Discovery (`mm1-*`) & TLS 1.3 Pinning** | ✅ | ✅ | ❌ |
| **Live Machine Status (18 states incl. `offline`) & Adaptive Polling** | ✅ (2 s active / 10 s idle / 30 s sleep) | ✅ (2 s active / 10 s idle / 30 s sleep) | ❌ |
| **Remote Preheat / Sleep, Auto-Sleep & Power Switch** | ✅ | ✅ | ❌ |
| **Local Brew Events (`brew_started` / `brew_completed`), Duration & Shot Counter** | ✅ | ✅ | ❌ |
| **Flat + Cascading Profile Browser (`Roaster → Coffee → Profile`)** | ✅ | ✅ | ❌ |
| **Water Tank Empty / Machine Fault / Brewing / Ready Alerts** | ✅ | ✅ | ❌ |
| **Instant Post-Brew Cloud Sync & Sleep-Aware Throttling** | — | ✅ | ❌ |
| **Smart Morning Preheat Blueprint & Typical First Shot Time** | ✅ (fixed schedule) | ✅ (auto-learned) | Sensor only |
| **10 Hz Extraction Curves, Channeling & Grind Feedback** | — | ✅ | ✅ |
| **Backflush / Descale Rings, HA Energy & Water Dashboards** | — | ✅ | ✅ |
| **30-Day Rankings, Shot Library & Community QR Explorer** | — | ✅ | ✅ |

---

## Highlights

### 1. Local-First REST API (Firmware 2.2+, 100 % LAN)

![MARO Model 1 100% Local Firmware 2.2 Cockpit and Cascading Profile Browser](docs/images/local-cockpit.png)

- **Automatic LAN Discovery (DHCP):** MARO Model 1 machines advertising `mm1-*` hostnames are discovered automatically in Home Assistant (*Settings → Devices & Services*) and tracked by MAC address across DHCP IP changes in both Local-only and Hybrid modes.
- **Strict TLS 1.3 Certificate Pinning, Fixable Repairs & TOFU:** Automatically verifies MARO's Firmware 2.2 leaf certificate (`DNS:maro-api`) over TLS 1.3 and auto-migrates existing v2.0.x installs on startup or reconnect before ever sending credentials (note: MARO ships a shared leaf certificate across Firmware 2.2 units, so pinning prevents unverified `ssl=False` and rejects non-MARO proxies/endpoints rather than distinguishing individual units). If a future firmware rotates the certificate, Home Assistant keeps polling safely in `offline` mode without transmitting your API token, raises a **one-click Fixable Repair** with inline TOFU SHA-256 fingerprint inspection (`repairs.py`), and checks daily for expiring/expired certificates.
- **Adaptive Local Polling & Glitch Resilience:** Automatically polls every **2 s** while `brewing`, `preheating`, `steaming`, `flushing`, `cleaning`, or `starting`, your configured base interval (default **10 s**) while `idle` / `preheated`, and **30 s** while `sleeping` / `offline` (configurable in Options). Tolerates up to 3 consecutive transient connection errors before transitioning cleanly to **`offline`** (preventing Recorder/Logbook flapping on Wi-Fi hiccups), and starts cleanly even when the machine is powered off or the cloud is temporarily unreachable in Hybrid mode.
- **Remote Preheat, Sleep, Auto-Sleep & Live Status:**
  - `sensor.maro_model_1_machine_status` across all 18 states (`sleeping`, `starting`, `idle`, `circulating`, `brewing`, `cleaning`, `hotwater`, `steaming`, `cooling`, `flushing`, `water_empty`, `water_full`, `preheating`, `preheated`, `panic`, `shutting_down`, `service`, `offline`) with native `icons.json` state icons.
  - `switch.maro_model_1_power`, `button.maro_model_1_preheat`, `button.maro_model_1_sleep`, and configurable **`number.maro_model_1_auto_sleep_minutes`** (0–240 min; automatically sends the machine to sleep after idle/preheated timeout).
  - Live alert binary sensors: `water_tank_empty`, `machine_fault`, `brewing`, and `ready`.
- **Local Brew Telemetry & Native `event` Entity (100 % LAN):**
  - **`event.maro_model_1_brew`** fires native `brew_started` and `brew_completed` events with active profile/coffee/roaster/mode and measured duration for instant local automations (e.g. cup-warmer, music, kitchen light, smart plug).
  - **`sensor.maro_model_1_last_brew_duration`** estimates the last local brew duration in seconds (± local polling interval), and **`sensor.maro_model_1_local_shots_total`** provides a persistent `TOTAL_INCREASING` local shot counter across Home Assistant restarts without needing the cloud.
- **Two Ways to Switch Brew Profiles:**
  - **Direct Dropdown (`select.maro_model_1_active_brew_profile`):** Full diary list (`Roaster · Coffee — Profile (Mode)`) ideal for quick picks and automations.
  - **3-Step Cascading Profile Browser (`Roaster` → `Coffee` → `Brew Profile`):** Filter large diaries locally with zero machine API calls; only choosing the final brew profile sends `POST /api/profiles`. Automatically re-syncs when changed on the machine's touchscreen and refreshes on HTTP 404.
- **Events & Local Services:** Fires `maro_model_1_status_changed` on every state transition and exposes `maro_model_1.preheat`, `maro_model_1.sleep`, `maro_model_1.select_profile`, and `maro_model_1.get_local_profiles`.

---

### 2. Optional MARO Home Cloud & Hybrid Synergy

- **Instant Post-Brew Sync (Hybrid):** When the local API detects `brewing` finishing, the integration automatically schedules a lightweight cloud check (+8 s / +22 s) so your new 10 Hz curve, grind feedback, and `maro_model_1_new_shot` event arrive seconds after extraction.
- **Sleep-Aware Throttling & Independent Availability:** Drops cloud background polling to an hourly heartbeat while the machine is confirmed `sleeping` / `shutting_down` or its linked Smart Plug is OFF (without stalling cloud polling if the local IP becomes unreachable), while keeping cloud history, Energy/Water sensors, and 30-day stats online.
- **Home Assistant Energy & Water Dashboards:** Native `TOTAL_INCREASING` sensors for total energy (`kWh`) and water usage (`L`), plus lifetime shot counts, on-time, steam time, configurable Backflush/Descale thresholds, and a `update.maro_model_1_firmware` changelog entity.
- **10 Hz Local Extraction Analytics:** Computes brew ratio & style (`Ristretto` / `Normale` / `Lungo` / `Allongé`), peak pressure, peak flow, first drip time, average puck resistance, profile adherence, 5-zone grind feedback, and **channeling score & detection** entirely locally in Python without bloating the HA Recorder database.
- **Safe by Default:** Destructive cloud actions are never exposed; non-destructive writes (`share_shot`, `mark_as_recipe`, `create_coffee`, `change_display_name`) require explicit opt-in and **HA Admin** privileges.

---

### 3. Bundled Lovelace Custom Cards (Visual UI Editors, Zero Dependencies)

The integration automatically serves and registers **`/maro_model_1/maro-model-1-cards.js`** — **no extra HACS frontend repositories required**. Every card ships with a **visual Home Assistant `<ha-form>` config editor** and live card preview in the dashboard picker (no YAML needed).

| Card | Mode | Highlights |
| :--- | :--- | :--- |
| `custom:maro-maintenance-card` | Local / Hybrid / Cloud | **Machine Cockpit:** live status badge, Preheat/Sleep controls, Active Brew Profile selector, Smart Plug power toggle & live wattage, SVG Backflush & Descale progress rings, firmware badge, and lifetime water/energy/on-time KPIs. |
| `custom:maro-shot-card` | Hybrid / Cloud | **10 Hz Interactive Shotviewer:** pressure, flow, targets, Bluetooth/virtual scale, puck resistance, stage shading, shot-vs-shot comparison, animated replay, 5-zone grind feedback bar, channeling badge, stage breakdown, and offline SVG QR sharing. |
| `custom:maro-stats-card` | Hybrid / Cloud | **Analytics & Leaderboards:** selectable 7 / 30 / 90-day daily consumption bar chart + expandable Top Roasters, Top Coffees, and Top Profiles rankings. |
| `custom:maro-explore-card` | Hybrid / Cloud | **Library & Explorer:** 3-tab explorer for your Shot Library, Community & Curated Profile Search (with scannable offline QR codes), and Coffees & Roasters catalog. |
| `custom:maro-profile-generator-card` | Local / Hybrid / Cloud *(Core 100 % Offline)* | **MARO Profile Studio:** Rule-based 4-stage Extreme & Expert profile generator (MIT-adapted from [`ElFerminador/maro-profile-generator`](https://github.com/ElFerminador/maro-profile-generator); see [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md)) with 5 archetypes (*Rule Engine, Blooming, Turbo 6 bar, Lever, Slayer*), processing rules (*Washed, Natural, Honey, Anaerobic, Decaf*), headroom-filling & puck-erosion SVG simulation with hover crosshair, per-stage live fine-tuning, entry checklist, local saved recipes, Text & Discourse Forum Markdown export, plus optional Hybrid/Cloud Last-Shot *Actual vs. Target* overlay and Dial-In Coach with Mahlkönig E64 WS grinder µm guidance. |

![MARO Model 1 30-Day Statistics and Bean Rankings](docs/images/analytics-stats.png)

![MARO Model 1 Shot Library and Community Profile Explorer with QR Codes](docs/images/library-explorer.png)

---

## Ready-to-Import Dashboards & Automation Blueprints

### Dashboards ([`dashboards/`](dashboards/))
- [`dashboards/maro_model_1_local_dashboard.yaml`](dashboards/maro_model_1_local_dashboard.yaml) — **100 % Local Firmware 2.2+ Cockpit** (includes the 3-step Cascading Profile Browser & Profile Generator)
- [`dashboards/maro_model_1_dashboard.yaml`](dashboards/maro_model_1_dashboard.yaml) — 4-view Hybrid Home Assistant Sections Dashboard (Desktop & Tablet, incl. Profile Generator)
- [`dashboards/maro_model_1_mobile.yaml`](dashboards/maro_model_1_mobile.yaml) — Compact Mobile / Wall-Tablet Dashboard
- [`dashboards/maro_model_1_with_mahlkoenig_dashboard.yaml`](dashboards/maro_model_1_with_mahlkoenig_dashboard.yaml) — 5-view Combined Espresso Bar Dashboard pairing MARO Model 1 with [Mahlkönig E64 WS](https://github.com/ressl/mahlkoenig-e64-ws) *(incl. Profile Generator; note: automatic MARO -> E64 WS Grind-by-Sync requires **Hybrid mode** on MARO because MARO's local Firmware 2.2 API does not expose shot weight `yield_g`; the E64 WS side itself runs 100 % locally).*

### Automation Blueprints ([`blueprints/automation/maro_model_1/`](blueprints/automation/maro_model_1/))
- **`local_machine_alerts.yaml`** *(100 % local)* — Push notifications when preheated (`preheated`), water tank is empty (`water_empty`), or a fault (`panic`) occurs.
- **`smart_morning_preheat.yaml`** *(Hybrid / Local)* — Automatically wakes & preheats your MARO Model 1 before your typical morning espresso time (`sensor.maro_model_1_typical_first_shot`, or a custom schedule), with optional presence & weekday gating.
- **`barista_coach_notification.yaml`** *(Cloud/Hybrid)* — Post-shot notification with dose/yield/ratio, grind adjustment tip, and channeling alert.
- **`maintenance_reminder.yaml`** *(Cloud/Hybrid)* — Daily reminder when Backflush or Descale reaches your configured shot threshold.

---

## Installation

### Option 1: HACS (Recommended)
1. Click the **Open in HACS** badge at the top of this page (or open **HACS → Integrations → ⋮ → Custom repositories** and add `https://github.com/ressl/maro-model-1` as **Integration**).
2. Download **MARO Model 1** and **restart Home Assistant**.

### Option 2: Manual Installation
1. Copy `custom_components/maro_model_1` into `<HA_CONFIG>/custom_components/maro_model_1`.
2. Restart Home Assistant.

---

## Setup & Upgrading

### New Installation (Local-First)
1. On your MARO Model 1 (Firmware 2.2+), open **Settings → System → API Token** to view your IP address and API token.
2. In Home Assistant, either click **Configure** on the automatically discovered **MARO Model 1** DHCP card, or go to **Settings → Devices & Services → Add Integration → MARO Model 1**.
3. Choose **Local API — Firmware 2.2+ (Recommended)**, enter your IPv4 address (assigning a static DHCP lease in your router is recommended over `.local` mDNS for best long-term LAN stability) and API token. TLS 1.3 certificate pinning is handled automatically.
4. *(Optional)* Toggle **"Also connect MARO Home Cloud"** to unlock 10 Hz shot curves, extraction analytics, maintenance counters, and Energy/Water dashboards in the same device.

### Reconfiguring & Upgrading Existing Entries
- Open **Settings → Devices & Services → MARO Model 1 → ⋮ → Reconfigure** to:
  - Upgrade a v1.x Cloud entry to **Hybrid** (all existing Recorder history stays intact on one unified **MARO Model 1** device).
  - Update the machine's IP/hostname (leave the API token field blank to keep your saved token) or trust a rotated TLS certificate.
  - Connect or disconnect MARO Home Cloud or Local API at any time.
- Open **⋮ → Download diagnostics** on the integration page to export a **secret-redacted** JSON snapshot (host, MAC, tokens, passwords, email, display name, account sub, machine IDs, and shot IDs are automatically stripped) when reporting issues.

---

<details>
<summary><strong>Entity, Service & Event Reference</strong></summary>

### Local REST API Entities (Firmware 2.2+)
- **Sensors:** `machine_status` (18 states incl. `offline`), `active_profile`, `active_coffee`, `active_roaster`, `active_mode`, `last_brew_duration`, `local_shots_total`
- **Event:** `event.brew` (`brew_started`, `brew_completed`)
- **Binary Sensors:** `water_tank_empty`, `machine_fault`, `brewing`, `ready`
- **Switch & Number:** `machine_power` (`turn_on` = preheat, `turn_off` = sleep), `number.auto_sleep_minutes` (0–240 min)
- **Buttons:** `preheat`, `sleep`, `force_refresh`
- **Selects:** `active_brew_profile` (flat list), `profile_roaster`, `profile_coffee`, `profile_name` (3-step cascading browser)

### Optional MARO Home Cloud Entities
- **Machine & Energy/Water Sensors:** `shots_total`, `shots_since_backflush`, `shots_since_descale`, `water_used_total` (`L`), `water_used_since_descale` (`L`), `shots_water_volume` (`L`), `hotwater_volume` (`L`), `energy_used_total` (`kWh`), `on_time_total` (`h`), `steam_time_total` (`h`), `firmware_version`
- **Latest Shot & Analytics Sensors:** `last_shot`, `last_shot_roaster`, `last_shot_coffee`, `last_shot_profile`, `last_shot_timestamp`, `last_shot_dose`, `last_shot_yield`, `last_shot_ratio`, `last_shot_ratio_category`, `last_shot_duration`, `last_shot_brew_temp`, `last_shot_grind_size`, `last_shot_grind_feedback`, `last_shot_ui_mode`, `last_shot_peak_pressure`, `last_shot_peak_flow`, `last_shot_flow_category`, `last_shot_first_drip`, `last_shot_puck_resistance`, `last_shot_channeling_score`, `last_shot_channeling_level`, `last_shot_target_match`, `last_shot_share_url`
- **Usage & Community Sensors:** `shots_today`, `coffee_dose_today`, `espresso_yield_today`, `shots_30d`, `coffee_dose_30d`, `espresso_yield_30d`, `favorite_roaster_30d`, `favorite_coffee_30d`, `favorite_profile_30d`, `typical_first_shot`, `shots_library_total`, `latest_video`, `latest_changelog`
- **Binary Sensors:** `backflush_due`, `descale_due`, `last_shot_channeling`, `last_shot_shared`, `last_shot_recipe`
- **Controls & Update:** `update.firmware`, `number.backflush_interval`, `number.descale_interval`, `select.inspected_shot`, `button.full_sync`, `button.refresh_claims` (+ admin opt-in `switch.share_latest_shot`, `switch.mark_latest_shot_recipe`, `text.display_name`)

### Services & Events
- **Local Services:** `maro_model_1.preheat`, `maro_model_1.sleep`, `maro_model_1.select_profile`, `maro_model_1.get_local_profiles`
- **Cloud Services:** `get_shot_detail`, `list_shots`, `get_shot_stats`, `get_profile_template`, `search_profiles`, `search_coffees` (+ admin opt-in `share_shot`, `mark_as_recipe`, `create_coffee`, `change_display_name`)
- **Events:** `maro_model_1_status_changed` (local), `maro_model_1_new_shot` (cloud/hybrid)

</details>

---

## Development & Testing

```bash
uv sync --dev
uv run ruff check custom_components tests
uv run pytest tests/ -v --cov=custom_components/maro_model_1
node --check custom_components/maro_model_1/frontend/maro-model-1-cards.js
```

---

## Credits & Acknowledgments

- **Profile Generator Rule Engine (`custom:maro-profile-generator-card`):** Adapted under the MIT License from [ElFerminador/maro-profile-generator](https://github.com/ElFerminador/maro-profile-generator) (Copyright © 2026 ElFerminador and contributors — full license text in [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md)), inspired by [Stéphane Ribes'](https://www.thepickychemist.com/) Decent Espresso Profile Generator.

## Author, Support & License

Created and maintained by **Robert Ressl** ([ressl.ch](https://ressl.ch) · [@ressl](https://github.com/ressl)).

[![Buy Me a Coffee](https://img.shields.io/badge/Buy%20Me%20a%20Coffee-support-ffdd00?logo=buy-me-a-coffee&logoColor=black)](https://buymeacoffee.com/ressl)

If this integration makes your daily espresso routine better, consider supporting development.

Licensed under the [MIT License](LICENSE).

## Disclaimer

This is an unofficial community integration and is not affiliated with, endorsed by, or supported by MARO Coffee Engineering GmbH.
