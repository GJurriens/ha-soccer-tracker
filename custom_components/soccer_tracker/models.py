"""Provider-neutral data models.

Providers (providers/*.py) turn their API responses into these classes, so the
coordinators, entities and events don't depend on where the data comes from.
All IDs are strings, because providers use different ID formats (API-Football:
numbers, ESPN: numbers for teams and slugs such as "ned.1" for competitions).
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import datetime
from typing import Any

from .const import STATES_CANCELLED, STATES_FINISHED, STATES_LIVE, STATES_SCHEDULED


@dataclass(frozen=True, slots=True)
class AccountInfo:
    """Result of validating a provider connection."""

    unique_id: str
    plan: str | None = None
    requests_limit: int | None = None


@dataclass(frozen=True, slots=True)
class Team:
    """A team as returned by a team search."""

    id: str
    name: str
    national: bool
    logo: str | None = None
    country: str | None = None
    league: str | None = None

    @property
    def label(self) -> str:
        """Text shown in the team picker."""
        extra = self.league or self.country
        return f"{self.name} ({extra})" if extra else self.name


@dataclass(frozen=True, slots=True)
class TeamRef:
    """A team taking part in a fixture."""

    id: str
    name: str
    logo: str | None = None


@dataclass(frozen=True, slots=True)
class Competition:
    """A competition (league, cup, tournament) season a team takes part in."""

    id: str
    season: int | None
    name: str
    logo: str | None = None
    has_standings: bool = True

    @property
    def key(self) -> str:
        """Stable key for this competition season."""
        return f"{self.id}_{self.season}" if self.season is not None else self.id


@dataclass(frozen=True, slots=True)
class MatchEvent:
    """Something that happened during a match.

    kind: goal, missed_penalty, card, substitution or var.
    detail: normalized detail, e.g. normal_goal, own_goal, penalty, header,
    yellow_card, red_card.
    For substitutions `player` is the player coming on and `player_out` the
    player going off. For goals `assist` is the assisting player, if known.
    """

    kind: str
    detail: str
    elapsed: int | None
    extra: int | None
    team_id: str
    team_name: str
    player: str | None = None
    assist: str | None = None
    player_out: str | None = None
    id: str | None = None

    @property
    def minute_text(self) -> str:
        if self.elapsed is None:
            return "?"
        return f"{self.elapsed}+{self.extra}" if self.extra else str(self.elapsed)

    def as_dict(self) -> dict[str, Any]:
        data: dict[str, Any] = {
            "kind": self.kind,
            "detail": self.detail,
            "minute": self.elapsed,
            "extra_minute": self.extra,
            "team_id": self.team_id,
            "team": self.team_name,
            "player": self.player,
            "assist": self.assist,
        }
        if self.kind == "substitution":
            data["player_out"] = self.player_out
        return data


@dataclass(frozen=True, slots=True)
class Fixture:
    """A match. `status` is one of the state keys in const.MATCH_STATES."""

    id: str
    kickoff: datetime
    status: str
    competition_id: str
    competition_name: str
    home: TeamRef
    away: TeamRef
    goals_home: int | None = None
    goals_away: int | None = None
    penalties_home: int | None = None
    penalties_away: int | None = None
    elapsed: int | None = None
    extra: int | None = None
    kickoff_confirmed: bool = True
    venue: str | None = None
    city: str | None = None
    referee: str | None = None
    competition_logo: str | None = None
    season: int | None = None
    round: str | None = None
    events: tuple[MatchEvent, ...] | None = field(default=None)

    @property
    def state_key(self) -> str:
        return self.status

    @property
    def competition_key(self) -> str:
        return f"{self.competition_id}_{self.season}" if self.season is not None else self.competition_id

    @property
    def is_scheduled(self) -> bool:
        return self.status in STATES_SCHEDULED

    @property
    def is_live(self) -> bool:
        return self.status in STATES_LIVE

    @property
    def is_finished(self) -> bool:
        return self.status in STATES_FINISHED

    @property
    def is_cancelled(self) -> bool:
        return self.status in STATES_CANCELLED

    def involves(self, team_id: str) -> bool:
        return team_id in (self.home.id, self.away.id)

    def is_home(self, team_id: str) -> bool:
        return self.home.id == team_id

    def opponent_of(self, team_id: str) -> TeamRef:
        return self.away if self.home.id == team_id else self.home

    def result_for(self, team_id: str) -> str | None:
        """Return win/draw/loss for a finished match, from the team's point of view."""
        if not self.is_finished or self.goals_home is None or self.goals_away is None:
            return None
        home = self.is_home(team_id)
        own, other = (self.goals_home, self.goals_away) if home else (self.goals_away, self.goals_home)
        if own == other and self.penalties_home is not None and self.penalties_away is not None:
            own, other = (
                (self.penalties_home, self.penalties_away)
                if home
                else (self.penalties_away, self.penalties_home)
            )
        if own > other:
            return "win"
        if own < other:
            return "loss"
        return "draw"

    @property
    def minute_text(self) -> str | None:
        if self.elapsed is None:
            return None
        return f"{self.elapsed}+{self.extra}" if self.extra else str(self.elapsed)

    def as_dict(self) -> dict[str, Any]:
        data = asdict(self)
        data["kickoff"] = self.kickoff.isoformat()
        return data


@dataclass(frozen=True, slots=True)
class StandingRow:
    """One row in a league table."""

    rank: int
    team_id: str
    team_name: str
    points: int
    played: int
    won: int
    drawn: int
    lost: int
    goals_for: int
    goals_against: int
    goal_difference: int
    team_logo: str | None = None
    form: str | None = None
    group: str | None = None
    description: str | None = None

    def as_dict(self) -> dict[str, Any]:
        return {
            "rank": self.rank,
            "team_id": self.team_id,
            "team": self.team_name,
            "logo": self.team_logo,
            "points": self.points,
            "played": self.played,
            "won": self.won,
            "drawn": self.drawn,
            "lost": self.lost,
            "goals_for": self.goals_for,
            "goals_against": self.goals_against,
            "goal_difference": self.goal_difference,
            "form": self.form,
        }


@dataclass(frozen=True, slots=True)
class Standings:
    """Table(s) of one competition season. Competitions with groups have several."""

    competition_id: str
    season: int | None
    name: str
    groups: tuple[tuple[StandingRow, ...], ...]
    logo: str | None = None

    def group_of(self, team_id: str) -> tuple[StandingRow, ...] | None:
        for group in self.groups:
            if any(row.team_id == team_id for row in group):
                return group
        return None

    def row_of(self, team_id: str) -> StandingRow | None:
        for group in self.groups:
            for row in group:
                if row.team_id == team_id:
                    return row
        return None


@dataclass(slots=True)
class TeamSchedule:
    """Competitions and fixtures of one team."""

    competitions: list[Competition] = field(default_factory=list)
    fixtures: list[Fixture] = field(default_factory=list)


def to_int(value: Any) -> int | None:
    """Convert API values like 3, "3", 3.0 or None to int."""
    try:
        return int(float(value)) if value not in (None, "") else None
    except (TypeError, ValueError):
        return None
