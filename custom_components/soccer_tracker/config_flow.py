"""Config flow for Soccer Tracker."""

from __future__ import annotations

from collections.abc import Mapping
import logging
import re
from typing import Any

import voluptuous as vol

from homeassistant.config_entries import (
    ConfigEntry,
    ConfigFlow,
    ConfigFlowResult,
    ConfigSubentryData,
    ConfigSubentryFlow,
    OptionsFlow,
    SubentryFlowResult,
)
from homeassistant.const import CONF_API_KEY
from homeassistant.core import callback
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.selector import (
    BooleanSelector,
    NumberSelector,
    NumberSelectorConfig,
    NumberSelectorMode,
    SelectOptionDict,
    SelectSelector,
    SelectSelectorConfig,
    SelectSelectorMode,
    TextSelector,
    TextSelectorConfig,
    TextSelectorType,
)

from .const import (
    CONF_LANGUAGE,
    CONF_LIVE_INTERVAL,
    CONF_PREMATCH_WINDOW,
    CONF_PROVIDER,
    CONF_QUERY,
    CONF_SEARCH_MORE,
    CONF_TEAM_COUNTRY,
    CONF_TEAM_ID,
    CONF_TEAM_LOGO,
    CONF_TEAM_NAME,
    CONF_TEAM_NATIONAL,
    CONF_TEAM_TYPE,
    CONF_TEAMS,
    DEFAULT_LIVE_INTERVAL,
    DEFAULT_PREMATCH_WINDOW,
    DOMAIN,
    MAX_LIVE_INTERVAL,
    MAX_PREMATCH_WINDOW,
    MIN_LIVE_INTERVAL,
    PROVIDER_API_FOOTBALL,
    PROVIDER_ESPN,
    PROVIDER_TITLES,
    PROVIDERS,
    SUBENTRY_TYPE_TEAM,
    SUPPORTED_LANGUAGES,
    TEAM_SEARCH_MIN_LENGTH,
    TEAM_TYPE_CLUB,
    TEAM_TYPE_NATIONAL,
)
from .i18n import resolve_language
from .models import AccountInfo, Team
from .providers import (
    Provider,
    ProviderAuthError,
    ProviderError,
    ProviderPlanError,
    create_provider,
)

_LOGGER = logging.getLogger(__name__)

API_KEY_SCHEMA = vol.Schema(
    {vol.Required(CONF_API_KEY): TextSelector(TextSelectorConfig(type=TextSelectorType.PASSWORD))}
)


def _settings_schema(defaults: Mapping[str, Any]) -> vol.Schema:
    return vol.Schema(
        {
            vol.Required(CONF_LANGUAGE, default=defaults[CONF_LANGUAGE]): SelectSelector(
                SelectSelectorConfig(
                    options=SUPPORTED_LANGUAGES,
                    translation_key=CONF_LANGUAGE,
                    mode=SelectSelectorMode.DROPDOWN,
                )
            ),
            vol.Required(CONF_LIVE_INTERVAL, default=defaults[CONF_LIVE_INTERVAL]): NumberSelector(
                NumberSelectorConfig(
                    min=MIN_LIVE_INTERVAL,
                    max=MAX_LIVE_INTERVAL,
                    step=5,
                    unit_of_measurement="s",
                    mode=NumberSelectorMode.BOX,
                )
            ),
            vol.Required(CONF_PREMATCH_WINDOW, default=defaults[CONF_PREMATCH_WINDOW]): NumberSelector(
                NumberSelectorConfig(
                    min=0,
                    max=MAX_PREMATCH_WINDOW,
                    step=5,
                    unit_of_measurement="min",
                    mode=NumberSelectorMode.BOX,
                )
            ),
        }
    )


def _clean_settings(user_input: Mapping[str, Any]) -> dict[str, Any]:
    return {
        CONF_LANGUAGE: user_input[CONF_LANGUAGE],
        CONF_LIVE_INTERVAL: int(user_input[CONF_LIVE_INTERVAL]),
        CONF_PREMATCH_WINDOW: int(user_input[CONF_PREMATCH_WINDOW]),
    }


