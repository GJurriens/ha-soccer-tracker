"""Test helpers: a fake provider and model builders."""

from __future__ import annotations

from dataclasses import replace
from datetime import datetime
from typing import Any

from custom_components.soccer_tracker.models import (
    AccountInfo,
    Competition,
    Fixture,
    MatchEvent,
    StandingRow,
    Standings,
    Team,
    TeamRef,
    TeamSchedule,
)
from custom_components.soccer_tracker.providers.base import Provider

FEYENOORD = TeamRef("142", "Feyenoord", "https://a.espncdn.com/i/teamlogos/soccer/500/142.png")
AJAX = TeamRef("139", "Ajax", "https://a.espncdn.com/i/teamlogos/soccer/500/139.png")
VITESSE = TeamRef("154", "Vitesse", "https://a.espncdn.com/i/teamlogos/soccer/500/154.png")
NETHERLANDS = TeamRef("449", "Netherlands", None)
EREDIVISIE = Competition(id="ned.1", season=2026, name="Eredivisie")
KKD = Competition(id="ned.2", season=2026, name="Keuken Kampioen Divisie")


def fixture(
    fixture_id: str,
    kickoff: datetime,
    home: TeamRef,
    away: TeamRef,
    *,
    status: str = "scheduled",
    elapsed: int | None = None,
    goals: tuple[int | None, int | None] = (None, None),
    events: list[MatchEvent] | None = None,
    competition: Competition = EREDIVISIE,
    kickoff_confirmed: bool = True,
) -> Fixture:
    return Fixture(
        id=fixture_id,
        kickoff=kickoff,
        status=status,
        competition_id=competition.id,
        competition_name=competition.name,
        season=competition.season,
        round="Regular Season - 14",
        home=home,
        away=away,
        goals_home=goals[0],
        goals_away=goals[1],
        elapsed=elapsed,
        kickoff_confirmed=kickoff_confirmed,
        venue="Stadion Feijenoord",
        city="Rotterdam",
        referee="Danny Makkelie",
        events=tuple(events) if events is not None else None,
    )


def event(
    kind: str,
    detail: str,
    team: TeamRef,
    minute: int,
    player: str,
    *,
    assist: str | None = None,
    player_out: str | None = None,
    event_id: str | None = None,
) -> MatchEvent:
    return MatchEvent(
        id=event_id,
        kind=kind,
        detail=detail,
        elapsed=minute,
        extra=None,
        team_id=team.id,
        team_name=team.name,
        player=player,
        assist=assist,
        player_out=player_out,
    )


def table(competition: Competition, rows: list[tuple[TeamRef, int]]) -> Standings:
    return Standings(
        competition_id=competition.id,
        season=competition.season,
        name=competition.name,
        groups=(
            tuple(
                StandingRow(
                    rank=rank,
                    team_id=team.id,
                    team_name=team.name,
                    points=points,
                    played=13,
                    won=9,
                    drawn=2,
                    lost=2,
                    goals_for=30,
                    goals_against=12,
                    goal_difference=18,
                    form="WWDLW",
                    group=competition.name,
                )
                for rank, (team, points) in enumerate(rows, start=1)
            ),
        ),
    )


class FakeProvider(Provider):
    """In-memory provider; tests set the attributes."""

    name = "espn"

    def __init__(self, has_quota: bool = False) -> None:
        super().__init__()
        self.has_quota = has_quota
        if has_quota:
            self.name = "api_football"
            self.requests_remaining = 7400
            self.requests_limit = 7500
        self.account = AccountInfo(unique_id="espn")
        self.search: dict[str, list[Team]] = {
            "Feyenoord": [Team("142", "Feyenoord Rotterdam", False, league="Dutch Eredivisie")],
            "Netherlands": [
                Team("449", "Netherlands", True, league="UEFA Nations League"),
                Team("11627", "Netherlands U21", True, league="uefa.euro_u21_qual"),
            ],
        }
        self.schedules: dict[str, TeamSchedule] = {}
        self.live: dict[str, Fixture] = {}
        self.tables: dict[str, Standings] = {}
        self.live_calls: list[list[str]] = []
        self.fail_with: Exception | None = None

    def _check(self) -> None:
        self.request_count += 1
        if self.fail_with is not None:
            raise self.fail_with

    async def validate(self) -> AccountInfo:
        self._check()
        return self.account

    async def search_teams(self, query: str) -> list[Team]:
        self._check()
        return list(self.search.get(query, []))

    async def team_schedule(self, team_id: str) -> TeamSchedule:
        self._check()
        schedule = self.schedules.get(team_id, TeamSchedule())
        return TeamSchedule(list(schedule.competitions), list(schedule.fixtures))

    async def live_fixtures(self, fixtures: list[Fixture]) -> list[Fixture]:
        self._check()
        self.live_calls.append([f.id for f in fixtures])
        return [self.live[f.id] for f in fixtures if f.id in self.live]

    async def standings(self, competition: Competition) -> Standings | None:
        self._check()
        return self.tables.get(competition.key)

    def set_live(self, fixture_obj: Fixture, **changes: Any) -> None:
        self.live[fixture_obj.id] = replace(fixture_obj, **changes)
