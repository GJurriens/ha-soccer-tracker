"""Tests for the config flow, options flow, team subentry flow and migration."""

from __future__ import annotations

from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.soccer_tracker.const import DOMAIN, SUBENTRY_TYPE_TEAM
from custom_components.soccer_tracker.providers import ProviderAuthError
from homeassistant import config_entries
from homeassistant.const import CONF_API_KEY
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType

from .conftest import setup_entry
from .helpers import FakeProvider

SETTINGS = {"language": "nl", "live_interval": 15, "prematch_window": 15}


async def _start(hass: HomeAssistant, provider: str) -> dict:
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": config_entries.SOURCE_USER})
    assert result["step_id"] == "user"
    schema = result["data_schema"].schema
    assert next(k for k in schema if k == "provider").default() == "espn"
    return await hass.config_entries.flow.async_configure(result["flow_id"], {"provider": provider})


async def test_espn_flow_with_two_teams(hass: HomeAssistant, fake_provider: FakeProvider) -> None:
    result = await _start(hass, "espn")
    assert result["step_id"] == "settings"

    result = await hass.config_entries.flow.async_configure(result["flow_id"], SETTINGS)
    assert result["step_id"] == "team_search"
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"team_type": "club", "query": "Feyenoord"}
    )
    assert result["step_id"] == "team_select"
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"teams": ["142"], "search_more": True}
    )
    assert result["description_placeholders"]["selected"] == "Feyenoord Rotterdam"

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"team_type": "national", "query": "Netherlands"}
    )
    options = result["data_schema"].schema["teams"].config["options"]
    assert [o["label"] for o in options] == [
        "Netherlands (UEFA Nations League)",
        "Netherlands U21 (uefa.euro_u21_qual)",
    ]
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"teams": ["449"], "search_more": False}
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    entry = result["result"]
    assert entry.title == "ESPN"
    assert entry.version == 2
    assert entry.unique_id == "espn"
    assert entry.data == {"provider": "espn"}
    assert entry.options == SETTINGS
    teams = sorted((s.title, s.unique_id, s.subentry_type) for s in entry.subentries.values())
    assert teams == [
        ("Feyenoord Rotterdam", "142", SUBENTRY_TYPE_TEAM),
        ("Netherlands", "449", SUBENTRY_TYPE_TEAM),
    ]


async def test_api_football_flow(hass: HomeAssistant, fake_quota_provider: FakeProvider) -> None:
    result = await _start(hass, "api_football")
    assert result["step_id"] == "api_key"
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {CONF_API_KEY: "secret"})
    assert result["step_id"] == "settings_quota"
    assert result["description_placeholders"] == {"plan": "Pro", "limit": "7500"}
    result = await hass.config_entries.flow.async_configure(result["flow_id"], SETTINGS)
    assert result["step_id"] == "team_search"
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"team_type": "club", "query": "Feyenoord"}
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"teams": ["142"], "search_more": False}
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["result"].title == "API-Football"
    assert result["result"].data == {"provider": "api_football", CONF_API_KEY: "secret"}
    assert result["result"].unique_id == "test@example.com"


async def test_invalid_key(hass: HomeAssistant, fake_quota_provider: FakeProvider) -> None:
    result = await _start(hass, "api_football")
    fake_quota_provider.fail_with = ProviderAuthError("token")
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {CONF_API_KEY: "bad"})
    assert result["errors"] == {"base": "invalid_auth"}


async def test_search_errors(hass: HomeAssistant, fake_provider: FakeProvider) -> None:
    result = await _start(hass, "espn")
    result = await hass.config_entries.flow.async_configure(result["flow_id"], SETTINGS)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"team_type": "club", "query": "Fe"}
    )
    assert result["errors"] == {"query": "query_too_short"}
    # Feyenoord is a club, so it isn't found as a national team.
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"team_type": "national", "query": "Feyenoord"}
    )
    assert result["errors"] == {"query": "no_results"}
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"team_type": "club", "query": "Feyenoord"}
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"teams": [], "search_more": False}
    )
    assert result["errors"] == {"base": "no_team_selected"}


async def test_espn_already_configured(
    hass: HomeAssistant, fake_provider: FakeProvider, config_entry
) -> None:
    config_entry.add_to_hass(hass)
    result = await _start(hass, "espn")
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"


async def test_add_team_subentry(hass: HomeAssistant, fake_provider: FakeProvider, config_entry) -> None:
    await setup_entry(hass, config_entry)
    result = await hass.config_entries.subentries.async_init(
        (config_entry.entry_id, SUBENTRY_TYPE_TEAM), context={"source": config_entries.SOURCE_USER}
    )
    assert result["step_id"] == "user"
    result = await hass.config_entries.subentries.async_configure(
        result["flow_id"], {"team_type": "club", "query": "Feyenoord"}
    )
    assert result["errors"] == {"query": "no_new_results"}
    result = await hass.config_entries.subentries.async_configure(
        result["flow_id"], {"team_type": "national", "query": "Netherlands"}
    )
    assert result["step_id"] == "select"
    result = await hass.config_entries.subentries.async_configure(result["flow_id"], {"team_id": "449"})
    assert result["type"] is FlowResultType.CREATE_ENTRY
    await hass.async_block_till_done()
    assert sorted(s.title for s in config_entry.subentries.values()) == ["Feyenoord", "Netherlands"]
    assert hass.states.get("sensor.netherlands_next_match") is not None


async def test_options_flow(hass: HomeAssistant, fake_provider: FakeProvider, config_entry) -> None:
    await setup_entry(hass, config_entry)
    result = await hass.config_entries.options.async_init(config_entry.entry_id)
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {"language": "en", "live_interval": 30, "prematch_window": 30}
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    await hass.async_block_till_done()
    assert config_entry.options == {"language": "en", "live_interval": 30, "prematch_window": 30}
    assert config_entry.runtime_data.translator.language == "en"


async def test_reauth(hass: HomeAssistant, fake_quota_provider: FakeProvider) -> None:
    entry = MockConfigEntry(
        domain=DOMAIN,
        version=2,
        title="API-Football",
        unique_id="test@example.com",
        data={"provider": "api_football", CONF_API_KEY: "old"},
    )
    await setup_entry(hass, entry)
    result = await entry.start_reauth_flow(hass)
    assert result["step_id"] == "reauth_confirm"
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {CONF_API_KEY: "new-key"})
    assert result["reason"] == "reauth_successful"
    assert entry.data == {"provider": "api_football", CONF_API_KEY: "new-key"}


async def test_migrate_v1(hass: HomeAssistant, fake_quota_provider: FakeProvider) -> None:
    entry = MockConfigEntry(
        domain=DOMAIN, version=1, title="API-Football", unique_id="test@example.com", data={CONF_API_KEY: "k"}
    )
    await setup_entry(hass, entry)
    assert entry.version == 2
    assert entry.data == {CONF_API_KEY: "k", "provider": "api_football"}
