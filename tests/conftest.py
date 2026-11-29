"""Fixtures for Soccer Tracker tests."""

from __future__ import annotations

from collections.abc import Generator
from datetime import datetime, timedelta
from unittest.mock import patch

import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.soccer_tracker.const import (
    CONF_LANGUAGE,
    CONF_LIVE_INTERVAL,
    CONF_PREMATCH_WINDOW,
    CONF_PROVIDER,
    DOMAIN,
    PROVIDER_ESPN,
    SUBENTRY_TYPE_TEAM,
)
from custom_components.soccer_tracker.models import TeamSchedule
from homeassistant.config_entries import ConfigSubentryData
from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util

from .helpers import AJAX, EREDIVISIE, FEYENOORD, VITESSE, FakeProvider, fixture, table

NOW = datetime(2026, 11, 29, 12, 0, tzinfo=dt_util.UTC)
KICKOFF = NOW + timedelta(minutes=10)
MATCH = fixture("1002", KICKOFF, FEYENOORD, AJAX)


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(enable_custom_integrations: None) -> Generator[None]:
    yield


def _populate(provider: FakeProvider) -> FakeProvider:
    provider.schedules[FEYENOORD.id] = TeamSchedule(
        competitions=[EREDIVISIE],
        fixtures=[
            fixture("1001", NOW - timedelta(days=7), VITESSE, FEYENOORD, status="finished", goals=(0, 3)),
            MATCH,
            fixture("1003", NOW + timedelta(days=7), AJAX, FEYENOORD, kickoff_confirmed=False),
        ],
    )
    provider.live[MATCH.id] = MATCH
    provider.tables[EREDIVISIE.key] = table(EREDIVISIE, [(AJAX, 31), (FEYENOORD, 29)])
    return provider


def _patch(provider: FakeProvider):
    return (
        patch("custom_components.soccer_tracker.create_provider", return_value=provider),
        patch("custom_components.soccer_tracker.config_flow.create_provider", return_value=provider),
    )


@pytest.fixture
def fake_provider() -> Generator[FakeProvider]:
    provider = _populate(FakeProvider())
    p1, p2 = _patch(provider)
    with p1, p2:
        yield provider


@pytest.fixture
def fake_quota_provider() -> Generator[FakeProvider]:
    provider = _populate(FakeProvider(has_quota=True))
    provider.account = provider.account.__class__(
        unique_id="test@example.com", plan="Pro", requests_limit=7500
    )
    p1, p2 = _patch(provider)
    with p1, p2:
        yield provider


@pytest.fixture
def config_entry() -> MockConfigEntry:
    return MockConfigEntry(
        domain=DOMAIN,
        version=2,
        title="ESPN",
        unique_id=PROVIDER_ESPN,
        data={CONF_PROVIDER: PROVIDER_ESPN},
        options={CONF_LANGUAGE: "nl", CONF_LIVE_INTERVAL: 15, CONF_PREMATCH_WINDOW: 15},
        subentries_data=[
            ConfigSubentryData(
                data={
                    "team_id": FEYENOORD.id,
                    "team_name": "Feyenoord",
                    "team_country": None,
                    "national": False,
                    "logo": FEYENOORD.logo,
                },
                subentry_type=SUBENTRY_TYPE_TEAM,
                title="Feyenoord",
                unique_id=FEYENOORD.id,
            )
        ],
    )


async def setup_entry(hass: HomeAssistant, entry: MockConfigEntry) -> None:
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
