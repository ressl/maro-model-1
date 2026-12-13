# Contributing to MARO Model 1 for Home Assistant

Reports, documentation edits, translations and code changes are welcome in English or German. Please follow the [code of conduct](CODE_OF_CONDUCT.md). Send security concerns privately using the [security policy](SECURITY.md).

## Start with an issue

Search [existing issues](https://github.com/ressl/maro-model-1/issues) for the same symptoms. Add new information to a matching thread or choose a form.

- [Report a bug](https://github.com/ressl/maro-model-1/issues/new?template=bug_report.yml) with the steps, expected result and actual result. For connection problems, mention whether the machine was awake, asleep or waking up.
- [Suggest a feature](https://github.com/ressl/maro-model-1/issues/new?template=feature_request.yml) by describing the task you want to complete and how you handle it today.
- [Report an accessibility barrier](https://github.com/ressl/maro-model-1/issues/new?template=accessibility.yml) or use the [email option](ACCESSIBILITY.md#report-a-barrier).

Issues and pull requests are public. Share only short, redacted excerpts. Remove tokens, login codes, email addresses, network addresses, device and entry IDs, private links and QR codes. Check screenshots for unrelated Home Assistant devices and location details.

## Work on a change

For a substantial change, discussing the idea first can save rework. Small corrections can go straight to a pull request.

1. Fork the repository, clone your fork and create a branch from `main`.
2. Keep the change focused. The integration lives in `custom_components/maro_model_1/`, the bundled cards in its `frontend/` directory, and the example layouts and automations in `dashboards/` and `blueprints/`.
3. For a bug fix, add a regression test in `tests/` where practical. Use synthetic data and mocked responses so others can run it without a machine or MARO Home account.
4. For visible changes, check English and German labels and follow the [accessibility guidance](ACCESSIBILITY.md#contributing-improvements). Update the README or sample YAML when users need to do something differently.

## Check your work

For code changes, use Python 3.13, [uv](https://docs.astral.sh/uv/) and Node.js. Run the [development commands](README.md#development--testing) from the repository root. GitHub Actions also runs HACS validation and Hassfest.

For dashboard changes, try the affected view on a narrow screen and a desktop. For documentation changes, check the rendered Markdown and links. Include what you checked and anything you could not verify in the pull request.

## Open a pull request

Target `main`, link the related issue if there is one and explain what changed for users. Mention which connection modes you tested and any steps needed for existing dashboards or automations. A redacted screenshot can help illustrate a layout change.
