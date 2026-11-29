"""API-Football provider: response parsing and error handling."""

from __future__ import annotations

from datetime import UTC, datetime

import pytest
from pytest_homeassistant_custom_component.test_util.aiohttp import AiohttpClientMocker

from custom_components.soccer_tracker.models import Competition
from custom_components.soccer_tracker.providers import (
    ApiFootballProvider,
    ProviderAuthError,
    ProviderConnectionError,
    ProviderPlanError,
    ProviderRateLimitError,
)
from custom_components.soccer_tracker.providers.api_football import BASE_URL
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession

KICKOFF = datetime(2026, 11, 29, 12, 0, tzinfo=UTC)


def provider(hass: HomeAssistant) -> ApiFootballProvider:
    return ApiFootballProvider(async_get_clientsession(hass), "key")


def fixture_item(status: str = "2H", events: list | None = None) -> dict:
    item = {
        "fixture": {
            "id": 1002,
            "referee": "D. Makkelie",
            "timestamp": int(KICKOFF.timestamp()),
            "venue": {"name": "De Kuip", "city": "Rotterdam"},
            "status": {"short": status, "elapsed": 67, "extra": None},
        },
        "league": {"id": 88, "name": "Eredivisie", "season": 2026, "round": "Regular Season - 14"},
        "teams": {"home": {"id": 209, "name": "Feyenoord"}, "away": {"id": 194, "name": "Ajax"}},
        "goals": {"home": 2, "away": 1},
        "score": {"penalty": {"home": None, "away": None}},
    }
    if events is not None:
        item["events"] = events
    return item


async def test_status_and_quota(hass: HomeAssistant, aioclient_mock: AiohttpClientMocker) -> None:
    aioclient_mock.get(
        f"{BASE_URL}/status",
        json={
            "errors": [],
            "response": {
                "account": {"email": "Me@Example.com"},
                "subscription": {"plan": "Pro", "active": True},
                "requests": {"current": 3, "limit_day": 7500},
            },
        },
        headers={"x-ratelimit-requests-remaining": "7497", "x-ratelimit-requests-limit": "7500"},
    )
    p = provider(hass)
    account = await p.validate()
    assert (account.unique_id, account.plan, account.requests_limit) == ("me@example.com", "Pro", 7500)
    assert p.requests_remaining == 7497


async def test_schedule_and_events(hass: HomeAssistant, aioclient_mock: AiohttpClientMocker) -> None:
    aioclient_mock.get(
        f"{BASE_URL}/leagues",
        json={
            "errors": [],
            "response": [
                {
                    "league": {"id": 88, "name": "Eredivisie"},
                    "seasons": [{"year": 2026, "current": True, "coverage": {"standings": True}}],
                }
            ],
        },
    )
    aioclient_mock.get(f"{BASE_URL}/fixtures?team=209", json={"errors": [], "response": [fixture_item("NS")]})
    schedule = await provider(hass).team_schedule("209")
    assert schedule.competitions[0].key == "88_2026"
    f = schedule.fixtures[0]
    assert (f.id, f.status, f.home.id, f.competition_id) == ("1002", "scheduled", "209", "88")

    aioclient_mock.clear_requests()
    events = [
        {
            "time": {"elapsed": 60, "extra": None},
            "team": {"id": 209, "name": "Feyenoord"},
            "player": {"name": "Q. Timber"},
            "assist": {"name": "I. Hadj Moussa"},
            "type": "subst",
            "detail": "Substitution 1",
        },
        {
            "time": {"elapsed": 33, "extra": None},
            "team": {"id": 194, "name": "Ajax"},
            "player": {"name": "B. Brobbey"},
            "assist": {"name": None},
            "type": "Goal",
            "detail": "Penalty",
        },
    ]
    aioclient_mock.get(
        f"{BASE_URL}/fixtures?ids=1002", json={"errors": [], "response": [fixture_item("2H", events)]}
    )
    [live] = await provider(hass).live_fixtures([f])
    assert live.status == "second_half" and live.elapsed == 67
    sub, goal = live.events
    assert (sub.kind, sub.player, sub.player_out) == ("substitution", "I. Hadj Moussa", "Q. Timber")
    assert (goal.kind, goal.detail, goal.team_id) == ("goal", "penalty", "194")


@pytest.mark.parametrize(
    ("errors", "exc"),
    [
        ({"token": "Error/Missing application key"}, ProviderAuthError),
        ({"requests": "You have reached the request limit for the day"}, ProviderRateLimitError),
        ({"rateLimit": "Too many requests"}, ProviderRateLimitError),
        ({"plan": "Free plans do not have access to this season, try from 2022 to 2024."}, ProviderPlanError),
    ],
)
async def test_errors_in_body(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker, errors: dict, exc: type[Exception]
) -> None:
    aioclient_mock.get(f"{BASE_URL}/teams", json={"errors": errors, "response": []})
    with pytest.raises(exc):
        await provider(hass).search_teams("Feyenoord")


async def test_http_error(hass: HomeAssistant, aioclient_mock: AiohttpClientMocker) -> None:
    aioclient_mock.get(f"{BASE_URL}/standings", status=500)
    with pytest.raises(ProviderConnectionError):
        await provider(hass).standings(Competition(id="88", season=2026, name="Eredivisie"))
