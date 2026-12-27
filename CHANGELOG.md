# Changelog

## Unreleased

- Support the API of firmware 2.2.2 and update the live update library to `maro-api` 1.1.0. Firmware 2.2 and 2.2.1 remain supported.
- Add a cup tray temperature control and a preheat progress sensor. Both appear once the machine reports its heaters.
- Show a profile change on the touchscreen with the next status check instead of waiting for the periodic profile read.
- Read the profiles over REST if the live stream reports a new active profile without a readable profile list.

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
