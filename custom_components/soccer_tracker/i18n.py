"""Texts the integration generates itself (calendar events, event messages).

Home Assistant translates the UI (config flow, entity names, states) from
translations/<lang>.json. Text that the integration writes into calendar
events and bus events cannot use that mechanism, so it comes from
messages/<lang>.json, selected with the "language" option.
"""

from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any

from homeassistant.core import HomeAssistant

from .const import DEFAULT_LANGUAGE, SUPPORTED_LANGUAGES

_LOGGER = logging.getLogger(__name__)
MESSAGES_DIR = Path(__file__).parent / "messages"


class _SafeDict(dict[str, Any]):
    def __missing__(self, key: str) -> str:
        return ""


def _load(language: str) -> dict[str, str]:
    with (MESSAGES_DIR / f"{language}.json").open(encoding="utf-8") as file:
        return json.load(file)


class Translator:
    """Look up generated texts in the selected language, falling back to English."""

    def __init__(self, language: str, messages: dict[str, str], fallback: dict[str, str]) -> None:
        self.language = language
        self._messages = messages
        self._fallback = fallback

    def __call__(self, key: str, **kwargs: Any) -> str:
        template = self._messages.get(key) or self._fallback.get(key)
        if template is None:
            _LOGGER.debug("Missing message key %s", key)
            return key
        return template.format_map(_SafeDict({k: "" if v is None else v for k, v in kwargs.items()}))


def resolve_language(language: str | None) -> str:
    """Map a configured or HA language (e.g. nl-BE) to a supported one."""
    if not language:
        return DEFAULT_LANGUAGE
    if language in SUPPORTED_LANGUAGES:
        return language
    base = language.split("-")[0].split("_")[0].lower()
    return base if base in SUPPORTED_LANGUAGES else DEFAULT_LANGUAGE


async def async_get_translator(hass: HomeAssistant, language: str) -> Translator:
    """Load the message catalogue for a language."""
    language = resolve_language(language)

    def _load_both() -> tuple[dict[str, str], dict[str, str]]:
        fallback = _load(DEFAULT_LANGUAGE)
        return (fallback if language == DEFAULT_LANGUAGE else _load(language)), fallback

    messages, fallback = await hass.async_add_executor_job(_load_both)
    return Translator(language, messages, fallback)
