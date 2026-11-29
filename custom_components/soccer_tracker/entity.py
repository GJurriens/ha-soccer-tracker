"""Base entities for Soccer Tracker."""

from __future__ import annotations

from homeassistant.core import callback
from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.entity import Entity
from homeassistant.util import dt as dt_util

from .const import DOMAIN, PROVIDER_TITLES
from .coordinator import (
    SoccerTrackerData,
    TeamConfig,
    current_fixture,
    last_fixture,
    next_fixture,
    team_fixtures,
)
from .models import Fixture


class SoccerTeamEntity(Entity):
    """An entity that belongs to one favourite team (one device per team).

    It listens to all coordinators, because what it shows can come from the
    schedule, the live data or the standings.
    """

    _attr_has_entity_name = True
    _attr_should_poll = False

    def __init__(self, data: SoccerTrackerData, team: TeamConfig, key: str) -> None:
        self.data = data
        self.team = team
        provider_title = PROVIDER_TITLES.get(data.provider.name, data.provider.name)
        self._attr_attribution = f"Data provided by {provider_title}"
        self._attr_unique_id = f"{team.subentry_id}_{key}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, f"team_{team.subentry_id}")},
            name=team.name,
            manufacturer=provider_title,
            model="National team" if team.national else "Club",
            entry_type=DeviceEntryType.SERVICE,
        )

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        for coordinator in (self.data.schedule, self.data.live, self.data.standings):
            self.async_on_remove(coordinator.async_add_listener(self._handle_update))

    @callback
    def _handle_update(self) -> None:
        self.async_write_ha_state()

    @property
    def available(self) -> bool:
        return self.data.schedule.last_update_success and (
            (self.data.schedule.data or {}).get(self.team.team_id) is not None
        )

    @property
    def fixtures(self) -> list[Fixture]:
        return team_fixtures(self.data, self.team.team_id)

    @property
    def current(self) -> Fixture | None:
        return current_fixture(self.fixtures, dt_util.utcnow())

    @property
    def next(self) -> Fixture | None:
        return next_fixture(self.fixtures, dt_util.utcnow())

    @property
    def last(self) -> Fixture | None:
        return last_fixture(self.fixtures)


def fixture_attributes(fixture: Fixture, team_id: str) -> dict[str, object]:
    """Common attributes describing a match from a team's point of view."""
    opponent = fixture.opponent_of(team_id)
    return {
        "fixture_id": fixture.id,
        "kickoff": fixture.kickoff.isoformat(),
        "kickoff_confirmed": fixture.kickoff_confirmed,
        "competition": fixture.competition_name,
        "competition_logo": fixture.competition_logo,
        "round": fixture.round,
        "home_away": "home" if fixture.is_home(team_id) else "away",
        "opponent": opponent.name,
        "opponent_logo": opponent.logo,
        "home_team": fixture.home.name,
        "home_team_id": fixture.home.id,
        "home_logo": fixture.home.logo,
        "away_team": fixture.away.name,
        "away_team_id": fixture.away.id,
        "away_logo": fixture.away.logo,
        "venue": fixture.venue,
        "city": fixture.city,
        "referee": fixture.referee,
    }
