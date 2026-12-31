"""The automation and script blueprints exist in English and German and behave the same."""

from __future__ import annotations

from pathlib import Path
import re
from typing import Any

from homeassistant.components.automation.config import AUTOMATION_BLUEPRINT_SCHEMA
from homeassistant.components.blueprint.models import Blueprint
from homeassistant.components.blueprint.schemas import BLUEPRINT_SCHEMA
from homeassistant.helpers.template import Template
from homeassistant.util.yaml import Input, load_yaml
import pytest

BLUEPRINTS = Path(__file__).parents[1] / "blueprints/automation/maro_model_1"
SCRIPTS = Path(__file__).parents[1] / "blueprints/script/maro_model_1"
# The first published language keeps the plain file name, so existing imports still update.
PAIRS = {
    "barista_coach_notification": "en",
    "local_machine_alerts": "en",
    "maintenance_reminder": "en",
    "power_schedule": "de",
    "smart_morning_preheat": "de",
}
SCRIPT_PAIRS = {"bot_power_off": "de", "bot_power_on": "de"}
TEXT_KEYS = {"name", "description", "title", "source_url"}
# Translated sentences that may carry template expressions.
SENTENCE_KEYS = {"message", "stop"}


def load(name: str, folder: Path = BLUEPRINTS) -> dict[str, Any]:
    return load_yaml(str(folder / f"{name}.yaml"))


def logic(value: Any) -> Any:
    """Drop translated text and keep the structure, inputs and template expressions."""
    if isinstance(value, dict):
        return {
            key: re.findall(r"\{[{%].*?[%}]\}", item, re.DOTALL)
            if key in SENTENCE_KEYS and isinstance(item, str)
            else logic(item)
            for key, item in value.items()
            if key not in TEXT_KEYS
        }
    if isinstance(value, list):
        return [logic(item) for item in value]
    if isinstance(value, Input):
        return ("input", value.name)
    if isinstance(value, str) and "{" in value:
        return re.findall(r"\{[{%].*?[%}]\}", value, re.DOTALL)
    return value


def test_every_blueprint_has_both_languages() -> None:
    expected = {*PAIRS, *(f"{name}_{language}" for name, language in PAIRS.items())}
    assert {path.stem for path in BLUEPRINTS.glob("*.yaml")} == expected


@pytest.mark.parametrize("path", sorted(BLUEPRINTS.glob("*.yaml")), ids=lambda path: path.stem)
def test_blueprint_is_valid_and_links_to_itself(path: Path) -> None:
    data = load(path.stem)
    Blueprint(
        data, expected_domain="automation", path=str(path), schema=AUTOMATION_BLUEPRINT_SCHEMA
    ).validate()
    assert data["blueprint"]["source_url"].endswith(f"/blob/main/{path.relative_to(BLUEPRINTS.parents[2])}")


@pytest.mark.parametrize("path", sorted(SCRIPTS.glob("*.yaml")), ids=lambda path: path.stem)
def test_script_blueprint_is_valid_and_links_to_itself(path: Path) -> None:
    data = load(path.stem, SCRIPTS)
    Blueprint(data, expected_domain="script", path=str(path), schema=BLUEPRINT_SCHEMA).validate()
    assert data["blueprint"]["source_url"].endswith(f"/blob/main/{path.relative_to(SCRIPTS.parents[2])}")


def test_every_script_blueprint_has_both_languages() -> None:
    expected = {*SCRIPT_PAIRS, *(f"{name}_{language}" for name, language in SCRIPT_PAIRS.items())}
    assert {path.stem for path in SCRIPTS.glob("*.yaml")} == expected


@pytest.mark.parametrize(
    ("name", "language", "folder"),
    [
        *((name, language, BLUEPRINTS) for name, language in PAIRS.items()),
        *((name, language, SCRIPTS) for name, language in SCRIPT_PAIRS.items()),
    ],
)
def test_translation_keeps_the_logic(name: str, language: str, folder: Path) -> None:
    original, translated = load(name, folder), load(f"{name}_{language}", folder)
    if name == "barista_coach_notification":
        # Each file starts with the shot analysis in its own language.
        assert original["blueprint"]["input"]["language"].pop("default") == "de"
        assert translated["blueprint"]["input"]["language"].pop("default") == "en"
    assert logic(translated) == logic(original)

    def texts(data: dict[str, Any]) -> list[str]:
        inputs = data["blueprint"]["input"].values()
        return [data["blueprint"]["description"], *(item["name"] for item in inputs)]

    same = set(texts(original)) & set(texts(translated))
    assert not same, f"Not translated: {same}"


@pytest.mark.parametrize(
    ("name", "both", "descale"),
    [
        (
            "maintenance_reminder",
            "Rückspülen (60 Bezüge) und Entkalken (900 Bezüge) sind fällig!",
            "Zeit zum Entkalken (900 Bezüge seit der letzten Entkalkung).",
        ),
        (
            "maintenance_reminder_en",
            "Time to backflush (60 shots) and descale (900 shots)!",
            "Time to descale (900 shots since the last descale).",
        ),
    ],
)
def test_maintenance_message(hass, name: str, both: str, descale: str) -> None:
    message = Template(load(name)["action"][1]["data"]["message"], hass)
    shots = {"bf_shots": 60, "ds_shots": 900}
    assert message.async_render({**shots, "bf_due": True, "ds_due": True}).strip() == both
    assert message.async_render({**shots, "bf_due": False, "ds_due": True}).strip() == descale
