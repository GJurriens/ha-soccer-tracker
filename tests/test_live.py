"""Tests for live polling and match events."""

from __future__ import annotations

from datetime import timedelta

from freezegun.api import FrozenDateTimeFactory
from pytest_homeassistant_custom_component.common import (
    MockConfigEntry,
    async_capture_events,
    async_fire_time_changed,
)

from custom_components.soccer_tracker.const import (
    EVENT_CARD,
    EVENT_GOAL,
    EVENT_STATUS_CHANGED,
    EVENT_SUBSTITUTION,
    IDLE_INTERVAL,
)
from homeassistant.core import HomeAssistant

from .conftest import KICKOFF, MATCH, NOW, setup_entry
from .helpers import AJAX, FEYENOORD, FakeProvider, event


async def _tick(hass: HomeAssistant, freezer: FrozenDateTimeFactory, seconds: float) -> None:
    freezer.tick(timedelta(seconds=seconds))
    async_fire_time_changed(hass)
    await hass.async_block_till_done()


async def test_idle_does_not_poll(
    hass: HomeAssistant,
    freezer: FrozenDateTimeFactory,
    fake_provider: FakeProvider,
    config_entry: MockConfigEntry,
) -> None:
    freezer.move_to(NOW - timedelta(hours=2))
    await setup_entry(hass, config_entry)
    await _tick(hass, freezer, 600)
    assert fake_provider.live_calls == []
    assert config_entry.runtime_data.live.update_interval == IDLE_INTERVAL


async def test_match_events(
    hass: HomeAssistant,
    freezer: FrozenDateTimeFactory,
    fake_provider: FakeProvider,
    config_entry: MockConfigEntry,
) -> None:
    goals = async_capture_events(hass, EVENT_GOAL)
    cards = async_capture_events(hass, EVENT_CARD)
    subs = async_capture_events(hass, EVENT_SUBSTITUTION)
    statuses = async_capture_events(hass, EVENT_STATUS_CHANGED)

    freezer.move_to(NOW)  # 10 minutes before kick-off: inside the pre-match window
    await setup_entry(hass, config_entry)
    assert fake_provider.live_calls == [["1002"]]
    assert config_entry.runtime_data.live.update_interval == timedelta(seconds=15)

    # Kick-off.
    fake_provider.set_live(MATCH, status="first_half", elapsed=1, goals_home=0, goals_away=0, events=())
    await _tick(hass, freezer, 15)
    assert [e.data["status"] for e in statuses] == ["first_half"]
    assert statuses[0].data["message"] == "Aftrap: Feyenoord – Ajax"
    assert hass.states.get("binary_sensor.feyenoord_playing").state == "on"
    assert hass.states.get("sensor.feyenoord_match").state == "first_half"

    # Score changes before the goal shows up in the event list.
    fake_provider.set_live(MATCH, status="first_half", elapsed=12, goals_home=1, goals_away=0, events=())
    await _tick(hass, freezer, 15)
    assert len(goals) == 1
    assert goals[0].data["team"] == "Feyenoord"
    assert goals[0].data["for_favourite"] is True
    assert goals[0].data["player"] is None
    assert goals[0].data["message"] == "GOAL! Feyenoord 1–0 Ajax"

    # The goal event arrives later, plus a card: only the card fires.
    events = [
        event("goal", "normal_goal", FEYENOORD, 11, "S. Giménez", event_id="e1"),
        event("card", "yellow_card", AJAX, 14, "J. Henderson", event_id="e2"),
    ]
    fake_provider.set_live(
        MATCH, status="first_half", elapsed=15, goals_home=1, goals_away=0, events=tuple(events)
    )
    await _tick(hass, freezer, 15)
    assert len(goals) == 1
    assert len(cards) == 1
    assert cards[0].data["message"] == "Gele kaart: J. Henderson (Ajax, 14')"
    assert cards[0].data["for_favourite"] is False

    # Equaliser with its event in the same poll, then a substitution.
    events = [
        *events,
        event("goal", "penalty", AJAX, 30, "B. Brobbey", event_id="e3"),
        event(
            "substitution",
            "substitution",
            FEYENOORD,
            31,
            "I. Hadj Moussa",
            player_out="Q. Timber",
            event_id="e4",
        ),
    ]
    fake_provider.set_live(
        MATCH, status="first_half", elapsed=31, goals_home=1, goals_away=1, events=tuple(events)
    )
    await _tick(hass, freezer, 15)
    assert len(goals) == 2
    assert goals[1].data["player"] == "B. Brobbey"
    assert goals[1].data["detail"] == "penalty"
    assert goals[1].data["message"] == "GOAL! Feyenoord 1–1 Ajax – B. Brobbey (30'), strafschop"
    assert subs[0].data["player_in"] == "I. Hadj Moussa"
    assert subs[0].data["player_out"] == "Q. Timber"

    match = hass.states.get("sensor.feyenoord_match")
    assert match.attributes["score"] == "1–1"
    assert match.attributes["minute"] == 31
    assert len(match.attributes["events"]) == 4

    # Full time: final state kept, schedule and standings refreshed.
    calls_before = fake_provider.request_count
    fake_provider.set_live(
        MATCH, status="finished", elapsed=90, goals_home=1, goals_away=1, events=tuple(events)
    )
    await _tick(hass, freezer, 15)
    assert statuses[-1].data["status"] == "finished"
    assert statuses[-1].data["message"] == "Einde wedstrijd: Feyenoord 1–1 Ajax"
    assert fake_provider.request_count > calls_before + 1
    assert hass.states.get("sensor.feyenoord_match").state == "finished"
    assert hass.states.get("binary_sensor.feyenoord_playing").state == "off"

    # No more polling for the finished match.
    polls = len(fake_provider.live_calls)
    await _tick(hass, freezer, 120)
    assert len(fake_provider.live_calls) == polls


