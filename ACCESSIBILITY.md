# Accessibility

Our goal is for people to set up the integration, check machine status and use the dashboard with a keyboard, touch or assistive technology. This covers the integration's setup screens, dashboard cards, example layouts and documentation.

## Environments and known limitations

The automatic dashboard and the templates target Home Assistant in desktop and mobile browsers and the Home Assistant Companion app, including tablet layouts. The cards have English and German labels. Accessibility can vary with the Home Assistant theme, screen size, browser and assistive technology. This project makes no claim of formal accessibility conformance.

- **Shot viewer** — Inspecting individual points on a curve requires a mouse or touch. The card displays dose, yield, ratio and duration as text for the selected shot. In cloud and hybrid mode, the `last_shot_*` entities describe the most recent shot, even when the card shows an older one.
- **Statistics** — The card draws charts on a canvas. A screen reader may miss trends and individual values. For daily and 30-day totals, add the corresponding Home Assistant sensors to a standard Entities card.
- **Machine status** — For a simpler local dashboard, add the machine status, ready and water tank empty entities to an Entities card. Home Assistant generates the entity IDs for your installation.

## Report a barrier

[Report an accessibility issue](https://github.com/ressl/maro-model-1/issues/new?template=accessibility.yml) in English or German. If the form is a barrier or you prefer privacy, email [rr@ressl.ch](mailto:rr@ressl.ch) with the subject `MARO Model 1 accessibility`.

Describe the task, where you got stuck and what would have helped. Device, browser, zoom level or assistive technology details are optional. No medical information or screenshots are needed.

## Contributing improvements

When changing a card, check keyboard navigation, visible focus, readable labels, contrast and layout at 200% zoom. Use text alongside color to convey state. For colored text, use the `--maro-*-text` variables, which stay readable in light and dark themes. Update this page when a change removes a barrier or affects a workaround.
