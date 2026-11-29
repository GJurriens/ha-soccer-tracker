"""Sensors for Soccer Tracker."""

from __future__ import annotations

from datetime import datetime
import logging
from typing import Any

from homeassistant.components.sensor import SensorDeviceClass, SensorEntity, SensorStateClass
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import SoccerTrackerConfigEntry
from .const import (
    DOMAIN,
    MATCH_STATES,
    RESULT_DRAW,
    RESULT_LOSS,
    RESULT_WIN,
    STATE_NO_MATCH,
)
from .coordinator import SoccerTrackerData, TeamConfig
from .entity import SoccerTeamEntity, fixture_attributes
from .models import Competition, Standings

_LOGGER = logging.getLogger(__name__)

PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant,
    entry: SoccerTrackerConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    data = entry.runtime_data
    if data.provider.has_quota:
        async_add_entities([ApiRequestsRemainingSensor(entry, data)])
    for team in data.teams:
        async_add_entities(
            [
                NextMatchSensor(data, team),
                MatchSensor(data, team),
                LastResultSensor(data, team),
            ],
            config_subentry_id=team.subentry_id,
        )

    known: set[str] = set()
    registry = er.async_get(hass)

    @callback
    def _update_position_sensors() -> None:
        """Add a position sensor per team per competition with a table.

        Sensors of competitions the team no longer plays in (the old league
        after a promotion or relegation) are removed.
        """
        for team in data.teams:
            prefix = f"{team.subentry_id}_position_"
            active = {
                competition.key: competition for competition in data.schedule.team_competitions(team.team_id)
            }
            new = []
            for key, competition in active.items():
                unique_id = f"{prefix}{key}"
                standings = (data.standings.data or {}).get(key)
                if unique_id in known or standings is None or standings.row_of(team.team_id) is None:
                    continue
                known.add(unique_id)
                new.append(PositionSensor(data, team, competition))
            if new:
                async_add_entities(new, config_subentry_id=team.subentry_id)

            if data.schedule.data is None or team.team_id not in data.schedule.data:
                continue  # don't remove anything based on missing data
            for reg_entry in er.async_entries_for_config_entry(registry, entry.entry_id):
                if (
                    reg_entry.domain == "sensor"
                    and reg_entry.unique_id.startswith(prefix)
                    and reg_entry.unique_id[len(prefix) :] not in active
                ):
                    _LOGGER.debug("Removing %s: %s no longer plays in it", reg_entry.entity_id, team.name)
                    known.discard(reg_entry.unique_id)
                    registry.async_remove(reg_entry.entity_id)

    _update_position_sensors()
    entry.async_on_unload(data.standings.async_add_listener(_update_position_sensors))


class NextMatchSensor(SoccerTeamEntity, SensorEntity):
    """Kick-off of the next (or current) match."""

    _attr_device_class = SensorDeviceClass.TIMESTAMP
    _attr_translation_key = "next_match"

    def __init__(self, data: SoccerTrackerData, team: TeamConfig) -> None:
        super().__init__(data, team, "next_match")

    @property
    def native_value(self) -> datetime | None:
        fixture = self.next
        return fixture.kickoff if fixture else None

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        fixture = self.next
        if fixture is None:
            return None
        return {**fixture_attributes(fixture, self.team.team_id), "status": fixture.state_key}


class MatchSensor(SoccerTeamEntity, SensorEntity):
    """Status of the current match: live, just finished, or the next one."""

    _attr_device_class = SensorDeviceClass.ENUM
    _attr_options = MATCH_STATES
    _attr_translation_key = "match"
    _unrecorded_attributes = frozenset(
        {"events", "home_logo", "away_logo", "competition_logo", "opponent_logo"}
    )

    def __init__(self, data: SoccerTrackerData, team: TeamConfig) -> None:
        super().__init__(data, team, "match")

    @property
    def native_value(self) -> str:
        fixture = self.current
        return fixture.state_key if fixture else STATE_NO_MATCH

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        fixture = self.current
        if fixture is None:
            return None
        attrs = fixture_attributes(fixture, self.team.team_id)
        attrs.update(
            {
                "score_home": fixture.goals_home,
                "score_away": fixture.goals_away,
                "score": (
                    f"{fixture.goals_home}–{fixture.goals_away}"
                    if fixture.goals_home is not None and fixture.goals_away is not None
                    else None
                ),
                "penalties_home": fixture.penalties_home,
                "penalties_away": fixture.penalties_away,
                "minute": fixture.elapsed,
                "minute_text": fixture.minute_text,
                "live": fixture.is_live,
                "events": [event.as_dict() for event in fixture.events or ()],
            }
        )
        return attrs


