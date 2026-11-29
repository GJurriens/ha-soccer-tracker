"""Repair flows for Soccer Tracker."""

from __future__ import annotations

from typing import Any

from homeassistant.components.repairs import ConfirmRepairFlow, RepairsFlow
from homeassistant.core import HomeAssistant

from .const import DOMAIN, ISSUE_PLAN_RESTRICTION


class PlanRestrictionRepairFlow(ConfirmRepairFlow):
    """After upgrading the API-Football plan, reload the entries to try again."""

    async def async_step_confirm(self, user_input: dict[str, str] | None = None) -> Any:
        if user_input is not None:
            for entry in self.hass.config_entries.async_entries(DOMAIN):
                self.hass.config_entries.async_schedule_reload(entry.entry_id)
        return await super().async_step_confirm(user_input)


async def async_create_fix_flow(
    hass: HomeAssistant, issue_id: str, data: dict[str, Any] | None
) -> RepairsFlow:
    """Create the fix flow for a fixable issue."""
    if issue_id == ISSUE_PLAN_RESTRICTION:
        return PlanRestrictionRepairFlow()
    raise ValueError(f"Unknown issue {issue_id}")
