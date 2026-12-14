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

## Documentation and releases

Keep the example in [README.md](README.md) and the unreleased section in [CHANGELOG.md](CHANGELOG.md) current. Stage the changed guides, then follow the [index refresh instructions](https://github.com/ressl/.github/blob/9b3abcb83ca5d36ce42f20208f8bea1dc4857e49/project-checks/README.md) to update `llms.txt`. Preserve its curated introduction.

Use a [Semantic Versioning](https://semver.org/) tag such as `v1.2.3` or `v1.2.3-rc.1` for new releases. Attach any packaged files to the draft before publication. Publishing a release starts the source inventory and signed checksum workflow. Run **Release verification** manually to preview the inventory and checksums without publishing. Leave releases to the maintainer.
