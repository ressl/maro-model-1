# Working on MARO Model 1 for Home Assistant

Read [the contribution guide](CONTRIBUTING.md) and [mode comparison](README.md#choose-your-mode).
The integration is under `custom_components/maro_model_1/`. The cards are
in its `frontend/` directory. Dashboard examples live in `dashboards/`,
and automation blueprints in `blueprints/`.

## Before changing behaviour

- Separate local, hybrid and cloud-only paths. Local-only operation has no cloud dependency. Test transitions with fixtures and synthetic identifiers.
- For dashboard changes, check narrow screens, keyboard focus and the [accessibility notes](ACCESSIBILITY.md). Preserve third-party notices and existing translations.
- Do not trigger a physical brew or preheat when checking documentation or running fixture tests.

## Checks

Use `uv sync --dev`, `uv run ruff check custom_components tests` and
`uv run pytest tests/ -v`. For the bundled frontend run
`node --check custom_components/maro_model_1/frontend/maro-model-1-cards.js`.
State which connection modes and device environments you verified.