class LastResultSensor(SoccerTeamEntity, SensorEntity):
    """Result of the most recent finished match."""

    _attr_device_class = SensorDeviceClass.ENUM
    _attr_options = [RESULT_WIN, RESULT_DRAW, RESULT_LOSS]
    _attr_translation_key = "last_result"

    def __init__(self, data: SoccerTrackerData, team: TeamConfig) -> None:
        super().__init__(data, team, "last_result")

    @property
    def native_value(self) -> str | None:
        fixture = self.last
        return fixture.result_for(self.team.team_id) if fixture else None

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        fixture = self.last
        if fixture is None:
            return None
        return {
            **fixture_attributes(fixture, self.team.team_id),
            "score_home": fixture.goals_home,
            "score_away": fixture.goals_away,
            "score": f"{fixture.goals_home}–{fixture.goals_away}",
        }


class PositionSensor(SoccerTeamEntity, SensorEntity):
    """Position of the team in a competition's table."""

    _attr_translation_key = "position"
    _attr_state_class = SensorStateClass.MEASUREMENT
    _unrecorded_attributes = frozenset({"table", "logo"})

    def __init__(self, data: SoccerTrackerData, team: TeamConfig, competition: Competition) -> None:
        super().__init__(data, team, f"position_{competition.key}")
        self.competition = competition
        self._attr_translation_placeholders = {"competition": competition.name}

    @property
    def _standings(self) -> Standings | None:
        return (self.data.standings.data or {}).get(self.competition.key)

    @property
    def available(self) -> bool:
        standings = self._standings
        return (
            self.data.standings.last_update_success
            and standings is not None
            and standings.row_of(self.team.team_id) is not None
        )

    @property
    def native_value(self) -> int | None:
        standings = self._standings
        row = standings.row_of(self.team.team_id) if standings else None
        return row.rank if row else None

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        standings = self._standings
        if standings is None:
            return None
        row = standings.row_of(self.team.team_id)
        group = standings.group_of(self.team.team_id) or ()
        if row is None:
            return None
        return {
            "competition": standings.name,
            "season": standings.season,
            "logo": standings.logo,
            "group": row.group,
            "points": row.points,
            "played": row.played,
            "won": row.won,
            "drawn": row.drawn,
            "lost": row.lost,
            "goals_for": row.goals_for,
            "goals_against": row.goals_against,
            "goal_difference": row.goal_difference,
            "form": row.form,
            "description": row.description,
            "table": [r.as_dict() for r in group],
        }


class ApiRequestsRemainingSensor(SensorEntity):
    """API requests left today (diagnostic, on the account device)."""

    _attr_has_entity_name = True
    _attr_should_poll = False
    _attr_translation_key = "requests_remaining"
    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_attribution = "Data provided by API-Football"

    def __init__(self, entry: SoccerTrackerConfigEntry, data: SoccerTrackerData) -> None:
        self.data = data
        self._attr_unique_id = f"{entry.entry_id}_requests_remaining"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, f"account_{entry.entry_id}")},
            name="API-Football",
            manufacturer="API-Football",
            entry_type=DeviceEntryType.SERVICE,
            configuration_url="https://dashboard.api-football.com/",
        )

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        for coordinator in (self.data.schedule, self.data.live, self.data.standings):
            self.async_on_remove(coordinator.async_add_listener(self.async_write_ha_state))

    @property
    def native_value(self) -> int | None:
        return self.data.provider.requests_remaining

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        return {
            "daily_limit": self.data.provider.requests_limit,
            "requests_since_start": self.data.provider.request_count,
        }