def _search_schema(defaults: Mapping[str, Any] | None = None) -> vol.Schema:
    defaults = defaults or {}
    return vol.Schema(
        {
            vol.Required(
                CONF_TEAM_TYPE, default=defaults.get(CONF_TEAM_TYPE, TEAM_TYPE_CLUB)
            ): SelectSelector(
                SelectSelectorConfig(
                    options=[TEAM_TYPE_CLUB, TEAM_TYPE_NATIONAL],
                    translation_key=CONF_TEAM_TYPE,
                    mode=SelectSelectorMode.LIST,
                )
            ),
            vol.Required(CONF_QUERY, default=defaults.get(CONF_QUERY, "")): TextSelector(),
        }
    )


def _team_subentry_data(team: Team) -> dict[str, Any]:
    return {
        CONF_TEAM_ID: team.id,
        CONF_TEAM_NAME: team.name,
        CONF_TEAM_COUNTRY: team.country,
        CONF_TEAM_NATIONAL: team.national,
        CONF_TEAM_LOGO: team.logo,
    }


async def _search(provider: Provider, user_input: Mapping[str, Any]) -> tuple[list[Team], dict[str, str]]:
    """Run a team search; return (teams, errors)."""
    query = str(user_input[CONF_QUERY]).strip()
    if len(query) < TEAM_SEARCH_MIN_LENGTH:
        return [], {CONF_QUERY: "query_too_short"}
    try:
        teams = await provider.search_teams(query)
    except ProviderAuthError:
        return [], {"base": "invalid_auth"}
    except ProviderError as err:
        _LOGGER.debug("Team search failed: %s", err)
        return [], {"base": "cannot_connect"}
    national = user_input[CONF_TEAM_TYPE] == TEAM_TYPE_NATIONAL
    teams = [team for team in teams if team.national == national]
    if not teams:
        return [], {CONF_QUERY: "no_results"}
    return sorted(teams, key=lambda team: _search_rank(team, query)), {}


_YOUTH_OR_WOMEN = re.compile(r"\b(u\d{2}|w|women|vrouwen|jong)\b", re.IGNORECASE)


def _search_rank(team: Team, query: str) -> tuple[bool, bool]:
    """Exact name matches first, then senior men's teams; otherwise keep the provider's order."""
    return (team.name.lower() != query.lower(), bool(_YOUTH_OR_WOMEN.search(team.name)))


