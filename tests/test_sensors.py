"""Tests for entities created per team."""

from __future__ import annotations

from datetime import timedelta

from freezegun.api import FrozenDateTimeFactory
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.soccer_tracker.providers import ProviderAuthError
from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant

from .conftest import KICKOFF, NOW, setup_entry
from .helpers import FakeProvider


async def test_entities(
    hass: HomeAssistant,
    freezer: FrozenDateTimeFactory,
    fake_provider: FakeProvider,
    config_entry: MockConfigEntry,
) -> None:
    freezer.move_to(NOW - timedelta(hours=1))
    await setup_entry(hass, config_entry)

    next_match = hass.states.get("sensor.feyenoord_next_match")
    assert next_match.state == KICKOFF.isoformat()
    assert next_match.attributes["opponent"] == "Ajax"
    assert next_match.attributes["home_away"] == "home"
    assert next_match.attributes["venue"] == "Stadion Feijenoord"
    assert next_match.attributes["competition"] == "Eredivisie"

    match = hass.states.get("sensor.feyenoord_match")
    assert match.state == "scheduled"

    last = hass.states.get("sensor.feyenoord_last_result")
    assert last.state == "win"
    assert last.attributes["score"] == "0–3"

    position = hass.states.get("sensor.feyenoord_position_eredivisie")
    assert position.state == "2"
    assert position.attributes["points"] == 29
    assert len(position.attributes["table"]) == 2

    assert hass.states.get("binary_sensor.feyenoord_playing").state == "off"
    # ESPN has no request quota, so no quota sensor.
    assert hass.states.get("sensor.espn_api_requests_remaining_today") is None
    assert next_match.attributes["attribution"] == "Data provided by ESPN"

    calendar = hass.states.get("calendar.feyenoord_matches")
    assert calendar.attributes["message"] == "Feyenoord – Ajax"


async def test_calendar_events_dutch(
    hass: HomeAssistant,
    freezer: FrozenDateTimeFactory,
    fake_provider: FakeProvider,
    config_entry: MockConfigEntry,
) -> None:
    freezer.move_to(NOW - timedelta(hours=1))
    await setup_entry(hass, config_entry)
    result = await hass.services.async_call(
        "calendar",
        "get_events",
        {
            "entity_id": "calendar.feyenoord_matches",
            "start_date_time": NOW - timedelta(days=30),
            "duration": {"days": 60},
        },
        blocking=True,
        return_response=True,
    )
    events = result["calendar.feyenoord_matches"]["events"]
    assert [e["summary"] for e in events] == ["Vitesse 0–3 Feyenoord", "Feyenoord – Ajax", "Ajax – Feyenoord"]
    assert "Stadion: Stadion Feijenoord, Rotterdam" in events[1]["description"]
    assert "Competitie: Eredivisie" in events[1]["description"]
    assert "Aftraptijd nog niet bevestigd" in events[2]["description"]
    assert events[1]["location"] == "Stadion Feijenoord, Rotterdam"


async def test_auth_failure_starts_reauth(
    hass: HomeAssistant, fake_provider: FakeProvider, config_entry: MockConfigEntry
) -> None:
    fake_provider.fail_with = ProviderAuthError("token")
    config_entry.add_to_hass(hass)
    await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()
    assert config_entry.state is ConfigEntryState.SETUP_ERROR
    flows = hass.config_entries.flow.async_progress()
    assert any(f["context"]["source"] == "reauth" for f in flows)


async def test_unload(
    hass: HomeAssistant, fake_provider: FakeProvider, config_entry: MockConfigEntry
) -> None:
    await setup_entry(hass, config_entry)
    assert await hass.config_entries.async_unload(config_entry.entry_id)
    assert config_entry.state is ConfigEntryState.NOT_LOADED


async def test_relegation_replaces_position_sensor(
    hass: HomeAssistant,
    freezer: FrozenDateTimeFactory,
    fake_provider: FakeProvider,
    config_entry: MockConfigEntry,
) -> None:
    """After a relegation the old league's position sensor goes, the new one comes."""
    from custom_components.soccer_tracker.models import TeamSchedule
    from homeassistant.helpers import entity_registry as er

    from .helpers import AJAX, EREDIVISIE, FEYENOORD, KKD, VITESSE, fixture, table

    freezer.move_to(NOW - timedelta(hours=1))
    await setup_entry(hass, config_entry)
    assert hass.states.get("sensor.feyenoord_position_eredivisie").state == "2"

    # Half a year later: Feyenoord plays in the Keuken Kampioen Divisie.
    later = NOW + timedelta(days=200)
    freezer.move_to(later)
    fake_provider.schedules[FEYENOORD.id] = TeamSchedule(
        competitions=[EREDIVISIE, KKD],
        fixtures=[
            fixture("1001", NOW - timedelta(days=7), VITESSE, FEYENOORD, status="finished", goals=(0, 3)),
            fixture(
                "2001",
                later - timedelta(days=3),
                FEYENOORD,
                VITESSE,
                status="finished",
                goals=(2, 0),
                competition=KKD,
            ),
            fixture("2002", later + timedelta(days=4), AJAX, FEYENOORD, competition=KKD),
        ],
    )
    fake_provider.tables[KKD.key] = table(KKD, [(FEYENOORD, 3), (VITESSE, 0)])
    data = config_entry.runtime_data
    await data.schedule.async_refresh()
    await data.standings.async_refresh()
    await hass.async_block_till_done()

    registry = er.async_get(hass)
    assert registry.async_get("sensor.feyenoord_position_eredivisie") is None
    assert hass.states.get("sensor.feyenoord_position_eredivisie") is None
    assert hass.states.get("sensor.feyenoord_position_keuken_kampioen_divisie").state == "1"
