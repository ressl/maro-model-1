# MARO Model 1 for Home Assistant

[![Open in HACS](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=ressl&repository=maro-model-1&category=integration)
[![GitHub Release](https://badgen.net/github/tag/ressl/maro-model-1?color=90218A&label=release)](https://github.com/ressl/maro-model-1/releases)
[![HACS Custom](https://badgen.net/badge/HACS/Custom/41BDF5)](https://hacs.xyz/)
[![Home Assistant](https://badgen.net/badge/Home%20Assistant/2024.12%2B/18BCF2)](https://www.home-assistant.io/)
[![Validate](https://github.com/ressl/maro-model-1/actions/workflows/validate.yml/badge.svg)](https://github.com/ressl/maro-model-1/actions/workflows/validate.yml)
[![License: MIT](https://badgen.net/badge/License/MIT/purple)](LICENSE)

Preheat your MARO Model 1, switch brew profiles and automate your morning routine from Home Assistant. Local control works over your LAN with firmware 2.2+. Connect [MARO Home](https://home.maro.coffee) for shot curves, extraction analysis, maintenance reminders and energy and water totals.

[Installation](#installation) · [Upgrading](#upgrading) · [Dashboard cards](#dashboard-cards) · [Blueprints](#automation-blueprints) · [Services and events](#services-and-events)

[Agent guide](https://github.com/ressl/maro-model-1/blob/main/AGENTS.md) · [Documentation index](https://ressl.github.io/maro-model-1/llms.txt)

**Versioned** · [Changelog](CHANGELOG.md) · [Releases](https://github.com/ressl/maro-model-1/releases) · [Checks](https://github.com/ressl/maro-model-1/actions/workflows/project.yml)

**Which mode should I choose?** Start with local control for preheating and
brew events on the LAN. Choose hybrid if you also want shot history and
curves. The [mode table](#choose-your-mode) compares those options with cloud-only access.

![MARO Model 1 cockpit and shot viewer with pressure and flow curves](docs/images/cockpit-and-shotviewer.png)

## Explore a shot without starting a brew

Use the [local cockpit](docs/images/local-cockpit.png) to identify the selected profile. In the [shot viewer](docs/images/cockpit-and-shotviewer.png), compare pressure and flow across the same extraction. Shot history requires the corresponding data source.

## Choose your mode

| Feature | Local only | Hybrid | Cloud only |
| --- | :---: | :---: | :---: |
| LAN control, status, alerts and brew events | ✓ | ✓ | — |
| Preheat, sleep, auto-sleep and profile selection | ✓ | ✓ | — |
| [Morning preheat](#morning-preheat) | Fixed or learned time | Fixed or learned time | — |
| [MARO Cloud control](#maro-home-and-hybrid-mode) | Set up | Pause / resume | Pause / resume |
| Shot history, 10 Hz curves and comparisons | — | ✓ | ✓ |
| Maintenance, energy and water totals | — | ✓ | ✓ |
| Cloud checks after a local brew | — | ✓ | — |
| Offline Profile Studio | ✓ | ✓ | ✓ |

## Installation

1. [Open this repository in HACS](https://my.home-assistant.io/redirect/hacs_repository/?owner=ressl&repository=maro-model-1&category=integration) or add `https://github.com/ressl/maro-model-1` as a custom **Integration** repository. Download **MARO Model 1**.
2. Restart Home Assistant and open **Settings → Devices & services**. Select **Configure** on the discovered machine or choose **Add integration → MARO Model 1**.
3. For local control, open **Settings → System → API Token** on the machine. Enter its IP address or hostname and token in Home Assistant. Enable **Also connect MARO Home Cloud** for hybrid mode.
4. For cloud-only setup, choose a MARO Home login method instead of the local API. Email and password sign-in stores credentials for automatic renewal and may request an email code. Manual browser login (PKCE) stores tokens without saving your password.

**Manual installation** — Download the integration ZIP from the [latest release](https://github.com/ressl/maro-model-1/releases/latest). Extract it into the Home Assistant configuration directory so that `custom_components/maro_model_1/manifest.json` is directly under that directory. Continue at step 2.

## Upgrading

Update through HACS or replace the integration folder, restart Home Assistant and reload any open dashboard tabs.

**New in 2.10.0** — The [automatic dashboard](#automatic-dashboard) finds your entities whatever the system language, area or entity ID, and appears in English or German. On firmware 2.2.2 and later, the machine cockpit card shows the preheat progress and a cup tray temperature control. Your existing dashboards keep working. If tiles in a pasted template report missing entities, add the automatic dashboard instead.

**New in 2.9.0** — Firmware 2.2.2 is supported, with a cup tray temperature control and a preheat progress sensor once the machine reports its heaters. Cloud sync, the morning plan and unsaved card input survive short interruptions. All [automation blueprints](#automation-blueprints) are available in English and German. Import the Barista Coach and maintenance reminder blueprints again to show a placeholder for missing values. No dashboard changes are required.

**New in 2.8.2** — Home Assistant remembers the duration of the last completed local brew across restarts and integration reloads. On upgrade, the integration can recover the duration from the last saved brew event if it records a completed brew. Otherwise, the sensor stays unknown until the next completed brew. No dashboard or automation changes are required.

**New in 2.8.1** — Machine status and power controls keep working if the profile list temporarily fails to load. The cockpit shows a retry message until profiles are available again. Roasters and coffees with identical names now have separate choices. Existing unique names and profile IDs stay the same. Firmware 2.2 and 2.2.1 are both supported. No dashboard changes are required.

**New in 2.8.0** — You can install this version while your machine is still on firmware 2.2. The integration keeps your connection, cloud preference, morning plan and learned times. When the machine starts serving API v1 with firmware 2.2.1, the cockpit automatically shows the new connection and update details. No new token or dashboard YAML is needed. The integration does not install machine firmware.

**New in 2.7.1** — Morning preheat learns seven separate routines. Existing samples and settings carry over. Some days may now show **Learning** until that weekday has three samples. The cockpit shows progress and start times for all seven days, with a shorter list of relevant options for holidays, vacation and presence. No dashboard YAML changes are required for this update.

**New in 2.7.0** — The existing cockpit card adds cloud controls and a morning plan for administrators. Learning and automatic start are off by default. Existing Home Assistant automations keep running independently. The [updated templates](#dashboards) also hide cloud-dependent tiles, graphs and badges while sync is paused. Home Assistant keeps your saved dashboard YAML, so apply those visibility conditions separately.

**Upgrading from 2.6.0** — Version 2.6.1 includes the final day in the statistics again. A restart fetches the corrected totals. The update leaves existing Home Assistant history and saved dashboards in place. For an older Espresso Bar layout, use the [updated cockpit](dashboards/maro_model_1_with_mahlkoenig_dashboard.yaml) or follow the notes below.

> **Multiple MARO entries** — Select the intended integration entry in each card editor and service action. In YAML automations and WebSocket requests, supply `entry_id`. Home Assistant rejects ambiguous requests even while an entry is reloading. A single configured entry needs no changes.

In this YAML automation, replace the placeholder with the Home Assistant config entry ID. This ID differs from the machine serial number and the entity ID.

```yaml
actions:
  - action: maro_model_1.preheat
    data:
      entry_id: "YOUR_CONFIG_ENTRY_ID"
```

- **Reconfigure** changes the host, updates credentials, confirms a changed certificate or connects and disconnects local and cloud access. Leave the token blank to keep it when the same machine moves. Enter the new machine's token if you are replacing it.
- **Configure** sets polling intervals, maintenance thresholds, optional cloud writes and smart plug entities. Changing a maintenance interval through its number entity also updates the saved option.

## Local control

![Local cockpit and cascading brew profile selector](docs/images/local-cockpit.png)

- **Discovery and connection** — Home Assistant discovers `mm1-*` DHCP hostnames and the `_maro._tcp.local.` mDNS service for model `mm1` on port 443. A saved MAC address lets the integration follow IPv4 address changes. A manual host change clears the previous binding.
- **TLS** — The integration pins the local certificate over TLS 1.3. Firmware 2.2 machines can share a certificate, so also verify the machine address. If a certificate changes, review its SHA-256 fingerprint in Repairs or Reconfigure before trusting it.
- **Firmware 2.2** — The cockpit shows **Periodic checks** and **Classic API**. Default adaptive polling checks active states every 2 seconds, idle states every 10 seconds and sleeping or offline machines every 30 seconds. A successful classic status read requires no API v1 probes.
- **Firmware 2.2.1** — The integration recognizes the machine's redirect to `/api/v1/` or checks the alternate status endpoint if the current one returns 404. With Python 3.13 or later, one local event stream (SSE) delivers status changes and profile updates. The cockpit shows a live connection after the first status event. If the stream stops or misses a heartbeat, regular polling resumes while the integration reconnects. Python 3.12 uses polling on both firmware versions.
- **Firmware 2.2.2** — The machine also reports its preheat progress, the cup tray target and the active profile with every status. The matching entities appear automatically once the machine sends these values. During polling, a profile change on the touchscreen shows up with the next status check.
- **Machine updates** — API v1 can report the app version, OS version and update phase even when MARO Home sync is paused. Confirm installation on the machine when an update is ready. During installation the cockpit disables machine controls and the integration skips scheduled morning starts and auto-sleep.
- **Status and alerts** — The integration tracks 18 states and exposes separate alerts for an empty tank, a fault, brewing and readiness.
- **Power and timing** — Use the preheat and sleep buttons or the power switch. Set auto-sleep to 0–240 minutes after the machine becomes idle or preheated. Zero disables it.
- **Cup tray** — With firmware 2.2.2 or later, set the cup tray target up to 55 °C. Values of 30 °C and below switch the heater off, and the machine then reports 0. While the machine is asleep, circulating, brewing or steaming it reports no target and the entity shows as unknown. A temperature set while it sleeps takes effect after it wakes up.
- **Profiles** — Choose a profile directly or narrow the list by roaster and coffee. Only the final profile selection sends a command to the machine. When names repeat, the selector adds the roaster or coffee ID in brackets. For automations that used an ambiguous name, choose the new label or use the full profile ID with `maro_model_1.select_profile`.
- **Brew history** — The local brew event entity reports the selected profile and estimated duration. Live events let the morning plan observe short brews that could fall between polls. Duration estimates depend on when Home Assistant receives each state change. The local shot counter and last completed brew duration survive Home Assistant restarts. Restoring a duration leaves the counter and morning plan unchanged.

## Morning preheat

Open **Morning preheat** in the machine cockpit (`custom:maro-maintenance-card`) as a Home Assistant administrator. Each local or hybrid entry has its own plan. Home Assistant runs the schedule even when all dashboards are closed.

1. Choose a fixed **start time** between 04:00 and 13:59, or turn on **Learning mode** and set a lead time of 1–60 minutes. The default lead is 15 minutes.
2. Choose the days when the machine may preheat. Sunday starts unchecked. In learning mode the machine still learns on unchecked days.
3. Select **Save plan**. Saving always turns automatic start off. You can leave learning enabled for as long as you want without heating. Select a day in the preview to see the proposed start, the first-shot estimate and the individual samples used.
4. Check for existing preheat automations before choosing **Enable automatic start** and confirming the schedule. **Turn off automatic start** stops future requests. It leaves an already running machine alone.

**Holidays, vacation and presence** — These settings are optional. Use **Pause until further notice** for an open-ended vacation or enter both dates for a temporary pause that includes the last day. To skip holidays, choose a regional holiday calendar or a Workday sensor. Without a selection, the normal schedule applies on holidays. To require someone to be home, select a person or a presence sensor. The card suggests relevant entities by integration, device class or name. Check the selected entity's meaning before enabling automatic start. Existing selections remain visible even if unavailable.

**How learning works** — The plan records the first observed local brew that completes each morning, using its start time from 04:00 through 13:59 in the Home Assistant time zone. A vacation or holiday exclusion also skips that day's local sample. When learning is first enabled in hybrid mode, the plan can use already cached shots from a single identified cloud machine. The preview marks these with an asterisk because past calendar states are unknown.

**Reset learning** is available even when learning is off. The number on the button shows how many days are stored. Confirming the reset clears the local samples and turns off automatic start. Your plan settings and MARO Home library stay intact. If learning is enabled, it starts again with new local brews. Switching learning or cloud sync back on will not import the old shots again.

Each weekday uses only its own samples from the eight weeks before the planned start. The selected vacation period also excludes historical samples. For example, three Mondays at 08:10, 08:15 and 10:30 give a median first coffee of 08:15 and a 15-minute lead gives an 08:00 Monday start. Tuesday waits for three Tuesdays. Today's first completed brew immediately counts toward next week's estimate.

Learning skips the start if there are fewer than three matching days, the latest matching sample is over 21 days old, the median absolute deviation exceeds 30 minutes or the start would be before 04:00. There is no fallback to a fixed time in learning mode.

**At the scheduled minute** — The preview is provisional. Home Assistant checks the selected calendar and sensor states again. A holiday calendar must be idle, a Workday sensor must be on, vacation entities must be off and a selected presence entity must report home or on. Missing or unknown states block heating. The configured integration smart plug must already be on, and the local machine must report `sleeping` on a fresh check. An observed morning brew also suppresses the start. The plan reserves at most one attempt per local date and skips missed starts. The cockpit shows the last decision.

## MARO Home and hybrid mode

In the machine cockpit, an administrator can select **Disable cloud** or **Enable cloud** for the selected integration entry. The setting survives restarts. If there is no linked account, select **Set up** and choose **Reconfigure** on the entry to sign in first.

Pausing stops Home Assistant's cloud polling, scheduled post-brew checks and new cloud actions. A request already sent may finish. Local machine controls, the morning plan and offline Profile Studio remain usable. The machine's own internet connection, your saved login and learned times are unchanged. A cloud-only entry keeps the button to resume sync. To remove a saved account from a hybrid entry, use **Reconfigure** and disconnect the cloud.

The cockpit distinguishes a paused account from an outage. Cloud entities return when sync succeeds. The templates use `binary_sensor.maro_model_1_cloud_available` to control visibility. Use the actual entity ID for your entry if it differs. A pause also hides automatic Grind-by-Sync controls that depend on cloud shot data. It leaves the grinder's own settings unchanged.

In hybrid mode the integration schedules cloud checks 8 and 22 seconds after brewing ends. The curve becomes available when MARO Home has processed the shot. Ordinary cloud polls slow to an hourly interval after the machine goes to sleep or the configured smart plug turns off.

Home Assistant calculates brew ratio, first drip, peak pressure and flow, target adherence, grind feedback and channeling estimates from the shot data. The integration also exposes lifetime energy and water use, backflush and descale reminders, and firmware release notes.

Cloud writes are disabled by default. Once enabled, actions associated with a Home Assistant user require an administrator. Marking a shot as a recipe can also share it. If sharing fails after the recipe was saved, retry just the sharing step.

## Dashboard cards

The integration registers all five cards automatically. The [automatic dashboard](#dashboards) uses all of them. You can also add single cards through the dashboard editor.

| Card | Available with | Purpose |
| --- | --- | --- |
| `custom:maro-maintenance-card` | All modes | Cloud controls, morning plan, live machine status, smart plug and maintenance according to mode |
| `custom:maro-shot-card` | Cloud or hybrid | Compare shots, replay extraction curves, inspect stages and share QR codes |
| `custom:maro-stats-card` | Cloud or hybrid | Explore 7, 30 or 90 days of consumption and top roasters, coffees and profiles |
| `custom:maro-explore-card` | Cloud or hybrid | Search your shot library, community profiles and coffee catalog |
| `custom:maro-profile-generator-card` | All modes | Build, simulate and export four-stage Extreme and Expert profiles |

**Shot selection** — The viewer follows new brews until you select an earlier shot. Use **Back to latest** to resume. Selecting a shot in the viewer affects only that card. A change to the Home Assistant `inspected_shot` selector also updates the viewer. The `last_shot_*` entities and the grinder's automatic sync always use the latest brew. Remove duplicate selectors and latest-shot tiles beneath the chart, or put those tiles under a separate heading.

**Language and units** — Each MARO card follows Home Assistant by default. The YAML templates are in German and set `language: de`. Choose `en` or `auto` in the card editor to change this. Set `grind_unit: µm` on the shot card only when your grinder records micrometres. The E64 WS cards use the grinder integration's own labels.

**Profile Studio** works offline and saves up to 12 favorites in the current browser. Choose a starting profile (Rule Engine, Blooming, Turbo, Lever or Slayer), adjust each stage and export text or forum Markdown. Cloud data enables a last-shot overlay and the Dial-In Coach. If another tab changed a saved recipe, review the refreshed list before saving or deleting it again.

![Consumption chart and bean rankings](docs/images/analytics-stats.png)

![Shot library and community profiles](docs/images/library-explorer.png)

## Dashboards

### Automatic dashboard

The integration includes a dashboard that builds itself. It finds your entities whatever the system language, area or entity ID, and its labels appear in English or German depending on each user's language.

- **Home Assistant 2026.5 or later** — Open **Settings → Dashboards → Add dashboard** and choose **MARO Model 1** under the community dashboards.
- **Older versions** — Create an empty dashboard, open its raw configuration editor and replace the content with these lines:

```yaml
strategy:
  type: custom:maro-model-1
```

The dashboard has a cockpit and the profile generator. Cloud and hybrid mode add statistics and the library. If the [Mahlkönig E64 WS integration](https://github.com/ressl/mahlkoenig-e64-ws) is set up, a grinder view follows. Several machines get their own views, and the grinder goes with the first one. New entities, for example after a firmware update, appear by themselves.

Two options are available: `entry_id` shows only one machine, and `language: de` or `language: en` sets a fixed language.

To arrange the cards yourself, select the pencil, open the menu (⋮) and choose **Take control**. Home Assistant then saves a normal dashboard with your entity IDs in your language. It no longer updates by itself.

### YAML templates

Use a template if you want to arrange everything yourself. The templates are in German and use the entity IDs of an English system without areas. Home Assistant creates IDs in the system language, for example `sensor.maro_model_1_maschinenstatus`, and adds an area as a prefix. Adjust the IDs before you paste a template into the raw configuration editor. With multiple MARO entries, select the appropriate entry for each custom card.

- [Local cockpit](dashboards/maro_model_1_local_dashboard.yaml) includes the profile browser and generator.
- [Hybrid desktop and tablet](dashboards/maro_model_1_dashboard.yaml) includes four views for controls, statistics, library and profiles.
- [Mobile and wall tablet](dashboards/maro_model_1_mobile.yaml) combines the main controls in one view.
- [MARO with Mahlkönig E64 WS](dashboards/maro_model_1_with_mahlkoenig_dashboard.yaml) adds a fifth view for the [grinder integration](https://github.com/ressl/mahlkoenig-e64-ws). Automatic Grind-by-Sync needs hybrid mode because the local MARO API does not expose shot yield.

The Espresso Bar cockpit shows the MARO's actual readiness in the header. The two manual GbS switches report simulated readiness and water level to the grinder. They can differ from the physical machine. To update only this view, back up your dashboard, replace just the `path: cockpit` view and preserve your entity prefixes and card entry IDs.

## Automation blueprints

Every blueprint is available in English and German. Both versions work the same.

- Machine alerts ([English](blueprints/automation/maro_model_1/local_machine_alerts_en.yaml), [German](blueprints/automation/maro_model_1/local_machine_alerts.yaml)) sends notifications for preheating completion, water and fault events.
- Smart morning preheat ([English](blueprints/automation/maro_model_1/smart_morning_preheat.yaml), [German](blueprints/automation/maro_model_1/smart_morning_preheat_de.yaml)) is a separate optional automation with its own settings and fixed-time fallback. If you switch to the [cockpit plan](#morning-preheat), disable any existing morning automation to avoid two schedules.
- Barista Coach ([English](blueprints/automation/maro_model_1/barista_coach_notification_en.yaml), [German](blueprints/automation/maro_model_1/barista_coach_notification.yaml)) reports dose, yield, ratio, grind advice and channeling after a cloud shot.
- Maintenance reminder ([English](blueprints/automation/maro_model_1/maintenance_reminder_en.yaml), [German](blueprints/automation/maro_model_1/maintenance_reminder.yaml)) checks backflush and descale thresholds daily.

### Power on and off at the power button

The local API can preheat the machine and send it to sleep. Switching it fully off and on again needs the power button. These blueprints press it with a button presser such as a SwitchBot Bot. They check the machine first, because the same press switches a running machine off and a switched-off machine on.

- Power on script ([English](blueprints/script/maro_model_1/bot_power_on.yaml), [German](blueprints/script/maro_model_1/bot_power_on_de.yaml)) presses the button only when a ping sensor and the machine status both report the machine as off. A sleeping machine is preheated through the local API instead.
- Power off script ([English](blueprints/script/maro_model_1/bot_power_off.yaml), [German](blueprints/script/maro_model_1/bot_power_off_de.yaml)) waits up to 20 minutes until the machine is no longer busy, sends it to sleep and then presses the button. A machine that is already off is left alone.
- Power schedule ([English](blueprints/automation/maro_model_1/power_schedule.yaml), [German](blueprints/automation/maro_model_1/power_schedule_de.yaml)) runs the two scripts at set times, with separate power on times for weekdays and the weekend. The machine stays off in the morning while a chosen entity is on, such as a holiday calendar.

If the ping and the status disagree, the scripts press nothing and send a notification. They never press a second time and keep a minimum time between two presses, 60 seconds unless you change it.

To set it up:

1. Give the machine a fixed address and add it to the [Ping integration](https://www.home-assistant.io/integrations/ping/). The scripts need the ping as a second signal because the status sensor reports `offline` up to about two and a half minutes after the machine has switched off.
2. Create a **Date and/or time** helper that stores date and time. The scripts save the time of the last press in it.
3. Mount the button presser on the power button and set it to press mode. Every change of its switch entity must be one press.
4. Import the two script blueprints and create one script from each. Then select each script in the optional field of the other one, so that they never run at the same time.
5. Create an automation from the power schedule blueprint, or call the scripts from your own automations.

For a single switch on a dashboard, create a **Template** helper of the type switch. Use the ping sensor as its state and the two scripts as its turn on and turn off actions.

The switch of the button presser says nothing about the machine. Do not select it as the smart plug in the integration options. With firmware 2.2, a press on a running or sleeping machine starts a countdown of 30 seconds on the display. The machine switches off afterwards unless someone cancels the countdown. The power off script checks this and reports a machine that still answers after about four minutes.

## Services and events

Use the `maro_model_1.` prefix for all service names below.

| Access | Actions |
| --- | --- |
| Local | `preheat`, `sleep`, `select_profile`, `get_local_profiles` |
| Cloud reads | `get_shot_detail`, `list_shots`, `get_shot_stats`, `get_profile_template`, `search_profiles`, `search_coffees` |
| Optional cloud writes | `share_shot`, `mark_as_recipe`, `create_coffee`, `change_display_name` |

`get_shot_stats` uses the Home Assistant time zone. Supply `days` (default 30) or both `start_date` and `end_date` in `YYYY-MM-DD` format. The maximum range is 100 days, including both dates.

- `maro_model_1_status_changed` reports local state transitions.
- `maro_model_1_new_shot` reports new cloud shots after the initial sync, including the first shot in a previously empty library.
- The local brew event entity reports `brew_started` and `brew_completed` independently of the cloud.

<details markdown="1">
<summary><strong>Entity reference</strong></summary>

These are integration keys. Home Assistant generates entity IDs from the entity names and your configuration.

### Local REST API Entities (Firmware 2.2+)
- **Sensors:** `machine_status` (18 states incl. `offline`), `active_profile`, `active_coffee`, `active_roaster`, `active_mode`, `last_brew_duration`, `local_shots_total`
- **Connection** — The `machine_status` attributes include `connection_mode` (`sse`, `polling`, `offline`) and `api_version` (`legacy` or the reported version once connected).
- **API v1 diagnostics** — `local_app_version`, `local_os_version` and `local_update_state` (`idle`, `downloading`, `ready`, `installing`) appear after API v1 is detected. An empty version from the machine appears as unknown.
- **Firmware 2.2.2+** — `sensor.preheat_progress` (0–100 %, unknown while the machine is not heating up) and `number.cup_tray_temperature` (0–55 °C) appear once the machine reports its heaters. The machine cockpit card then shows both.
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
- **Controls and updates** — `update.firmware`, `number.backflush_interval`, `number.descale_interval`, `select.inspected_shot`, `button.full_sync`, `button.refresh_claims`
- **Optional cloud writes** — `switch.share_latest_shot`, `switch.mark_latest_shot_recipe`, `text.display_name`

</details>

## Troubleshooting

If a future firmware reports an unfamiliar machine state, the cockpit displays **Unknown status** and pauses machine controls until a known state returns. The integration does not count an interrupted brew as completed, learn a morning time from it or request a post-brew cloud sync.

If the machine repeatedly refuses live updates on API v1, Home Assistant shows a warning under **Settings → System → Repairs** after three consecutive refusals. The warning clears when live status resumes or the machine returns to the classic API. Timeouts, rate limits and temporary server errors do not count as refusals.

If the cockpit switches from live updates to polling, check whether the machine status still changes. A stream interruption can leave regular status requests working. The diagnostics include `local.stream_disconnects`, `local.last_stream_event` and `local.stream_error`. For a LAN outage, `local.last_contact` and `local.last_outage` help match a failure and its recovery to router logs. These details cover the current integration session.

For intermittent LAN failures, check the machine status and download diagnostics from **Settings → Devices & services → MARO Model 1 → ⋮**. A successful poll can report an offline machine. Look for `local.last_error_type`, `local.last_error_errno` and `local.consecutive_failures`. The last authentication failure includes its source, code and timestamp. In a [bug report](https://github.com/ressl/maro-model-1/issues/new?template=bug_report.yml), share only relevant, redacted values. Keep the full file private.

## Community

You can [open an issue](https://github.com/ressl/maro-model-1/issues/new/choose) in English or German. For security concerns, please [contact the maintainer privately](https://github.com/ressl/maro-model-1/security/policy).

[Contributing](https://github.com/ressl/maro-model-1/blob/main/CONTRIBUTING.md) · [Code of conduct](https://github.com/ressl/maro-model-1/blob/main/CODE_OF_CONDUCT.md) · [Accessibility and barrier reports](https://github.com/ressl/maro-model-1/blob/main/ACCESSIBILITY.md)

## Development & Testing

CI runs the full suite on Python 3.12 with the minimum Home Assistant version (2024.12.0), plus Python 3.13 and 3.14 with the versions in `uv.lock`. The lock file replaces packages with known vulnerabilities by patched versions. On Python 3.12 and 3.13, the suite also runs with the original packages pinned by Home Assistant. The loopback simulator covers firmware 2.2, API v1 and upgrades. Streaming tests require Python 3.13 or later. A separate job runs `python -m tests.smoke_stable` against the latest stable Home Assistant release independently of the pytest plugin.

The lockfile covers the development and test environments. Home Assistant reads runtime requirements from the [integration manifest](custom_components/maro_model_1/manifest.json). When a Dependabot update conflicts with a Home Assistant pin, run `uv tree --locked --universal --invert --package zeroconf` with the affected package name to see which test environments require each version.

```bash
uv sync --dev
uv run ruff check custom_components tests
uv run pytest tests/ -v --cov=custom_components/maro_model_1
node --check custom_components/maro_model_1/frontend/maro-model-1-cards.js
```

---

## Credits & Acknowledgments

- **Local live updates** use [MARO-COFFEE/maro-python-api](https://github.com/MARO-COFFEE/maro-python-api/tree/v1.1.0) (`maro-api` 1.1.0, MIT).
- **Profile Generator Rule Engine (`custom:maro-profile-generator-card`):** Adapted under the MIT License from [ElFerminador/maro-profile-generator](https://github.com/ElFerminador/maro-profile-generator) (Copyright © 2026 ElFerminador and contributors — full license text in [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md)), inspired by [Stéphane Ribes'](https://www.thepickychemist.com/) Decent Espresso Profile Generator.

## Author and licence

Created and maintained by **Robert Ressl** ([ressl.ch](https://ressl.ch) · [@ressl](https://github.com/ressl)).

Licensed under the [MIT License](LICENSE).

## Disclaimer

This is an unofficial community integration. MARO Coffee Engineering GmbH does not maintain, endorse, or support it. Please report integration issues on [GitHub](https://github.com/ressl/maro-model-1/issues).

## Support the project

If this helped you, [star the repository](https://github.com/ressl/maro-model-1) to help others find it.
You can also support ongoing work through [GitHub Sponsors](https://github.com/sponsors/ressl)
or [Buy Me a Coffee](https://buymeacoffee.com/ressl). Both are optional.