async def test_restart_mid_match_does_not_replay(
    hass: HomeAssistant,
    freezer: FrozenDateTimeFactory,
    fake_provider: FakeProvider,
    config_entry: MockConfigEntry,
) -> None:
    goals = async_capture_events(hass, EVENT_GOAL)
    statuses = async_capture_events(hass, EVENT_STATUS_CHANGED)
    events = [event("goal", "normal_goal", FEYENOORD, 11, "S. Giménez", event_id="e1")]
    fake_provider.set_live(
        MATCH, status="second_half", elapsed=60, goals_home=1, goals_away=0, events=tuple(events)
    )
    freezer.move_to(KICKOFF + timedelta(minutes=65))
    await setup_entry(hass, config_entry)
    await _tick(hass, freezer, 15)
    assert goals == []
    assert statuses == []
    assert hass.states.get("sensor.feyenoord_match").state == "second_half"


async def test_generic_in_progress_status_is_ignored(
    hass: HomeAssistant,
    freezer: FrozenDateTimeFactory,
    fake_provider: FakeProvider,
    config_entry: MockConfigEntry,
) -> None:
    """ESPN flips SECOND_HALF -> IN_PROGRESS -> SECOND_HALF during a VAR check."""
    statuses = async_capture_events(hass, EVENT_STATUS_CHANGED)
    fake_provider.set_live(MATCH, status="second_half", elapsed=60, goals_home=0, goals_away=0, events=())
    freezer.move_to(KICKOFF + timedelta(minutes=65))
    await setup_entry(hass, config_entry)
    fake_provider.set_live(MATCH, status="live", elapsed=61, goals_home=0, goals_away=0, events=())
    await _tick(hass, freezer, 15)
    assert hass.states.get("sensor.feyenoord_match").state == "second_half"
    fake_provider.set_live(MATCH, status="second_half", elapsed=62, goals_home=0, goals_away=0, events=())
    await _tick(hass, freezer, 15)
    assert statuses == []
