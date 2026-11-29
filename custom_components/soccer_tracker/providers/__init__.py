"""Data providers for Soccer Tracker."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

import aiohttp

from homeassistant.const import CONF_API_KEY

from ..const import CONF_PROVIDER, PROVIDER_API_FOOTBALL, PROVIDER_ESPN
from .api_football import ApiFootballProvider
from .base import (
    Provider,
    ProviderAuthError,
    ProviderConnectionError,
    ProviderError,
    ProviderPlanError,
    ProviderRateLimitError,
)
from .espn import EspnProvider

__all__ = [
    "ApiFootballProvider",
    "EspnProvider",
    "Provider",
    "ProviderAuthError",
    "ProviderConnectionError",
    "ProviderError",
    "ProviderPlanError",
    "ProviderRateLimitError",
    "create_provider",
]


def create_provider(session: aiohttp.ClientSession, data: Mapping[str, Any]) -> Provider:
    """Create the provider described by config entry data."""
    provider = data.get(CONF_PROVIDER, PROVIDER_API_FOOTBALL)
    if provider == PROVIDER_ESPN:
        return EspnProvider(session)
    if provider == PROVIDER_API_FOOTBALL:
        return ApiFootballProvider(session, data[CONF_API_KEY])
    raise ValueError(f"Unknown provider {provider}")
