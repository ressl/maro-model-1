"""Run the bundled Lovelace cards in Node against a small DOM (see tests/js)."""

from __future__ import annotations

import json
from pathlib import Path
import re
import shutil
import subprocess

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
CARD_JS = REPO_ROOT / "custom_components/maro_model_1/frontend/maro-model-1-cards.js"
CHECKS_JS = Path(__file__).parent / "js" / "cards.js"
CHECKS = re.findall(r'^check\("(\w+)"', CHECKS_JS.read_text(encoding="utf-8"), re.MULTILINE)

pytestmark = pytest.mark.skipif(shutil.which("node") is None, reason="Node.js not installed")


@pytest.fixture(scope="module")
def results() -> dict[str, str | None]:
    """Run all checks once. Each one loads the cards into its own context."""
    proc = subprocess.run(
        ["node", str(CHECKS_JS), str(CARD_JS)],
        capture_output=True,
        text=True,
        check=False,
        timeout=60,
    )
    assert proc.returncode == 0, proc.stderr
    return json.loads(proc.stdout)


@pytest.mark.parametrize("name", CHECKS)
def test_card(results: dict[str, str | None], name: str) -> None:
    """Report every check on its own."""
    assert name in results, "The check did not run"
    assert results[name] is None, results[name]


def test_every_check_is_reported(results: dict[str, str | None]) -> None:
    """A renamed or indented check must not drop out unnoticed."""
    assert sorted(results) == sorted(CHECKS)
