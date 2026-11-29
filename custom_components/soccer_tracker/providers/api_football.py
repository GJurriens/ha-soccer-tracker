"""API-Football (api-sports.io, v3) provider. Paid plan needed for current seasons."""

from __future__ import annotations

import asyncio
from datetime import UTC, datetime
from typing import Any

import aiohttp

from ..const import API_TIMEOUT, PROVIDER_API_FOOTBALL
from ..models import (
    AccountInfo,
    Competition,
    Fixture,
    MatchEvent,
    StandingRow,
    Standings,
    Team,
    TeamRef,
    TeamSchedule,
    to_int,
)
from .base import (
    Provider,
    ProviderAuthError,
    ProviderConnectionError,
    ProviderError,
    ProviderPlanError,
    ProviderRateLimitError,
)

BASE_URL = "https://v3.football.api-sports.io"
MAX_IDS_PER_REQUEST = 20

# API-Football short status -> state key.
STATUS_MAP = {
    "TBD": "scheduled",
    "NS": "scheduled",
    "1H": "first_half",
    "HT": "half_time",
    "2H": "second_half",
    "ET": "extra_time",
    "BT": "break_time",
    "P": "penalties",
    "SUSP": "suspended",
    "INT": "interrupted",
    "LIVE": "live",
    "FT": "finished",
    "AET": "finished_after_extra_time",
    "PEN": "finished_after_penalties",
    "PST": "postponed",
    "CANC": "cancelled",
    "ABD": "abandoned",
    "AWD": "awarded",
    "WO": "walkover",
}


def _detail_key(detail: str | None) -> str:
    return (detail or "").strip().lower().replace(" ", "_") or "unknown"


def parse_team(item: dict[str, Any]) -> Team:
    team = item.get("team") or {}
    return Team(
        id=str(team["id"]),
        name=team.get("name") or str(team["id"]),
        national=bool(team.get("national")),
        logo=team.get("logo"),
        country=team.get("country"),
    )


def parse_competitions(item: dict[str, Any]) -> list[Competition]:
    """Parse one /leagues item; one Competition per current season."""
    league = item.get("league") or {}
    result = []
    for season in item.get("seasons") or []:
        if not season.get("current"):
            continue
        coverage = season.get("coverage") or {}
        result.append(
            Competition(
                id=str(league["id"]),
                season=int(season["year"]),
                name=league.get("name") or str(league["id"]),
                logo=league.get("logo"),
                has_standings=bool(coverage.get("standings")),
            )
        )
    return result


def parse_event(data: dict[str, Any]) -> MatchEvent:
    time = data.get("time") or {}
    team = data.get("team") or {}
    player = (data.get("player") or {}).get("name")
    assist = (data.get("assist") or {}).get("name")
    etype = (data.get("type") or "").lower()
    detail = _detail_key(data.get("detail"))
    if etype == "goal":
        kind = "missed_penalty" if "missed" in detail else "goal"
    elif etype == "subst":
        kind = "substitution"
    elif etype in ("card", "var"):
        kind = etype
    else:
        kind = etype or "unknown"
    if kind == "substitution":
        # API-Football: "player" leaves the pitch, "assist" comes on.
        return MatchEvent(
            kind=kind,
            detail=detail,
            elapsed=to_int(time.get("elapsed")),
            extra=to_int(time.get("extra")),
            team_id=str(team.get("id") or ""),
            team_name=team.get("name") or "?",
            player=assist,
            player_out=player,
        )
    return MatchEvent(
        kind=kind,
        detail=detail,
        elapsed=to_int(time.get("elapsed")),
        extra=to_int(time.get("extra")),
        team_id=str(team.get("id") or ""),
        team_name=team.get("name") or "?",
        player=player,
        assist=assist,
    )


def parse_fixture(item: dict[str, Any]) -> Fixture:
    fixture = item.get("fixture") or {}
    league = item.get("league") or {}
    teams = item.get("teams") or {}
    goals = item.get("goals") or {}
    status = fixture.get("status") or {}
    venue = fixture.get("venue") or {}
    penalty = (item.get("score") or {}).get("penalty") or {}
    timestamp = fixture.get("timestamp")
    if timestamp is not None:
        kickoff = datetime.fromtimestamp(int(timestamp), tz=UTC)
    else:
        kickoff = datetime.fromisoformat(fixture["date"]).astimezone(UTC)
    short = status.get("short") or "NS"
    events = item.get("events")

    def ref(data: dict[str, Any] | None) -> TeamRef:
        data = data or {}
        return TeamRef(id=str(data.get("id") or ""), name=data.get("name") or "?", logo=data.get("logo"))

    return Fixture(
        id=str(fixture["id"]),
        kickoff=kickoff,
        status=STATUS_MAP.get(short, "live"),
        competition_id=str(league.get("id") or ""),
        competition_name=league.get("name") or "?",
        competition_logo=league.get("logo"),
        season=to_int(league.get("season")),
        round=league.get("round"),
        home=ref(teams.get("home")),
        away=ref(teams.get("away")),
        goals_home=to_int(goals.get("home")),
        goals_away=to_int(goals.get("away")),
        penalties_home=to_int(penalty.get("home")),
        penalties_away=to_int(penalty.get("away")),
        elapsed=to_int(status.get("elapsed")),
        extra=to_int(status.get("extra")),
        kickoff_confirmed=short != "TBD",
        venue=venue.get("name"),
        city=venue.get("city"),
        referee=fixture.get("referee"),
        events=tuple(parse_event(e) for e in events) if events is not None else None,
    )


