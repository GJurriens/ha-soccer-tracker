"""Provider interface and errors.

A provider fetches teams, fixtures, live match data and standings from one data
source and returns them as the models in models.py. To add a data source:
implement Provider, register it in providers/__init__.py and add its name to
const.PROVIDERS and the translations (see docs/development.md).
"""

from __future__ import annotations

from abc import ABC, abstractmethod

from ..models import AccountInfo, Competition, Fixture, Standings, Team, TeamSchedule


class ProviderError(Exception):
    """Generic provider error."""


class ProviderConnectionError(ProviderError):
    """The data source could not be reached or returned something unexpected."""


class ProviderAuthError(ProviderError):
    """The credentials were rejected."""


class ProviderRateLimitError(ProviderError):
    """A per-minute or per-day request limit was reached."""

    def __init__(self, message: str, *, daily: bool) -> None:
        super().__init__(message)
        self.daily = daily


class ProviderPlanError(ProviderError):
    """The subscription plan does not give access to the requested data."""


class Provider(ABC):
    """A source of football data."""

    #: Key in const.PROVIDERS.
    name: str
    #: Whether the provider has a daily request quota worth showing.
    has_quota: bool = False

    def __init__(self) -> None:
        self.request_count = 0
        self.requests_remaining: int | None = None
        self.requests_limit: int | None = None

    @abstractmethod
    async def validate(self) -> AccountInfo:
        """Check the connection/credentials. Raises ProviderAuthError."""

    @abstractmethod
    async def search_teams(self, query: str) -> list[Team]:
        """Search clubs and national teams by name."""

    @abstractmethod
    async def team_schedule(self, team_id: str) -> TeamSchedule:
        """Return the team's competitions and fixtures of the current season(s)."""

    @abstractmethod
    async def live_fixtures(self, fixtures: list[Fixture]) -> list[Fixture]:
        """Return up-to-date versions of these fixtures, including events."""

    @abstractmethod
    async def standings(self, competition: Competition) -> Standings | None:
        """Return the table(s) of a competition, or None if it has none."""
