"""Diagnostics for Soccer Tracker."""

from __future__ import annotations

from dataclasses import asdict
from typing import Any

from homeassistant.components.diagnostics import async_redact_data
from homeassistant.const import CONF_API_KEY
from homeassistant.core import HomeAssistant

from . import SoccerTrackerConfigEntry

TO_REDACT = {CONF_API_KEY, "unique_id"}


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant, entry: SoccerTrackerConfigEntry
) -> dict[str, Any]:
    data = entry.runtime_data
    schedule = data.schedule.data or {}
    return {
        "entry": async_redact_data(
            {"data": dict(entry.data), "options": dict(entry.options), "unique_id": entry.unique_id},
            TO_REDACT,
        ),
        "teams": [asdict(team) for team in data.teams],
        "provider": {
            "name": data.provider.name,
            "requests_remaining": data.provider.requests_remaining,
            "requests_limit": data.provider.requests_limit,
            "requests_since_start": data.provider.request_count,
        },
        "coordinators": {
            "schedule": {
                "last_update_success": data.schedule.last_update_success,
                "teams": {
                    team_id: {
                        "competitions": [asdict(c) for c in team_schedule.competitions],
                        "active_competitions": [c.key for c in data.schedule.team_competitions(team_id)],
                        "fixture_count": len(team_schedule.fixtures),
                    }
                    for team_id, team_schedule in schedule.items()
                },
            },
            "standings": {
                "last_update_success": data.standings.last_update_success,
                "competitions": sorted((data.standings.data or {}).keys()),
            },
            "live": {
                "last_update_success": data.live.last_update_success,
                "update_interval": str(data.live.update_interval),
                "fixtures": [f.as_dict() for f in (data.live.data or {}).values()],
            },
        },
    }
