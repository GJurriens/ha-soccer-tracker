"""Match calendar per favourite team."""

from __future__ import annotations

from datetime import datetime

from homeassistant.components.calendar import CalendarEntity, CalendarEvent
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.util import dt as dt_util

from . import SoccerTrackerConfigEntry
from .const import MATCH_CALENDAR_DURATION
from .coordinator import SoccerTrackerData, TeamConfig
from .entity import SoccerTeamEntity
from .i18n import Translator
from .models import Fixture

PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant,
    entry: SoccerTrackerConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    data = entry.runtime_data
    for team in data.teams:
        async_add_entities([MatchCalendar(data, team)], config_subentry_id=team.subentry_id)


def fixture_to_event(fixture: Fixture, t: Translator) -> CalendarEvent:
    """Turn a fixture into a calendar event in the selected language."""
    names = {"home": fixture.home.name, "away": fixture.away.name}
    if fixture.is_finished and fixture.goals_home is not None and fixture.goals_away is not None:
        summary = t(
            "calendar.summary_result",
            score_home=fixture.goals_home,
            score_away=fixture.goals_away,
            **names,
        )
    else:
        summary = t("calendar.summary", **names)
    if fixture.is_cancelled:
        summary = f"{t(f'calendar.flag.{fixture.state_key}')}: {summary}"

    lines = [t("calendar.competition", competition=fixture.competition_name)]
    if fixture.round:
        lines.append(t("calendar.round", round=fixture.round))
    if fixture.venue:
        venue = f"{fixture.venue}, {fixture.city}" if fixture.city else fixture.venue
        lines.append(t("calendar.venue", venue=venue))
    if fixture.referee:
        lines.append(t("calendar.referee", referee=fixture.referee))
    if not fixture.kickoff_confirmed:
        lines.append(t("calendar.kickoff_tbd"))

    location = ", ".join(part for part in (fixture.venue, fixture.city) if part) or None
    return CalendarEvent(
        start=fixture.kickoff,
        end=fixture.kickoff + MATCH_CALENDAR_DURATION,
        summary=summary,
        description="\n".join(lines),
        location=location,
        uid=f"soccer_tracker_{fixture.id}",
    )


class MatchCalendar(SoccerTeamEntity, CalendarEntity):
    """All matches of a team in the current season(s)."""

    _attr_translation_key = "matches"

    def __init__(self, data: SoccerTrackerData, team: TeamConfig) -> None:
        super().__init__(data, team, "calendar")

    @property
    def event(self) -> CalendarEvent | None:
        now = dt_util.utcnow()
        for fixture in self.fixtures:
            if fixture.is_cancelled:
                continue
            if fixture.kickoff + MATCH_CALENDAR_DURATION >= now:
                return fixture_to_event(fixture, self.data.translator)
        return None

    async def async_get_events(
        self, hass: HomeAssistant, start_date: datetime, end_date: datetime
    ) -> list[CalendarEvent]:
        return [
            fixture_to_event(fixture, self.data.translator)
            for fixture in self.fixtures
            if fixture.kickoff < end_date and fixture.kickoff + MATCH_CALENDAR_DURATION > start_date
        ]
