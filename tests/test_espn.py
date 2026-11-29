"""ESPN provider, tested against trimmed real ESPN responses (tests/fixtures/espn)."""

from __future__ import annotations

from datetime import UTC, datetime
import json
from pathlib import Path

import pytest
from pytest_homeassistant_custom_component.test_util.aiohttp import AiohttpClientMocker

from custom_components.soccer_tracker.models import Competition, Fixture, TeamRef
from custom_components.soccer_tracker.providers import EspnProvider, ProviderConnectionError
from custom_components.soccer_tracker.providers.espn import (
    SEARCH,
    SITE,
    STANDINGS,
    is_national_league,
    map_status,
    parse_clock,
    parse_key_events,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession

FIXTURES = Path(__file__).parent / "fixtures" / "espn"


def load(name: str) -> dict:
    return json.loads((FIXTURES / name).read_text())


def provider(hass: HomeAssistant) -> EspnProvider:
    return EspnProvider(async_get_clientsession(hass))


@pytest.mark.parametrize(
    ("text", "expected"),
    [("37'", (37, None)), ("90'+4'", (90, 4)), ("45'+1'", (45, 1)), ("0'", (0, None)), ("", (None, None))],
)
def test_parse_clock(text: str, expected: tuple) -> None:
    assert parse_clock(text) == expected


@pytest.mark.parametrize(
    ("name", "state", "expected"),
    [
        ("STATUS_SCHEDULED", "pre", "scheduled"),
        ("STATUS_FIRST_HALF", "in", "first_half"),
        ("STATUS_HALFTIME", "in", "half_time"),
        ("STATUS_SECOND_HALF", "in", "second_half"),
        ("STATUS_FULL_TIME", "post", "finished"),
        ("STATUS_FINAL_PEN", "post", "finished_after_penalties"),
        ("STATUS_FINAL_AET", "post", "finished_after_extra_time"),
        ("STATUS_POSTPONED", "post", "postponed"),
        ("STATUS_DELAYED", "pre", "scheduled"),
        ("STATUS_SOMETHING_NEW", "in", "live"),
        ("STATUS_SOMETHING_NEW", "post", "finished"),
    ],
)
def test_map_status(name: str, state: str, expected: str) -> None:
    assert map_status({"name": name, "state": state}) == expected


def test_national_league_detection() -> None:
    assert is_national_league("uefa.nations")
    assert is_national_league("fifa.wworldq.uefa")
    assert is_national_league("uefa.euro_u21_qual")
    assert not is_national_league("ned.1")
    assert not is_national_league("ned.w.1")
    assert not is_national_league("uefa.champions")


def test_key_events_real_match() -> None:
    """Tunisia 1-3 Netherlands (World Cup 2026), with an own goal and substitutions."""
    events = parse_key_events(load("summary_own_goal.json"))
    goals = [e for e in events if e.kind == "goal"]
    assert [(e.detail, e.team_name, e.player, e.elapsed) for e in goals] == [
        ("own_goal", "Netherlands", "Ellyes Skhiri", 3),
        ("normal_goal", "Netherlands", "Brian Brobbey", 7),
        ("header", "Tunisia", "Hazem Mastouri", 54),
        ("header", "Netherlands", "Jan Paul van Hecke", 62),
    ]
    assert goals[1].assist == "Virgil van Dijk"
    sub = next(e for e in events if e.kind == "substitution" and e.team_name == "Netherlands")
    # Commentary: "Koopmeiners replaces Frenkie de Jong".
    assert (sub.player, sub.player_out, sub.elapsed) == ("Teun Koopmeiners", "Frenkie de Jong", 72)
    assert all(e.id for e in events)
    assert len({e.id for e in events}) == len(events)
    # Kick-off, half time, delays etc. are not match events.
    assert {e.kind for e in events} <= {"goal", "card", "substitution", "missed_penalty", "var"}


async def test_search(hass: HomeAssistant, aioclient_mock: AiohttpClientMocker) -> None:
    aioclient_mock.get(SEARCH, json=load("search_netherlands.json"))
    aioclient_mock.get(
        f"{SITE}/all/teams/449",
        json={"team": {"id": "449", "defaultLeague": {"name": "UEFA Nations League"}}},
    )
    aioclient_mock.get(f"{SITE}/all/teams/11627", json={"team": {"id": "11627"}})
    aioclient_mock.get(f"{SITE}/all/teams/7151", json={"team": {}})
    aioclient_mock.get(f"{SITE}/all/teams/130905", json={"team": {}})
    aioclient_mock.get(f"{SITE}/all/teams/18304", json={"team": {}})
    teams = await provider(hass).search_teams("netherlands")
    men = next(t for t in teams if t.id == "449")
    assert men.name == "Netherlands" and men.national
    assert men.label == "Netherlands (UEFA Nations League)"
    assert all(t.national for t in teams)


async def test_search_club(hass: HomeAssistant, aioclient_mock: AiohttpClientMocker) -> None:
    aioclient_mock.get(SEARCH, json=load("search_feyenoord.json"))
    aioclient_mock.get(
        f"{SITE}/all/teams/142", json={"team": {"id": "142", "defaultLeague": {"name": "Dutch Eredivisie"}}}
    )
    aioclient_mock.get(f"{SITE}/all/teams/20984", status=404)
    aioclient_mock.get(f"{SITE}/all/teams/130898", json={"team": {}})
    teams = await provider(hass).search_teams("feyenoord")
    first = teams[0]
    assert (first.id, first.name, first.national, first.label) == (
        "142",
        "Feyenoord Rotterdam",
        False,
        "Feyenoord Rotterdam (Dutch Eredivisie)",
    )
    assert first.logo.endswith("/142.png")
    # A failing detail lookup still returns the team, labelled with its league slug.
    assert next(t for t in teams if t.id == "20984").label == "Feyenoord Rotterdam (ned.w.1)"


async def test_team_schedule(hass: HomeAssistant, aioclient_mock: AiohttpClientMocker) -> None:
    aioclient_mock.get(
        f"{SITE}/all/teams/154/schedule?fixture=true", json=load("schedule_vitesse_fixtures.json")
    )
    aioclient_mock.get(f"{SITE}/all/teams/154/schedule", json=load("schedule_vitesse_results.json"))
    schedule = await provider(hass).team_schedule("154")

    assert [f.kickoff for f in schedule.fixtures] == sorted(f.kickoff for f in schedule.fixtures)
    upcoming = next(f for f in schedule.fixtures if f.id == "401876066")
    assert upcoming.kickoff == datetime(2026, 12, 4, 19, 0, tzinfo=UTC)
    assert upcoming.status == "scheduled"
    assert (upcoming.home.name, upcoming.away.name) == ("Vitesse", "VVV-Venlo")
    assert (upcoming.venue, upcoming.city) == ("GelreDome", "Arnhem")
    assert (upcoming.competition_id, upcoming.competition_name, upcoming.season) == (
        "ned.2",
        "Keuken Kampioen Divisie",
        2026,
    )
    assert upcoming.goals_home is None

    played = [f for f in schedule.fixtures if f.is_finished]
    assert played and all(f.goals_home is not None for f in played)
    keys = {c.key for c in schedule.competitions}
    assert "ned.2_2026" in keys
    assert "ned.cup_2026" in keys


async def test_standings(hass: HomeAssistant, aioclient_mock: AiohttpClientMocker) -> None:
    aioclient_mock.get(f"{STANDINGS}/ned.1/standings", json=load("standings_eredivisie.json"))
    competition = Competition(id="ned.1", season=2026, name="Eredivisie")
    standings = await provider(hass).standings(competition)
    psv = standings.row_of("148")
    assert (psv.rank, psv.points, psv.played, psv.won, psv.drawn, psv.lost) == (1, 32, 14, 10, 2, 2)
    assert (psv.goals_for, psv.goals_against, psv.goal_difference) == (48, 16, 32)
    assert psv.description == "Champions League"
    assert standings.row_of("139") is not None
    assert aioclient_mock.mock_calls[0][1].query["season"] == "2026"


async def test_cup_without_table(hass: HomeAssistant, aioclient_mock: AiohttpClientMocker) -> None:
    aioclient_mock.get(f"{STANDINGS}/ned.cup/standings", json={"name": "Dutch KNVB Beker", "seasons": []})
    assert await provider(hass).standings(Competition(id="ned.cup", season=2026, name="KNVB Beker")) is None


async def test_live_fixture(hass: HomeAssistant, aioclient_mock: AiohttpClientMocker) -> None:
    """Scoreboard gives status/score/clock, summary gives the events."""
    known = Fixture(
        id="401882794",
        kickoff=datetime(2026, 11, 29, 15, 15, tzinfo=UTC),
        status="scheduled",
        competition_id="esp.1",
        competition_name="LALIGA",
        home=TeamRef("x", "Deportivo"),
        away=TeamRef("83", "Barcelona"),
    )
    aioclient_mock.get(f"{SITE}/esp.1/scoreboard?dates=20261129", json=load("scoreboard_live.json"))
    events_only = {"keyEvents": load("summary_own_goal.json")["keyEvents"]}
    aioclient_mock.get(f"{SITE}/esp.1/summary?event=401882794", json=events_only)
    [live] = await provider(hass).live_fixtures([known])
    assert live.status == "first_half"
    assert (live.goals_home, live.goals_away) == (1, 1)
    assert live.elapsed == 21
    assert live.competition_name == "LALIGA"  # kept from the schedule
    assert live.events and live.events[0].detail == "own_goal"


async def test_live_score_from_summary_clock_from_scoreboard(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
) -> None:
    """The summary has the newest score; the scoreboard the clock."""
    board = load("scoreboard_live.json")  # 1-1 in the 21st minute
    summary = load("summary_own_goal.json")
    comp = summary["header"]["competitions"][0]
    comp["status"] = {"type": {"name": "STATUS_FIRST_HALF", "state": "in"}}
    comp["competitors"][0]["score"], comp["competitors"][1]["score"] = "1", "2"
    summary["header"]["id"] = "401882794"
    known = Fixture(
        id="401882794",
        kickoff=datetime(2026, 11, 29, 15, 15, tzinfo=UTC),
        status="scheduled",
        competition_id="esp.1",
        competition_name="LALIGA",
        home=TeamRef("x", "Deportivo"),
        away=TeamRef("83", "Barcelona"),
    )
    aioclient_mock.get(f"{SITE}/esp.1/scoreboard?dates=20261129", json=board)
    aioclient_mock.get(f"{SITE}/esp.1/summary?event=401882794", json=summary)
    [live] = await provider(hass).live_fixtures([known])
    assert (live.status, live.goals_home, live.goals_away, live.elapsed) == ("first_half", 1, 2, 21)


async def test_live_falls_back_to_summary(hass: HomeAssistant, aioclient_mock: AiohttpClientMocker) -> None:
    known = Fixture(
        id="760472",
        kickoff=datetime(2026, 6, 20, 18, 0, tzinfo=UTC),
        status="second_half",
        competition_id="fifa.world",
        competition_name="FIFA World Cup",
        home=TeamRef("659", "Tunisia"),
        away=TeamRef("449", "Netherlands"),
    )
    aioclient_mock.get(f"{SITE}/fifa.world/scoreboard", json={"events": []})
    aioclient_mock.get(f"{SITE}/fifa.world/summary?event=760472", json=load("summary_own_goal.json"))
    [live] = await provider(hass).live_fixtures([known])
    assert live.status == "finished"
    assert (live.goals_home, live.goals_away) == (1, 3)


async def test_connection_error(hass: HomeAssistant, aioclient_mock: AiohttpClientMocker) -> None:
    aioclient_mock.get(f"{SITE}/all/teams/154/schedule", status=500)
    with pytest.raises(ProviderConnectionError):
        await provider(hass).team_schedule("154")
