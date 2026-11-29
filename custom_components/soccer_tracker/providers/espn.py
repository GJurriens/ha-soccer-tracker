"""ESPN provider (free, no account).

Uses the public JSON endpoints behind espn.com. They are not officially
documented or supported by ESPN and can change without notice.

Endpoints:
* search:   site.web.api.espn.com/apis/common/v3/search?type=team&sport=soccer
* team:     site.api.espn.com/apis/site/v2/sports/soccer/all/teams/{id}
* schedule: .../all/teams/{id}/schedule (results) and ?fixture=true (upcoming)
* live:     .../{league}/scoreboard?dates=YYYYMMDD (status, score, clock) and
            .../{league}/summary?event={id} (key events)
* tables:   site.api.espn.com/apis/v2/sports/soccer/{league}/standings
"""

from __future__ import annotations

import asyncio
from dataclasses import replace
from datetime import datetime
import logging
import re
from typing import Any
from zoneinfo import ZoneInfo

import aiohttp

from ..const import API_TIMEOUT, PROVIDER_ESPN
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
from .base import Provider, ProviderConnectionError, ProviderRateLimitError

_LOGGER = logging.getLogger(__name__)

SITE = "https://site.api.espn.com/apis/site/v2/sports/soccer"
STANDINGS = "https://site.api.espn.com/apis/v2/sports/soccer"
SEARCH = "https://site.web.api.espn.com/apis/common/v3/search"
MAX_SEARCH_RESULTS = 10
# ESPN's scoreboard uses US Eastern dates.
ESPN_TZ = ZoneInfo("America/New_York")

# Default competitions of national teams start with one of these.
NATIONAL_LEAGUE_PREFIXES = (
    "fifa.world",
    "fifa.wworld",
    "fifa.friendly",
    "fifa.w.friendly",
    "fifa.olympics",
    "uefa.nations",
    "uefa.euro",
    "uefa.weuro",
    "conmebol.america",
    "concacaf.gold",
    "concacaf.nations",
    "caf.nations",
    "afc.asian",
)

STATUS_MAP = {
    "STATUS_SCHEDULED": "scheduled",
    "STATUS_FIRST_HALF": "first_half",
    "STATUS_HALFTIME": "half_time",
    "STATUS_SECOND_HALF": "second_half",
    "STATUS_IN_PROGRESS": "live",
    "STATUS_END_OF_REGULATION": "break_time",
    "STATUS_OVERTIME": "extra_time",
    "STATUS_FIRST_HALF_EXTRA_TIME": "extra_time",
    "STATUS_HALFTIME_ET": "extra_time",
    "STATUS_SECOND_HALF_EXTRA_TIME": "extra_time",
    "STATUS_END_OF_EXTRATIME": "break_time",
    "STATUS_SHOOTOUT": "penalties",
    "STATUS_FULL_TIME": "finished",
    "STATUS_FINAL": "finished",
    "STATUS_FINAL_AET": "finished_after_extra_time",
    "STATUS_FINAL_PEN": "finished_after_penalties",
    "STATUS_POSTPONED": "postponed",
    "STATUS_CANCELED": "cancelled",
    "STATUS_CANCELLED": "cancelled",
    "STATUS_ABANDONED": "abandoned",
    "STATUS_SUSPENDED": "suspended",
    "STATUS_FORFEIT": "awarded",
}

_CLOCK_RE = re.compile(r"(\d+)'?(?:\s*\+\s*(\d+)'?)?")


def parse_clock(text: str | None) -> tuple[int | None, int | None]:
    """Parse "90'+4'" into (90, 4) and "37'" into (37, None)."""
    if not text:
        return None, None
    match = _CLOCK_RE.search(text)
    if not match:
        return None, None
    return int(match.group(1)), (int(match.group(2)) if match.group(2) else None)


def map_status(status_type: dict[str, Any]) -> str:
    """Map an ESPN status type to a state key."""
    name = (status_type.get("name") or "").upper()
    state = status_type.get("state")
    if name in STATUS_MAP:
        return STATUS_MAP[name]
    if name == "STATUS_DELAYED":
        return "interrupted" if state == "in" else "scheduled"
    if "POSTPON" in name:
        return "postponed"
    if "CANCEL" in name:
        return "cancelled"
    if "ABANDON" in name:
        return "abandoned"
    _LOGGER.debug("Unknown ESPN status %s (%s)", name, state)
    if state == "in":
        return "live"
    if state == "post":
        return "finished"
    return "scheduled"


