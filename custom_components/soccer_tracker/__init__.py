"""The Soccer Tracker integration."""

from __future__ import annotations

from datetime import timedelta
import hashlib
import logging
from pathlib import Path

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.typing import ConfigType

from .const import (
    CONF_LANGUAGE,
    CONF_LIVE_INTERVAL,
    CONF_PREMATCH_WINDOW,
    CONF_PROVIDER,
    CONF_TEAM_COUNTRY,
    CONF_TEAM_ID,
    CONF_TEAM_LOGO,
    CONF_TEAM_NAME,
    CONF_TEAM_NATIONAL,
    DEFAULT_LIVE_INTERVAL,
    DEFAULT_PREMATCH_WINDOW,
    DOMAIN,
    FRONTEND_URL,
    PROVIDER_API_FOOTBALL,
    SUBENTRY_TYPE_TEAM,
)
from .coordinator import (
    LiveCoordinator,
    ScheduleCoordinator,
    SoccerTrackerData,
    StandingsCoordinator,
    TeamConfig,
)
from .i18n import async_get_translator
from .providers import create_provider

_LOGGER = logging.getLogger(__name__)

PLATFORMS: list[Platform] = [Platform.BINARY_SENSOR, Platform.CALENDAR, Platform.SENSOR]

type SoccerTrackerConfigEntry = ConfigEntry[SoccerTrackerData]

CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)
FRONTEND_FILE = Path(__file__).parent / "frontend" / "soccer-tracker-card.js"


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Serve the dashboard cards and load them in the frontend."""
    if "frontend" not in hass.config.components or hass.http is None:
        return True  # e.g. tests or a setup without the frontend
    from homeassistant.components.frontend import add_extra_js_url  # noqa: PLC0415
    from homeassistant.components.http import StaticPathConfig  # noqa: PLC0415

    # Cache-busting: the URL changes whenever the file changes.
    digest = await hass.async_add_executor_job(
        lambda: hashlib.sha256(FRONTEND_FILE.read_bytes()).hexdigest()[:12]
    )
    await hass.http.async_register_static_paths([StaticPathConfig(FRONTEND_URL, str(FRONTEND_FILE), True)])
    add_extra_js_url(hass, f"{FRONTEND_URL}?v={digest}")
    return True


def teams_from_entry(entry: ConfigEntry) -> list[TeamConfig]:
    """Return the favourite teams configured as subentries."""
    return [
        TeamConfig(
            subentry_id=subentry_id,
            team_id=str(subentry.data[CONF_TEAM_ID]),
            name=subentry.data.get(CONF_TEAM_NAME, subentry.title),
            national=bool(subentry.data.get(CONF_TEAM_NATIONAL)),
            country=subentry.data.get(CONF_TEAM_COUNTRY),
            logo=subentry.data.get(CONF_TEAM_LOGO),
        )
        for subentry_id, subentry in entry.subentries.items()
        if subentry.subentry_type == SUBENTRY_TYPE_TEAM
    ]


async def async_migrate_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Migrate old config entries.

    Version 1 only supported API-Football and had no provider field.
    """
    if entry.version > 2:
        return False
    if entry.version == 1:
        hass.config_entries.async_update_entry(
            entry, data={**entry.data, CONF_PROVIDER: PROVIDER_API_FOOTBALL}, version=2
        )
        _LOGGER.debug("Migrated %s to version 2", entry.title)
    return True


async def async_setup_entry(hass: HomeAssistant, entry: SoccerTrackerConfigEntry) -> bool:
    """Set up Soccer Tracker from a config entry."""
    provider = create_provider(async_get_clientsession(hass), entry.data)
    teams = teams_from_entry(entry)
    translator = await async_get_translator(hass, entry.options.get(CONF_LANGUAGE, hass.config.language))

    schedule = ScheduleCoordinator(hass, entry, provider, teams)
    standings = StandingsCoordinator(hass, entry, provider, schedule)
    live = LiveCoordinator(
        hass,
        entry,
        provider,
        schedule,
        standings,
        translator,
        live_interval=timedelta(seconds=entry.options.get(CONF_LIVE_INTERVAL, DEFAULT_LIVE_INTERVAL)),
        prematch_window=timedelta(minutes=entry.options.get(CONF_PREMATCH_WINDOW, DEFAULT_PREMATCH_WINDOW)),
    )

    await schedule.async_config_entry_first_refresh()
    await standings.async_config_entry_first_refresh()
    await live.async_config_entry_first_refresh()

    entry.runtime_data = SoccerTrackerData(
        provider=provider,
        teams=teams,
        schedule=schedule,
        standings=standings,
        live=live,
        translator=translator,
    )
    entry.async_on_unload(entry.add_update_listener(_async_reload_on_change))
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def _async_reload_on_change(hass: HomeAssistant, entry: SoccerTrackerConfigEntry) -> None:
    """Reload when options change or a team is added or removed."""
    await hass.config_entries.async_reload(entry.entry_id)


async def async_unload_entry(hass: HomeAssistant, entry: SoccerTrackerConfigEntry) -> bool:
    """Unload a config entry."""
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
