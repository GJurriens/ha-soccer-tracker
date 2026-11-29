"""Every language must have the same keys as English."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from custom_components.soccer_tracker.const import SUPPORTED_LANGUAGES
from custom_components.soccer_tracker.i18n import Translator, resolve_language

BASE = Path(__file__).parent.parent / "custom_components" / "soccer_tracker"


def _keys(data: dict, prefix: str = "") -> set[str]:
    out: set[str] = set()
    for key, value in data.items():
        out |= _keys(value, f"{prefix}{key}.") if isinstance(value, dict) else {prefix + key}
    return out


def test_strings_match_english_translation() -> None:
    assert json.loads((BASE / "strings.json").read_text()) == json.loads(
        (BASE / "translations" / "en.json").read_text()
    )


@pytest.mark.parametrize("language", SUPPORTED_LANGUAGES)
def test_language_complete(language: str) -> None:
    en_ui = _keys(json.loads((BASE / "translations" / "en.json").read_text()))
    ui = _keys(json.loads((BASE / "translations" / f"{language}.json").read_text()))
    assert ui == en_ui
    en_msg = set(json.loads((BASE / "messages" / "en.json").read_text()))
    msg = set(json.loads((BASE / "messages" / f"{language}.json").read_text()))
    assert msg == en_msg


def test_resolve_language() -> None:
    assert resolve_language("nl") == "nl"
    assert resolve_language("nl-BE") == "nl"
    assert resolve_language("de") == "en"
    assert resolve_language(None) == "en"


def test_translator_fallback() -> None:
    t = Translator("nl", {"a": "Hallo {name}"}, {"a": "Hello {name}", "b": "Only English"})
    assert t("a", name="Feyenoord") == "Hallo Feyenoord"
    assert t("b") == "Only English"
    assert t("missing") == "missing"
    assert t("a") == "Hallo "
