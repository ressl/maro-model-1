# Changelog

## Unreleased

- Add blueprints that switch the machine fully off and on at its power button with a button presser such as a SwitchBot Bot: a power on script, a power off script and a schedule with a holiday guard, in English and German. The scripts press the button only when a ping sensor and the machine status agree. See [Power on and off at the power button](README.md#power-on-and-off-at-the-power-button).

## [v2.10.0](https://github.com/ressl/maro-model-1/releases/tag/v2.10.0) · 2026-12-28

- Add an automatic dashboard. It finds the entities on every installation, whatever the system language, area or entity ID, and follows the user's language. With Home Assistant 2026.5 or later, choose **MARO Model 1** when adding a dashboard. It includes a grinder view if the Mahlkönig E64 WS integration is set up.
- Show the preheat progress and a cup tray temperature control in the machine cockpit card on firmware 2.2.2 and later.
- Improve the contrast of badges, headings, colored values and chart axes in light and dark themes.
- Find the grinder and the last dose in the profile generator on installations with non-English or renamed entity IDs.
- Shorten names that were cut off in the YAML templates and let labels in the cards wrap. The templates now explain that entity IDs depend on the system language.

## [v2.9.0](https://github.com/ressl/maro-model-1/releases/tag/v2.9.0) · 2026-12-28

- Support the API of firmware 2.2.2 and update the live update library to `maro-api` 1.1.0. Firmware 2.2 and 2.2.1 remain supported.
- Add a cup tray temperature control and a preheat progress sensor. Both appear once the machine reports its heaters.
- Show a profile change on the touchscreen with the next status check instead of waiting for the periodic profile read.
- Read the profiles over REST if the live stream reports a new active profile without a readable profile list.
- Keep syncing after a network failure during the daily MARO Home renewal. Home Assistant now asks for a new login only if MARO rejects the saved one.
- Keep the morning plan, its settings and learned times when network discovery adds the MAC address of the machine.
- Keep the morning plan panel usable after a failed background refresh, including unsaved changes.
- Count a brew if the answer to preheat or sleep is the first sign that it ended.
- Reject a login with a different MARO account when renewing or reconfiguring an entry.
- Ask for a new login directly if MARO rejects the saved one in the check after a brew.
- Treat dropped local connections as an outage instead of invalid JSON, and retry status and profile reads once.
- Limit unknown profile modes and missing shot modes to the value they affect. Other entities keep updating.
- Show a form message for host names with empty or overlong parts.
- Show a placeholder for missing values in the notification blueprints and cards. Import the blueprints again to get this change.
- Keep typed text, open menus and keyboard focus when the cards update.
- Open shots in the library with the keyboard, and name the sliders, menus and buttons for screen readers.
- Show errors when saving a coffee or loading a library page fails, and mark unavailable controls and smart plugs clearly.
- Load the 7 and 90 day statistics only for new shots, a new day or a manual refresh.
- Redraw the charts after a size change and format chart dates for the Home Assistant language.
- Offer every automation blueprint in English and German. Existing imports keep their language.
- Load the machine state once per update for all cards that need the same data.
- Show the full temperature while fine-tuning a recipe on narrow screens, and keep QR codes at full size next to long names.
- Replace packages with known vulnerabilities in the test environment. Installations are not affected.

## [v2.8.2](https://github.com/ressl/maro-model-1/releases/tag/v2.8.2) · 2026-12-14

- Restore the last completed local brew duration after a restart or reload. When upgrading, recover the duration from a saved completion event if available.
- Pass the machine software version to Home Assistant when creating the device to avoid a Core deprecation warning.
- Add a walkthrough, documentation checks and an automatically refreshed index for agents.
- Mask local network addresses in the dashboard preview.
- Prepare signed checksums and a software inventory for future releases.
- Update the CI toolchain and the discovery and DNS dependencies used to test Home Assistant 2024.12 on Python 3.12.

## [v2.8.1](https://github.com/ressl/maro-model-1/releases/tag/v2.8.1) · 2026-12-14

Reliable profile selection and live connection recovery

## [v2.8.0](https://github.com/ressl/maro-model-1/releases/tag/v2.8.0) · 2026-12-14

Live updates and local firmware status for MARO Model 1
