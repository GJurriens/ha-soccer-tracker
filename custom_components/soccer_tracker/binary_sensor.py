"""Binary sensors for Soccer Tracker."""

from __future__ import annotations

from homeassistant.components.binary_sensor import BinarySensorDeviceClass, BinarySensorEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import SoccerTrackerConfigEntry
from .coordinator import SoccerTrackerData, TeamConfig
from .entity import SoccerTeamEntity

PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant,
    entry: SoccerTrackerConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    data = entry.runtime_data
    for team in data.teams:
        async_add_entities([PlayingBinarySensor(data, team)], config_subentry_id=team.subentry_id)


class PlayingBinarySensor(SoccerTeamEntity, BinarySensorEntity):
    """On while the team is playing a match."""

    _attr_device_class = BinarySensorDeviceClass.RUNNING
    _attr_translation_key = "playing"

    def __init__(self, data: SoccerTrackerData, team: TeamConfig) -> None:
        super().__init__(data, team, "playing")

    @property
    def is_on(self) -> bool:
        fixture = self.current
        return bool(fixture and fixture.is_live)