def parse_standings(item: dict[str, Any]) -> Standings:
    league = item.get("league") or {}

    def row(data: dict[str, Any]) -> StandingRow:
        team = data.get("team") or {}
        overall = data.get("all") or {}
        goals = overall.get("goals") or {}
        return StandingRow(
            rank=int(data.get("rank") or 0),
            team_id=str(team.get("id") or ""),
            team_name=team.get("name") or "?",
            team_logo=team.get("logo"),
            points=int(data.get("points") or 0),
            played=int(overall.get("played") or 0),
            won=int(overall.get("win") or 0),
            drawn=int(overall.get("draw") or 0),
            lost=int(overall.get("lose") or 0),
            goals_for=int(goals.get("for") or 0),
            goals_against=int(goals.get("against") or 0),
            goal_difference=int(data.get("goalsDiff") or 0),
            form=data.get("form"),
            group=data.get("group"),
            description=data.get("description"),
        )

    return Standings(
        competition_id=str(league["id"]),
        season=to_int(league.get("season")),
        name=league.get("name") or str(league["id"]),
        logo=league.get("logo"),
        groups=tuple(tuple(row(r) for r in group) for group in league.get("standings") or []),
    )


def raise_for_errors(errors: Any) -> None:
    """API-Football reports most errors with HTTP 200 and an `errors` field."""
    if not errors:
        return
    if isinstance(errors, list):
        errors = {str(i): e for i, e in enumerate(errors)}
    if not isinstance(errors, dict):
        raise ProviderError(str(errors))
    message = "; ".join(f"{k}: {v}" for k, v in errors.items())
    keys = {k.lower() for k in errors}
    if "token" in keys or "access" in keys:
        raise ProviderAuthError(message)
    if "requests" in keys:
        raise ProviderRateLimitError(message, daily=True)
    if "ratelimit" in keys:
        raise ProviderRateLimitError(message, daily=False)
    if "plan" in keys:
        raise ProviderPlanError(message)
    raise ProviderError(message)


class ApiFootballProvider(Provider):
    """API-Football v3."""

    name = PROVIDER_API_FOOTBALL
    has_quota = True

    def __init__(self, session: aiohttp.ClientSession, api_key: str) -> None:
        super().__init__()
        self._session = session
        self._api_key = api_key

    async def _get(self, path: str, params: dict[str, Any] | None = None) -> Any:
        headers = {"x-apisports-key": self._api_key, "Accept": "application/json"}
        self.request_count += 1
        try:
            async with asyncio.timeout(API_TIMEOUT):
                resp = await self._session.get(f"{BASE_URL}/{path}", params=params, headers=headers)
                self._read_quota(resp.headers)
                if resp.status in (401, 403):
                    raise ProviderAuthError(f"HTTP {resp.status}")
                if resp.status == 429:
                    raise ProviderRateLimitError("HTTP 429", daily=False)
                if resp.status >= 400:
                    raise ProviderConnectionError(f"HTTP {resp.status} for {path}")
                body = await resp.json(content_type=None)
        except (TimeoutError, aiohttp.ClientError) as err:
            raise ProviderConnectionError(f"Error requesting {path}: {err}") from err
        if not isinstance(body, dict):
            raise ProviderConnectionError(f"Unexpected response for {path}")
        raise_for_errors(body.get("errors"))
        return body.get("response")

    def _read_quota(self, headers: Any) -> None:
        remaining = to_int(headers.get("x-ratelimit-requests-remaining"))
        limit = to_int(headers.get("x-ratelimit-requests-limit"))
        if remaining is not None:
            self.requests_remaining = remaining
        if limit is not None:
            self.requests_limit = limit

    async def validate(self) -> AccountInfo:
        data = await self._get("status")
        if isinstance(data, list):  # empty list on some error paths
            data = data[0] if data else {}
        data = data or {}
        subscription = data.get("subscription") or {}
        if subscription and not subscription.get("active", True):
            raise ProviderPlanError("subscription inactive")
        return AccountInfo(
            unique_id=((data.get("account") or {}).get("email") or "").strip().lower(),
            plan=subscription.get("plan"),
            requests_limit=to_int((data.get("requests") or {}).get("limit_day")),
        )

    async def search_teams(self, query: str) -> list[Team]:
        return [parse_team(item) for item in await self._get("teams", {"search": query}) or []]

    async def team_schedule(self, team_id: str) -> TeamSchedule:
        competitions: list[Competition] = []
        for item in await self._get("leagues", {"team": team_id, "current": "true"}) or []:
            competitions.extend(parse_competitions(item))
        seasons = sorted({c.season for c in competitions if c.season is not None})
        if not seasons:
            seasons = [datetime.now(UTC).year]
        fixtures: dict[str, Fixture] = {}
        for season in seasons:
            for item in await self._get("fixtures", {"team": team_id, "season": season}) or []:
                fixture = parse_fixture(item)
                fixtures[fixture.id] = fixture
        return TeamSchedule(competitions, sorted(fixtures.values(), key=lambda f: f.kickoff))

    async def live_fixtures(self, fixtures: list[Fixture]) -> list[Fixture]:
        ids = [f.id for f in fixtures]
        result: list[Fixture] = []
        for start in range(0, len(ids), MAX_IDS_PER_REQUEST):
            chunk = ids[start : start + MAX_IDS_PER_REQUEST]
            data = await self._get("fixtures", {"ids": "-".join(chunk)})
            result.extend(parse_fixture(item) for item in data or [])
        return result

    async def standings(self, competition: Competition) -> Standings | None:
        data = await self._get("standings", {"league": competition.id, "season": competition.season})
        if not data:
            return None
        return parse_standings(data[0])