def is_national_league(slug: str | None) -> bool:
    return bool(slug) and slug.startswith(NATIONAL_LEAGUE_PREFIXES)


def _logo(team: dict[str, Any]) -> str | None:
    logos = team.get("logos") or []
    if logos:
        return logos[0].get("href")
    return team.get("logo")


def _score(value: Any) -> int | None:
    if isinstance(value, dict):
        return to_int(value.get("value", value.get("displayValue")))
    return to_int(value)


def _sides(competitors: list[dict[str, Any]]) -> tuple[dict[str, Any], dict[str, Any]]:
    home = next(
        (c for c in competitors if c.get("homeAway") == "home"), competitors[0] if competitors else {}
    )
    away = next(
        (c for c in competitors if c.get("homeAway") == "away"), competitors[-1] if competitors else {}
    )
    return home, away


def _ref(competitor: dict[str, Any]) -> TeamRef:
    team = competitor.get("team") or {}
    return TeamRef(
        id=str(team.get("id") or competitor.get("id") or ""),
        name=team.get("displayName") or team.get("name") or "?",
        logo=_logo(team),
    )


def parse_schedule_event(event: dict[str, Any]) -> Fixture:
    """Parse an event from a team schedule or a scoreboard."""
    comp = (event.get("competitions") or [{}])[0]
    status = comp.get("status") or event.get("status") or {}
    league = event.get("league") or {}
    season = event.get("season") or {}
    venue = comp.get("venue") or {}
    home, away = _sides(comp.get("competitors") or [])
    state = map_status(status.get("type") or {})
    elapsed, extra = parse_clock(status.get("displayClock")) if state not in ("scheduled",) else (None, None)
    started = state != "scheduled" and state not in ("postponed", "cancelled")
    return Fixture(
        id=str(event["id"]),
        kickoff=datetime.fromisoformat((comp.get("date") or event["date"]).replace("Z", "+00:00")),
        status=state,
        competition_id=league.get("slug") or "",
        competition_name=league.get("shortName") or league.get("abbreviation") or league.get("name") or "?",
        competition_logo=_logo(league),
        season=to_int(season.get("year")),
        home=_ref(home),
        away=_ref(away),
        goals_home=_score(home.get("score")) if started else None,
        goals_away=_score(away.get("score")) if started else None,
        penalties_home=to_int(home.get("shootoutScore")),
        penalties_away=to_int(away.get("shootoutScore")),
        elapsed=elapsed,
        extra=extra,
        kickoff_confirmed=bool(comp.get("timeValid", event.get("timeValid", True))),
        venue=venue.get("fullName"),
        city=(venue.get("address") or {}).get("city"),
    )


def _event_kind(type_key: str) -> tuple[str, str] | None:
    """Map an ESPN key event type (e.g. goal---header) to (kind, detail)."""
    t = type_key.lower()
    if t.startswith("own-goal"):
        return "goal", "own_goal"
    if t.startswith("penalty"):
        if "scored" in t:
            return "goal", "penalty"
        return "missed_penalty", "missed_penalty"
    if t.startswith("goal"):
        detail = t.split("---", 1)[1].replace("-", "_") if "---" in t else "normal_goal"
        return "goal", detail
    if "red" in t and "card" in t:
        return "card", "red_card"
    if "yellow" in t and "card" in t:
        return "card", "yellow_card"
    if t.startswith("substitution"):
        return "substitution", "substitution"
    if t.startswith("var"):
        detail = t.split("---", 1)[1].replace("-", "_") if "---" in t else "var"
        return "var", detail
    return None


