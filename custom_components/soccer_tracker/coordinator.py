"""Data update coordinators for Soccer Tracker.

Three coordinators share one data provider (ESPN or API-Football):

* ScheduleCoordinator  - competitions and fixtures per team, every 6 hours.
* StandingsCoordinator - league tables, every 12 hours and after full time.
* LiveCoordinator      - ticks every minute without API calls; while a
  favourite team's match is (about to be) played it polls the API at the
  configured live interval and fires events for goals, cards, etc.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Iterable
from dataclasses import dataclass, replace
from datetime import datetime, timedelta
import logging
from typing import TYPE_CHECKING, Any

from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed, ConfigEntryError
from homeassistant.helpers import issue_registry as ir
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util

from .const import (
    COMPETITION_ACTIVE_WINDOW,
    DOMAIN,
    EVENT_CARD,
    EVENT_GOAL,
    EVENT_MISSED_PENALTY,
    EVENT_STATUS_CHANGED,
    EVENT_SUBSTITUTION,
    EVENT_VAR,
    FINISHED_DISPLAY_WINDOW,
    IDLE_INTERVAL,
    ISSUE_PLAN_RESTRICTION,
    ISSUE_QUOTA_EXHAUSTED,
    MATCH_MAX_DURATION,
    SCHEDULE_INTERVAL,
    STANDINGS_INTERVAL,
    STATES_LIVE,
)
from .i18n import Translator
from .models import Competition, Fixture, MatchEvent, Standings, TeamSchedule
from .providers import (
    Provider,
    ProviderAuthError,
    ProviderError,
    ProviderPlanError,
    ProviderRateLimitError,
)

if TYPE_CHECKING:
    from . import SoccerTrackerConfigEntry

_LOGGER = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class TeamConfig:
    """A favourite team (one config subentry)."""

    subentry_id: str
    team_id: str
    name: str
    national: bool
    country: str | None
    logo: str | None


def _handle_api_error(hass: HomeAssistant, err: ProviderError, kind: str) -> Exception:
    """Translate an API error into the exception a coordinator should raise.

    kind is "schedule", "standings" or "live" and selects the translated message.
    """
    if isinstance(err, ProviderAuthError):
        return ConfigEntryAuthFailed(translation_domain=DOMAIN, translation_key="auth_failed")
    if isinstance(err, ProviderPlanError):
        # Retrying cannot help until the plan is upgraded, and every retry costs
        # requests. ConfigEntryError stops the retries; the repair lets the user
        # reload the entry after upgrading.
        ir.async_create_issue(
            hass,
            DOMAIN,
            ISSUE_PLAN_RESTRICTION,
            is_fixable=True,
            is_persistent=False,
            severity=ir.IssueSeverity.ERROR,
            translation_key=ISSUE_PLAN_RESTRICTION,
            translation_placeholders={"message": str(err)},
        )
        return ConfigEntryError(
            translation_domain=DOMAIN,
            translation_key="plan_restricted",
            translation_placeholders={"error": str(err)},
        )
    if isinstance(err, ProviderRateLimitError) and err.daily:
        ir.async_create_issue(
            hass,
            DOMAIN,
            ISSUE_QUOTA_EXHAUSTED,
            is_fixable=False,
            severity=ir.IssueSeverity.WARNING,
            translation_key=ISSUE_QUOTA_EXHAUSTED,
        )
    return UpdateFailed(
        translation_domain=DOMAIN,
        translation_key=f"{kind}_update_failed",
        translation_placeholders={"error": str(err)},
    )


def _clear_issues(hass: HomeAssistant) -> None:
    ir.async_delete_issue(hass, DOMAIN, ISSUE_QUOTA_EXHAUSTED)
    ir.async_delete_issue(hass, DOMAIN, ISSUE_PLAN_RESTRICTION)


class ScheduleCoordinator(DataUpdateCoordinator[dict[str, TeamSchedule]]):
    """Fetch competitions and fixtures for all favourite teams."""

    config_entry: SoccerTrackerConfigEntry

    def __init__(
        self,
        hass: HomeAssistant,
        entry: SoccerTrackerConfigEntry,
        provider: Provider,
        teams: list[TeamConfig],
    ) -> None:
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=f"{DOMAIN} schedule",
            update_interval=SCHEDULE_INTERVAL,
        )
        self.provider = provider
        self.teams = teams

    async def _async_update_data(self) -> dict[str, TeamSchedule]:
        previous = self.data or {}
        result: dict[str, TeamSchedule] = {}
        last_error: ProviderError | None = None
        for team in self.teams:
            try:
                result[team.team_id] = await self.provider.team_schedule(team.team_id)
            except (ProviderAuthError, ProviderPlanError) as err:
                raise _handle_api_error(self.hass, err, "schedule") from err
            except ProviderError as err:
                _LOGGER.warning("Could not update schedule for %s: %s", team.name, err)
                last_error = err
                if team.team_id in previous:
                    result[team.team_id] = previous[team.team_id]
        if last_error is not None and not result:
            raise _handle_api_error(self.hass, last_error, "schedule") from last_error
        if last_error is None:
            _clear_issues(self.hass)
        return result

    def all_fixtures(self) -> dict[str, Fixture]:
        """Return all known fixtures by id."""
        result: dict[str, Fixture] = {}
        for schedule in (self.data or {}).values():
            for fixture in schedule.fixtures:
                result[fixture.id] = fixture
        return result

    def team_competitions(self, team_id: str) -> list[Competition]:
        """Competitions the team plays in now.

        A competition counts when the team has a match in it that is upcoming or
        less than COMPETITION_ACTIVE_WINDOW ago. After a promotion or relegation
        the old league drops out once the new season is under way.
        """
        schedule = (self.data or {}).get(team_id)
        if schedule is None:
            return []
        cutoff = dt_util.utcnow() - COMPETITION_ACTIVE_WINDOW
        active = {f.competition_key for f in schedule.fixtures if f.kickoff >= cutoff}
        return [c for c in schedule.competitions if c.key in active]

    def competitions(self) -> dict[str, Competition]:
        """Return the active competitions of all teams by key."""
        result: dict[str, Competition] = {}
        for team_id in self.data or {}:
            for competition in self.team_competitions(team_id):
                result[competition.key] = competition
        return result


class StandingsCoordinator(DataUpdateCoordinator[dict[str, Standings]]):
    """Fetch league tables for the competitions the favourite teams play in."""

    config_entry: SoccerTrackerConfigEntry

    def __init__(
        self,
        hass: HomeAssistant,
        entry: SoccerTrackerConfigEntry,
        provider: Provider,
        schedule: ScheduleCoordinator,
    ) -> None:
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=f"{DOMAIN} standings",
            update_interval=STANDINGS_INTERVAL,
        )
        self.provider = provider
        self.schedule = schedule

    async def _async_update_data(self) -> dict[str, Standings]:
        previous = self.data or {}
        result: dict[str, Standings] = {}
        for key, competition in self.schedule.competitions().items():
            if not competition.has_standings:
                continue
            try:
                standings = await self.provider.standings(competition)
            except (ProviderAuthError, ProviderPlanError) as err:
                raise _handle_api_error(self.hass, err, "standings") from err
            except ProviderError as err:
                _LOGGER.warning("Could not update standings of %s: %s", competition.name, err)
                if key in previous:
                    result[key] = previous[key]
                continue
            if standings is not None and standings.groups:
                result[key] = standings
        return result


@dataclass(slots=True)
class _Tracked:
    """What the live coordinator has already seen of a fixture."""

    status: str
    goals_home: int
    goals_away: int
    event_keys: set[tuple[Any, ...]]


def _event_keys(events: Iterable[MatchEvent]) -> list[tuple[tuple[Any, ...], MatchEvent]]:
    """Give every event a key to recognize it in later updates.

    ESPN events have an ID. API-Football events don't; their key survives
    player-name corrections by the provider.
    """
    counter: Counter[tuple[Any, ...]] = Counter()
    keyed: list[tuple[tuple[Any, ...], MatchEvent]] = []
    for event in events:
        if event.id:
            keyed.append((("id", event.id), event))
            continue
        base = (event.kind, event.detail, event.team_id, event.elapsed, event.extra)
        counter[base] += 1
        keyed.append(((*base, counter[base]), event))
    return keyed


class LiveCoordinator(DataUpdateCoordinator[dict[str, Fixture]]):
    """Poll matches in progress and fire events for what happens in them."""

    config_entry: SoccerTrackerConfigEntry

    def __init__(
        self,
        hass: HomeAssistant,
        entry: SoccerTrackerConfigEntry,
        provider: Provider,
        schedule: ScheduleCoordinator,
        standings: StandingsCoordinator,
        translator: Translator,
        live_interval: timedelta,
        prematch_window: timedelta,
    ) -> None:
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=f"{DOMAIN} live",
            update_interval=IDLE_INTERVAL,
            always_update=False,
        )
        self.provider = provider
        self.schedule = schedule
        self.standings = standings
        self.t = translator
        self.live_interval = live_interval
        self.prematch_window = prematch_window
        self._tracked: dict[str, _Tracked] = {}
        # Final state of matches that ended, kept until the schedule has caught up.
        self._final: dict[str, Fixture] = {}

    @property
    def favourite_ids(self) -> set[str]:
        return {team.team_id for team in self.schedule.teams}

    def _active_fixtures(self, now: datetime) -> list[Fixture]:
        """Return fixtures that should be polled now."""
        active = []
        for fixture in self.schedule.all_fixtures().values():
            if fixture.is_cancelled or fixture.is_finished or fixture.id in self._final:
                continue
            if fixture.kickoff - self.prematch_window <= now <= fixture.kickoff + MATCH_MAX_DURATION:
                active.append(fixture)
        return sorted(active, key=lambda f: f.id)

    async def _async_update_data(self) -> dict[str, Fixture]:
        now = dt_util.utcnow()
        schedule_fixtures = self.schedule.all_fixtures()
        # Forget finished matches once the schedule shows them as finished too.
        for fixture_id in list(self._final):
            scheduled = schedule_fixtures.get(fixture_id)
            if (
                scheduled is None
                or scheduled.is_finished
                or (now - self._final[fixture_id].kickoff > FINISHED_DISPLAY_WINDOW)
            ):
                self._final.pop(fixture_id)
                self._tracked.pop(fixture_id, None)

        active = self._active_fixtures(now)
        if not active:
            self.update_interval = IDLE_INTERVAL
            return dict(self._final)

        self.update_interval = self.live_interval
        try:
            fixtures = await self.provider.live_fixtures(active)
        except ProviderError as err:
            raise _handle_api_error(self.hass, err, "live") from err

        result: dict[str, Fixture] = dict(self._final)
        finished_now = False
        for fixture in fixtures:
            fixture = self._process(fixture)
            if fixture.is_finished or fixture.is_cancelled:
                self._final[fixture.id] = fixture
                finished_now = True
            result[fixture.id] = fixture

        if finished_now:
            await self.schedule.async_request_refresh()
            await self.standings.async_request_refresh()
        return result

    # ---- event detection -------------------------------------------------

    def _process(self, fixture: Fixture) -> Fixture:
        """Detect what changed, fire events and return the fixture to store."""
        tracked = self._tracked.get(fixture.id)
        if tracked is not None and fixture.status == "live" and tracked.status in STATES_LIVE:
            # ESPN briefly reports a generic "in progress" (e.g. during a VAR
            # check or a drinks break). Keep the specific status instead of
            # firing two status changes.
            fixture = replace(fixture, status=tracked.status)
        keyed = _event_keys(fixture.events or ())
        goals_home = fixture.goals_home or 0
        goals_away = fixture.goals_away or 0
        if tracked is None:
            # First time we see this match (start-up or pre-match window):
            # remember the state, don't replay what already happened.
            self._tracked[fixture.id] = _Tracked(
                status=fixture.status,
                goals_home=goals_home,
                goals_away=goals_away,
                event_keys={key for key, _ in keyed},
            )
            return fixture

        new_events = [(key, event) for key, event in keyed if key not in tracked.event_keys]
        new_goal_events = [event for _, event in new_events if event.kind == "goal"]

        # Goals: the score is the source of truth (it is updated before the
        # event list). Details are attached when the event is already there.
        for side, team, new_count, old_count in (
            ("home", fixture.home, goals_home, tracked.goals_home),
            ("away", fixture.away, goals_away, tracked.goals_away),
        ):
            for _ in range(max(0, new_count - old_count)):
                detail = self._pop_goal_event(new_goal_events, team.id)
                self._fire_goal(fixture, side, detail)

        for _, event in new_events:
            if event.kind == "card":
                self._fire_event(EVENT_CARD, fixture, event)
            elif event.kind == "substitution":
                self._fire_event(EVENT_SUBSTITUTION, fixture, event)
            elif event.kind == "var":
                self._fire_event(EVENT_VAR, fixture, event)
            elif event.kind == "missed_penalty":
                self._fire_event(EVENT_MISSED_PENALTY, fixture, event)

        if fixture.status != tracked.status:
            self._fire_status(fixture, tracked.status)

        tracked.status = fixture.status
        tracked.goals_home = goals_home
        tracked.goals_away = goals_away
        tracked.event_keys.update(key for key, _ in keyed)
        return fixture

    @staticmethod
    def _pop_goal_event(events: list[MatchEvent], team_id: str) -> MatchEvent | None:
        for event in events:
            if event.team_id == team_id:
                events.remove(event)
                return event
        # Own goals may be listed under the other team.
        for event in events:
            if event.detail == "own_goal":
                events.remove(event)
                return event
        return None

    def _base_data(self, fixture: Fixture) -> dict[str, Any]:
        favourites = self.favourite_ids
        return {
            "fixture_id": fixture.id,
            "competition": fixture.competition_name,
            "home_team": fixture.home.name,
            "home_team_id": fixture.home.id,
            "away_team": fixture.away.name,
            "away_team_id": fixture.away.id,
            "score_home": fixture.goals_home,
            "score_away": fixture.goals_away,
            "minute": fixture.elapsed,
            "status": fixture.state_key,
            "favourite_team_ids": sorted(favourites & {fixture.home.id, fixture.away.id}),
        }

    def _score_kwargs(self, fixture: Fixture) -> dict[str, Any]:
        return {
            "home": fixture.home.name,
            "away": fixture.away.name,
            "score_home": fixture.goals_home or 0,
            "score_away": fixture.goals_away or 0,
            "pen_home": fixture.penalties_home,
            "pen_away": fixture.penalties_away,
        }

    def _fire_goal(self, fixture: Fixture, side: str, event: MatchEvent | None) -> None:
        team = fixture.home if side == "home" else fixture.away
        message = self.t("event.goal", **self._score_kwargs(fixture))
        extras = []
        if event is not None:
            if event.player:
                extras.append(self.t("event.goal_scorer", player=event.player, minute=event.minute_text))
            if event.detail in ("own_goal", "penalty"):
                extras.append(self.t(f"event.goal.{event.detail}"))
        if extras:
            message = f"{message} – {', '.join(extras)}"
        data = {
            **self._base_data(fixture),
            "team": team.name,
            "team_id": team.id,
            "side": side,
            "for_favourite": team.id in self.favourite_ids,
            "player": event.player if event else None,
            "assist": event.assist if event else None,
            "detail": event.detail if event else None,
            "event_minute": event.elapsed if event else fixture.elapsed,
            "message": message,
        }
        self.hass.bus.async_fire(EVENT_GOAL, data)

    def _fire_event(self, event_type: str, fixture: Fixture, event: MatchEvent) -> None:
        kwargs = {
            "player": event.player or "?",
            "team": event.team_name,
            "minute": event.minute_text,
            "detail": event.detail or "",
        }
        if event.kind == "card":
            key = event.detail if event.detail in ("yellow_card", "red_card") else "other"
            message = self.t(f"event.card.{key}", **kwargs)
        elif event.kind == "substitution":
            message = self.t(
                "event.substitution",
                team=event.team_name,
                minute=event.minute_text,
                player_in=event.player or "?",
                player_out=event.player_out or "?",
            )
        elif event.kind == "var":
            message = self.t("event.var", **kwargs)
        else:
            message = self.t("event.missed_penalty", **kwargs)
        data = {
            **self._base_data(fixture),
            **{k: v for k, v in event.as_dict().items() if k not in ("minute",)},
            "event_minute": event.elapsed,
            "for_favourite": event.team_id in self.favourite_ids,
            "message": message,
        }
        if event.kind == "substitution":
            data["player_in"] = event.player
            data["player_out"] = event.player_out
        self.hass.bus.async_fire(event_type, data)

    def _fire_status(self, fixture: Fixture, old_status: str) -> None:
        key = fixture.state_key
        known = {
            "first_half",
            "half_time",
            "second_half",
            "extra_time",
            "penalties",
            "finished",
            "finished_after_extra_time",
            "finished_after_penalties",
        }
        kwargs = self._score_kwargs(fixture)
        if key in known:
            message = self.t(f"status.{key}", **kwargs)
        else:
            message = self.t("status.other", status=self.t(f"status_name.{key}"), **kwargs)
        data = {
            **self._base_data(fixture),
            "old_status": old_status,
            "message": message,
        }
        self.hass.bus.async_fire(EVENT_STATUS_CHANGED, data)


@dataclass(slots=True)
class SoccerTrackerData:
    """Runtime data stored on the config entry."""

    provider: Provider
    teams: list[TeamConfig]
    schedule: ScheduleCoordinator
    standings: StandingsCoordinator
    live: LiveCoordinator
    translator: Translator


def team_fixtures(data: SoccerTrackerData, team_id: str) -> list[Fixture]:
    """Return a team's fixtures, with live data overlaid, sorted by kick-off."""
    schedule = (data.schedule.data or {}).get(team_id)
    if schedule is None:
        return []
    live = data.live.data or {}
    return [live.get(f.id, f) for f in schedule.fixtures]


def current_fixture(fixtures: list[Fixture], now: datetime) -> Fixture | None:
    """The match to show now: live, just finished, or the next one."""
    for fixture in fixtures:
        if fixture.is_live:
            return fixture
    finished = [f for f in fixtures if f.is_finished and now - f.kickoff <= FINISHED_DISPLAY_WINDOW]
    if finished:
        return finished[-1]
    return next_fixture(fixtures, now)


def next_fixture(fixtures: list[Fixture], now: datetime) -> Fixture | None:
    """The match being played now or the first one still to come."""
    for fixture in fixtures:
        if fixture.is_live:
            return fixture
    for fixture in fixtures:
        if fixture.is_scheduled and fixture.kickoff + MATCH_MAX_DURATION >= now:
            return fixture
    return None


def last_fixture(fixtures: list[Fixture]) -> Fixture | None:
    """The most recent finished match."""
    finished = [f for f in fixtures if f.is_finished]
    return finished[-1] if finished else None
