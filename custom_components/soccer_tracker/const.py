"""Constants for the Soccer Tracker integration."""

from __future__ import annotations

from datetime import timedelta
from typing import Final

DOMAIN: Final = "soccer_tracker"

# Dashboard cards, served by the integration (frontend/soccer-tracker-card.js).
FRONTEND_URL: Final = "/soccer_tracker/soccer-tracker-card.js"

API_TIMEOUT: Final = 20
TEAM_SEARCH_MIN_LENGTH: Final = 3

# Data providers
CONF_PROVIDER: Final = "provider"
PROVIDER_ESPN: Final = "espn"
PROVIDER_API_FOOTBALL: Final = "api_football"
PROVIDERS: Final = [PROVIDER_ESPN, PROVIDER_API_FOOTBALL]
PROVIDER_TITLES: Final = {PROVIDER_ESPN: "ESPN", PROVIDER_API_FOOTBALL: "API-Football"}

# Config entry data / options
CONF_LANGUAGE: Final = "language"
CONF_LIVE_INTERVAL: Final = "live_interval"
CONF_PREMATCH_WINDOW: Final = "prematch_window"

# Team subentry data
SUBENTRY_TYPE_TEAM: Final = "team"
CONF_TEAM_ID: Final = "team_id"
CONF_TEAM_NAME: Final = "team_name"
CONF_TEAM_COUNTRY: Final = "team_country"
CONF_TEAM_NATIONAL: Final = "national"
CONF_TEAM_LOGO: Final = "logo"
CONF_TEAM_TYPE: Final = "team_type"
CONF_QUERY: Final = "query"
CONF_TEAMS: Final = "teams"
CONF_SEARCH_MORE: Final = "search_more"

TEAM_TYPE_CLUB: Final = "club"
TEAM_TYPE_NATIONAL: Final = "national"

# Languages. Adding a language: add translations/<code>.json and
# messages/<code>.json, then add the code here (see docs/languages.md).
SUPPORTED_LANGUAGES: Final = ["en", "nl"]
DEFAULT_LANGUAGE: Final = "en"

DEFAULT_LIVE_INTERVAL: Final = 15
MIN_LIVE_INTERVAL: Final = 15
MAX_LIVE_INTERVAL: Final = 300
DEFAULT_PREMATCH_WINDOW: Final = 15
MAX_PREMATCH_WINDOW: Final = 120

SCHEDULE_INTERVAL: Final = timedelta(hours=6)
STANDINGS_INTERVAL: Final = timedelta(hours=12)
IDLE_INTERVAL: Final = timedelta(minutes=1)
# How long after kick-off a match that never reported "finished" is polled.
MATCH_MAX_DURATION: Final = timedelta(hours=3, minutes=30)
# Assumed duration of a match for calendar events.
MATCH_CALENDAR_DURATION: Final = timedelta(hours=2)
# Competitions without a match in this period are no longer followed
# (e.g. the old league after promotion or relegation).
COMPETITION_ACTIVE_WINDOW: Final = timedelta(days=120)
# How long a finished match stays the "current" match on the match sensor.
FINISHED_DISPLAY_WINDOW: Final = timedelta(hours=6)

# Match states. Providers map their status codes to these keys.
STATES_SCHEDULED: Final = frozenset({"scheduled"})
STATES_LIVE: Final = frozenset(
    {
        "first_half",
        "half_time",
        "second_half",
        "extra_time",
        "break_time",
        "penalties",
        "suspended",
        "interrupted",
        "live",
    }
)
STATES_FINISHED: Final = frozenset(
    {"finished", "finished_after_extra_time", "finished_after_penalties", "awarded", "walkover"}
)
STATES_CANCELLED: Final = frozenset({"postponed", "cancelled", "abandoned"})
STATE_NO_MATCH: Final = "no_match"
MATCH_STATES: Final = sorted(
    {*STATES_SCHEDULED, *STATES_LIVE, *STATES_FINISHED, *STATES_CANCELLED, STATE_NO_MATCH}
)

RESULT_WIN: Final = "win"
RESULT_DRAW: Final = "draw"
RESULT_LOSS: Final = "loss"

# Events fired on the Home Assistant event bus.
EVENT_GOAL: Final = f"{DOMAIN}_goal"
EVENT_MISSED_PENALTY: Final = f"{DOMAIN}_missed_penalty"
EVENT_CARD: Final = f"{DOMAIN}_card"
EVENT_SUBSTITUTION: Final = f"{DOMAIN}_substitution"
EVENT_VAR: Final = f"{DOMAIN}_var"
EVENT_STATUS_CHANGED: Final = f"{DOMAIN}_status_changed"

ISSUE_PLAN_RESTRICTION: Final = "plan_restriction"
ISSUE_QUOTA_EXHAUSTED: Final = "quota_exhausted"
