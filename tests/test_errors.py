"""Plan restrictions, quota and translated error messages."""

from __future__ import annotations

import json
from pathlib import Path

from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.soccer_tracker.const import DOMAIN, ISSUE_PLAN_RESTRICTION, ISSUE_QUOTA_EXHAUSTED
from custom_components.soccer_tracker.providers import ProviderPlanError, ProviderRateLimitError
from custom_components.soccer_tracker.repairs import async_create_fix_flow
from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant
from homeassistant.helpers import issue_registry as ir
from homeassistant.setup import async_setup_component

from .helpers import FakeProvider

PLAN_MSG = "plan: Free plans do not have access to this season, try from 2022 to 2024."
BASE = Path(__file__).parent.parent / "custom_components" / "soccer_tracker"


async def test_plan_restriction_stops_retrying(
    hass: HomeAssistant, fake_provider: FakeProvider, config_entry: MockConfigEntry
) -> None:
    fake_provider.fail_with = ProviderPlanError(PLAN_MSG)
    config_entry.add_to_hass(hass)
    await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()

    # SETUP_ERROR, not SETUP_RETRY: no automatic retries that use up requests.
    assert config_entry.state is ConfigEntryState.SETUP_ERROR
    issue = ir.async_get(hass).async_get_issue(DOMAIN, ISSUE_PLAN_RESTRICTION)
    assert issue is not None and issue.is_fixable
    assert issue.translation_placeholders == {"message": PLAN_MSG}
    requests = fake_provider.request_count
    assert requests == 1


async def test_repair_retries_after_upgrade(
    hass: HomeAssistant, fake_provider: FakeProvider, config_entry: MockConfigEntry
) -> None:
    assert await async_setup_component(hass, "repairs", {})
    fake_provider.fail_with = ProviderPlanError(PLAN_MSG)
    config_entry.add_to_hass(hass)
    await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()
    assert config_entry.state is ConfigEntryState.SETUP_ERROR

    fake_provider.fail_with = None  # plan upgraded
    flow = await async_create_fix_flow(hass, ISSUE_PLAN_RESTRICTION, None)
    flow.hass = hass
    flow.handler = DOMAIN
    flow.issue_id = ISSUE_PLAN_RESTRICTION
    result = await flow.async_step_init()
    assert result["step_id"] == "confirm"
    await flow.async_step_confirm({})
    await hass.async_block_till_done()

    assert config_entry.state is ConfigEntryState.LOADED
    assert ir.async_get(hass).async_get_issue(DOMAIN, ISSUE_PLAN_RESTRICTION) is None


async def test_daily_quota_retries(
    hass: HomeAssistant, fake_provider: FakeProvider, config_entry: MockConfigEntry
) -> None:
    fake_provider.fail_with = ProviderRateLimitError("requests: limit reached", daily=True)
    config_entry.add_to_hass(hass)
    await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()
    # The quota resets, so retrying is right here.
    assert config_entry.state is ConfigEntryState.SETUP_RETRY
    assert ir.async_get(hass).async_get_issue(DOMAIN, ISSUE_QUOTA_EXHAUSTED) is not None


def test_error_messages_fully_translated() -> None:
    """Coordinator errors use one translation key per kind, so no English leaks in."""
    source = (BASE / "coordinator.py").read_text()
    keys = {"auth_failed", "plan_restricted"} | {
        f"{kind}_update_failed" for kind in ("schedule", "standings", "live") if f'"{kind}"' in source
    }
    for path in (BASE / "translations").glob("*.json"):
        exceptions = json.loads(path.read_text())["exceptions"]
        assert keys <= set(exceptions), path.name
        for key in keys:
            assert "{what}" not in exceptions[key]["message"]