def parse_key_events(summary: dict[str, Any]) -> tuple[MatchEvent, ...]:
    events: list[MatchEvent] = []
    seen: set[str] = set()
    for item in summary.get("keyEvents") or []:
        mapped = _event_kind((item.get("type") or {}).get("type") or "")
        event_id = str(item.get("id") or "")
        if mapped is None or (event_id and event_id in seen):
            continue
        seen.add(event_id)
        kind, detail = mapped
        names = [(p.get("athlete") or {}).get("displayName") for p in item.get("participants") or []]
        team = item.get("team") or {}
        elapsed, extra = parse_clock((item.get("clock") or {}).get("displayValue"))
        first = names[0] if names else None
        second = names[1] if len(names) > 1 else None
        events.append(
            MatchEvent(
                id=event_id or None,
                kind=kind,
                detail=detail,
                elapsed=elapsed,
                extra=extra,
                team_id=str(team.get("id") or ""),
                team_name=team.get("displayName") or "?",
                player=first,
                assist=second if kind == "goal" else None,
                # ESPN: substitution participants are [coming on, going off].
                player_out=second if kind == "substitution" else None,
            )
        )
    return tuple(events)


def parse_standings(data: dict[str, Any], competition: Competition) -> Standings | None:
    groups = []
    for child in data.get("children") or []:
        rows = []
        for entry in (child.get("standings") or {}).get("entries") or []:
            team = entry.get("team") or {}
            stats = {s.get("name"): s for s in entry.get("stats") or []}

            def stat(name: str, _stats: dict[str, Any] = stats) -> int:
                item = _stats.get(name) or {}
                return to_int(item.get("value", item.get("displayValue"))) or 0

            rows.append(
                StandingRow(
                    rank=stat("rank"),
                    team_id=str(team.get("id") or ""),
                    team_name=team.get("displayName") or "?",
                    team_logo=_logo(team),
                    points=stat("points"),
                    played=stat("gamesPlayed"),
                    won=stat("wins"),
                    drawn=stat("ties"),
                    lost=stat("losses"),
                    goals_for=stat("pointsFor"),
                    goals_against=stat("pointsAgainst"),
                    goal_difference=stat("pointDifferential"),
                    group=child.get("name"),
                    description=(entry.get("note") or {}).get("description"),
                )
            )
        if rows:
            groups.append(tuple(sorted(rows, key=lambda r: r.rank)))
    if not groups:
        return None
    return Standings(
        competition_id=competition.id,
        season=competition.season,
        name=competition.name,
        logo=competition.logo,
        groups=tuple(groups),
    )