class SoccerTrackerConfigFlow(ConfigFlow, domain=DOMAIN):
    """Handle the initial setup: provider, settings and favourite teams."""

    VERSION = 2

    def __init__(self) -> None:
        self._data: dict[str, Any] = {}
        self._account: AccountInfo | None = None
        self._settings: dict[str, Any] = {}
        self._results: dict[str, Team] = {}
        self._selected: dict[str, Team] = {}

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> OptionsFlow:
        return SoccerTrackerOptionsFlow()

    @classmethod
    @callback
    def async_get_supported_subentry_types(
        cls, config_entry: ConfigEntry
    ) -> dict[str, type[ConfigSubentryFlow]]:
        return {SUBENTRY_TYPE_TEAM: TeamSubentryFlow}

    def _provider(self, data: Mapping[str, Any] | None = None) -> Provider:
        return create_provider(async_get_clientsession(self.hass), data or self._data)

    async def _validate(self, data: Mapping[str, Any]) -> tuple[AccountInfo | None, dict[str, str]]:
        try:
            account = await self._provider(data).validate()
        except ProviderAuthError:
            return None, {"base": "invalid_auth"}
        except ProviderPlanError:
            return None, {"base": "subscription_inactive"}
        except ProviderError as err:
            _LOGGER.debug("Provider validation failed: %s", err)
            return None, {"base": "cannot_connect"}
        return account, {}

    async def _accept(self, account: AccountInfo, data: dict[str, Any]) -> ConfigFlowResult:
        if account.unique_id:
            await self.async_set_unique_id(account.unique_id)
            self._abort_if_unique_id_configured()
        self._data = data
        self._account = account
        if data[CONF_PROVIDER] == PROVIDER_API_FOOTBALL:
            return await self.async_step_settings_quota()
        return await self.async_step_settings()

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Step 1: choose the data provider."""
        errors: dict[str, str] = {}
        if user_input is not None:
            if user_input[CONF_PROVIDER] == PROVIDER_API_FOOTBALL:
                return await self.async_step_api_key()
            data = {CONF_PROVIDER: PROVIDER_ESPN}
            account, errors = await self._validate(data)
            if account is not None:
                return await self._accept(account, data)
        schema = vol.Schema(
            {
                vol.Required(CONF_PROVIDER, default=PROVIDER_ESPN): SelectSelector(
                    SelectSelectorConfig(
                        options=PROVIDERS, translation_key=CONF_PROVIDER, mode=SelectSelectorMode.LIST
                    )
                )
            }
        )
        return self.async_show_form(step_id="user", data_schema=schema, errors=errors)

    async def async_step_api_key(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Step 1b: API-Football key."""
        errors: dict[str, str] = {}
        if user_input is not None:
            data = {CONF_PROVIDER: PROVIDER_API_FOOTBALL, CONF_API_KEY: user_input[CONF_API_KEY]}
            account, errors = await self._validate(data)
            if account is not None:
                return await self._accept(account, data)
        return self.async_show_form(
            step_id="api_key",
            data_schema=API_KEY_SCHEMA,
            errors=errors,
            description_placeholders={"signup_url": "https://dashboard.api-football.com/register"},
        )

    def _settings_form(self, step_id: str) -> ConfigFlowResult:
        defaults = {
            CONF_LANGUAGE: resolve_language(self.hass.config.language),
            CONF_LIVE_INTERVAL: DEFAULT_LIVE_INTERVAL,
            CONF_PREMATCH_WINDOW: DEFAULT_PREMATCH_WINDOW,
        }
        account = self._account
        return self.async_show_form(
            step_id=step_id,
            data_schema=_settings_schema(defaults),
            description_placeholders={
                "plan": (account.plan if account else None) or "?",
                "limit": str(account.requests_limit if account and account.requests_limit else "?"),
            },
        )

    async def async_step_settings(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Step 2: language and live update settings."""
        if user_input is not None:
            self._settings = _clean_settings(user_input)
            return await self.async_step_team_search()
        return self._settings_form("settings")

    async def async_step_settings_quota(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Step 2 for providers with a request quota: shows the plan."""
        if user_input is not None:
            return await self.async_step_settings(user_input)
        return self._settings_form("settings_quota")

    async def async_step_team_search(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Step 3: search a team."""
        errors: dict[str, str] = {}
        if user_input is not None:
            teams, errors = await _search(self._provider(), user_input)
            if teams:
                self._results = {team.id: team for team in teams}
                return await self.async_step_team_select()
        return self.async_show_form(
            step_id="team_search",
            data_schema=self.add_suggested_values_to_schema(_search_schema(), user_input or {}),
            errors=errors,
            description_placeholders={
                "selected": ", ".join(t.name for t in self._selected.values()) or "-",
            },
        )

    async def async_step_team_select(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Step 4: pick one or more teams from the search results."""
        errors: dict[str, str] = {}
        if user_input is not None:
            for team_id in user_input.get(CONF_TEAMS, []):
                team = self._results[str(team_id)]
                self._selected[team.id] = team
            if user_input.get(CONF_SEARCH_MORE):
                return await self.async_step_team_search()
            if not self._selected:
                errors["base"] = "no_team_selected"
            else:
                return self._create_entry()
        schema = vol.Schema(
            {
                vol.Optional(CONF_TEAMS, default=[]): SelectSelector(
                    SelectSelectorConfig(
                        options=[
                            SelectOptionDict(value=str(team.id), label=team.label)
                            for team in self._results.values()
                        ],
                        multiple=True,
                        mode=SelectSelectorMode.LIST,
                    )
                ),
                vol.Optional(CONF_SEARCH_MORE, default=False): BooleanSelector(),
            }
        )
        return self.async_show_form(step_id="team_select", data_schema=schema, errors=errors)

    def _create_entry(self) -> ConfigFlowResult:
        subentries = [
            ConfigSubentryData(
                data=_team_subentry_data(team),
                subentry_type=SUBENTRY_TYPE_TEAM,
                title=team.name,
                unique_id=str(team.id),
            )
            for team in self._selected.values()
        ]
        return self.async_create_entry(
            title=PROVIDER_TITLES[self._data[CONF_PROVIDER]],
            data=self._data,
            options=self._settings,
            subentries=subentries,
        )

    async def async_step_reauth(self, entry_data: Mapping[str, Any]) -> ConfigFlowResult:
        """The API key stopped working."""
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            data = {**self._get_reauth_entry().data, CONF_API_KEY: user_input[CONF_API_KEY]}
            account, errors = await self._validate(data)
            if account is not None:
                if account.unique_id:
                    await self.async_set_unique_id(account.unique_id)
                    self._abort_if_unique_id_mismatch(reason="wrong_account")
                return self.async_update_reload_and_abort(
                    self._get_reauth_entry(), data_updates={CONF_API_KEY: user_input[CONF_API_KEY]}
                )
        return self.async_show_form(step_id="reauth_confirm", data_schema=API_KEY_SCHEMA, errors=errors)


class SoccerTrackerOptionsFlow(OptionsFlow):
    """Change language and live update settings."""

    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        if user_input is not None:
            return self.async_create_entry(data=_clean_settings(user_input))
        options = self.config_entry.options
        defaults = {
            CONF_LANGUAGE: options.get(CONF_LANGUAGE, resolve_language(self.hass.config.language)),
            CONF_LIVE_INTERVAL: options.get(CONF_LIVE_INTERVAL, DEFAULT_LIVE_INTERVAL),
            CONF_PREMATCH_WINDOW: options.get(CONF_PREMATCH_WINDOW, DEFAULT_PREMATCH_WINDOW),
        }
        return self.async_show_form(step_id="init", data_schema=_settings_schema(defaults))


class TeamSubentryFlow(ConfigSubentryFlow):
    """Add a favourite team after the initial setup."""

    def __init__(self) -> None:
        self._results: dict[str, Team] = {}

    def _provider(self) -> Provider:
        return create_provider(async_get_clientsession(self.hass), self._get_entry().data)

    def _configured_ids(self) -> set[str]:
        return {
            subentry.unique_id
            for subentry in self._get_entry().subentries.values()
            if subentry.subentry_type == SUBENTRY_TYPE_TEAM and subentry.unique_id
        }

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> SubentryFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            teams, errors = await _search(self._provider(), user_input)
            configured = self._configured_ids()
            teams = [team for team in teams if str(team.id) not in configured]
            if not teams and not errors:
                errors[CONF_QUERY] = "no_new_results"
            if teams:
                self._results = {team.id: team for team in teams}
                return await self.async_step_select()
        return self.async_show_form(
            step_id="user",
            data_schema=self.add_suggested_values_to_schema(_search_schema(), user_input or {}),
            errors=errors,
        )

    async def async_step_select(self, user_input: dict[str, Any] | None = None) -> SubentryFlowResult:
        if user_input is not None:
            team = self._results[str(user_input[CONF_TEAM_ID])]
            return self.async_create_entry(
                title=team.name, data=_team_subentry_data(team), unique_id=str(team.id)
            )
        schema = vol.Schema(
            {
                vol.Required(CONF_TEAM_ID): SelectSelector(
                    SelectSelectorConfig(
                        options=[
                            SelectOptionDict(value=str(team.id), label=team.label)
                            for team in self._results.values()
                        ],
                        mode=SelectSelectorMode.LIST,
                    )
                )
            }
        )
        return self.async_show_form(step_id="select", data_schema=schema)