class EspnProvider(Provider):
    """ESPN public JSON endpoints."""

    name = PROVIDER_ESPN

    def __init__(self, session: aiohttp.ClientSession) -> None:
        super().__init__()
        self._session = session

    async def _get(self, url: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
        self.request_count += 1
        try:
            async with asyncio.timeout(API_TIMEOUT):
                resp = await self._session.get(url, params=params, headers={"Accept": "application/json"})
                if resp.status == 429:
                    raise ProviderRateLimitError("HTTP 429", daily=False)
                if resp.status >= 400:
                    raise ProviderConnectionError(f"HTTP {resp.status} for {url}")
                body = await resp.json(content_type=None)
        except (TimeoutError, aiohttp.ClientError, ValueError) as err:
            raise ProviderConnectionError(f"Error requesting {url}: {err}") from err
        if not isinstance(body, dict):
            raise ProviderConnectionError(f"Unexpected response for {url}")
        return body

    async def validate(self) -> AccountInfo:
        await self._get(f"{SITE}/ned.1/teams")
        return AccountInfo(unique_id=PROVIDER_ESPN)

    async def search_teams(self, query: str) -> list[Team]:
        data = await self._get(SEARCH, {"query": query, "type": "team", "sport": "soccer", "limit": 25})
        items = [i for i in data.get("items") or [] if i.get("type") == "team"][:MAX_SEARCH_RESULTS]

        async def detail(item: dict[str, Any]) -> Team:
            league_name = None
            try:
                team = (await self._get(f"{SITE}/all/teams/{item['id']}")).get("team") or {}
                league_name = (team.get("defaultLeague") or {}).get("name")
            except ProviderConnectionError:
                team = {}
            slug = item.get("defaultLeagueSlug") or item.get("league")
            return Team(
                id=str(item["id"]),
                name=item.get("displayName") or item.get("name") or str(item["id"]),
                national=is_national_league(slug),
                logo=_logo(item) or _logo(team),
                league=league_name or slug,
            )

        return list(await asyncio.gather(*(detail(item) for item in items)))

    async def team_schedule(self, team_id: str) -> TeamSchedule:
        url = f"{SITE}/all/teams/{team_id}/schedule"
        results, upcoming = await asyncio.gather(self._get(url), self._get(url, {"fixture": "true"}))
        fixtures: dict[str, Fixture] = {}
        for data in (results, upcoming):
            for event in data.get("events") or []:
                try:
                    fixture = parse_schedule_event(event)
                except (KeyError, ValueError, IndexError) as err:
                    _LOGGER.debug("Skipping unparsable ESPN event %s: %s", event.get("id"), err)
                    continue
                fixtures[fixture.id] = fixture
        competitions: dict[str, Competition] = {}
        for fixture in fixtures.values():
            if fixture.competition_id and fixture.competition_key not in competitions:
                competitions[fixture.competition_key] = Competition(
                    id=fixture.competition_id,
                    season=fixture.season,
                    name=fixture.competition_name,
                    logo=fixture.competition_logo,
                )
        return TeamSchedule(
            competitions=list(competitions.values()),
            fixtures=sorted(fixtures.values(), key=lambda f: f.kickoff),
        )

    async def live_fixtures(self, fixtures: list[Fixture]) -> list[Fixture]:
        # One scoreboard per league and date gives status, score and clock for
        # all its matches; one summary per match gives the key events.
        boards: dict[tuple[str, str], dict[str, Fixture]] = {}
        for fixture in fixtures:
            boards.setdefault(
                (fixture.competition_id, fixture.kickoff.astimezone(ESPN_TZ).strftime("%Y%m%d")), {}
            )

        async def load_board(league: str, date: str) -> None:
            data = await self._get(f"{SITE}/{league}/scoreboard", {"dates": date})
            for event in data.get("events") or []:
                try:
                    boards[(league, date)][str(event["id"])] = parse_schedule_event(event)
                except (KeyError, ValueError, IndexError):
                    continue

        async def load_summary(fixture: Fixture) -> dict[str, Any]:
            return await self._get(f"{SITE}/{fixture.competition_id}/summary", {"event": fixture.id})

        board_results = await asyncio.gather(
            *(load_board(league, date) for league, date in boards), return_exceptions=True
        )
        summaries = await asyncio.gather(*(load_summary(f) for f in fixtures), return_exceptions=True)
        errors = [r for r in [*board_results, *summaries] if isinstance(r, Exception)]
        if errors and len(errors) == len(board_results) + len(summaries):
            raise errors[0]

        result = []
        for fixture, summary in zip(fixtures, summaries, strict=True):
            date = fixture.kickoff.astimezone(ESPN_TZ).strftime("%Y%m%d")
            board = boards.get((fixture.competition_id, date), {}).get(fixture.id)
            header = None
            events = None
            if isinstance(summary, dict):
                events = parse_key_events(summary)
                header = self._from_summary_header(summary)
            # The summary header gets score and status first (observed ~15 s
            # before the scoreboard); only the scoreboard has the match clock.
            current = header or board
            if current is None:
                continue
            clock = board or current
            result.append(
                replace(
                    fixture,
                    status=current.status,
                    goals_home=current.goals_home,
                    goals_away=current.goals_away,
                    penalties_home=current.penalties_home,
                    penalties_away=current.penalties_away,
                    elapsed=clock.elapsed if current.is_live else None,
                    extra=clock.extra if current.is_live else None,
                    events=events if events is not None else fixture.events,
                )
            )
        return result

    @staticmethod
    def _from_summary_header(summary: dict[str, Any]) -> Fixture | None:
        header = summary.get("header") or {}
        comp = (header.get("competitions") or [None])[0]
        if not comp:
            return None
        try:
            return parse_schedule_event({"id": header.get("id") or comp.get("id"), "competitions": [comp]})
        except (KeyError, ValueError, IndexError):
            return None

    async def standings(self, competition: Competition) -> Standings | None:
        params = {"season": competition.season} if competition.season is not None else None
        data = await self._get(f"{STANDINGS}/{competition.id}/standings", params)
        return parse_standings(data, competition)
