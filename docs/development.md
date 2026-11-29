# Development

## Repository layout

```
custom_components/soccer_tracker/
  __init__.py        setup/unload/migration, builds provider + coordinators, teams from subentries
  providers/
    base.py          Provider interface and errors
    espn.py          ESPN provider (default)
    api_football.py  API-Football provider
    __init__.py      create_provider() from config entry data
  models.py          provider-neutral dataclasses
  coordinator.py     Schedule, Standings and Live coordinators; event detection
  config_flow.py     setup flow, options flow, team subentry flow, reauth
  entity.py          base entity per team (device per team)
  sensor.py          next match, match, last result, position, requests remaining
  binary_sensor.py   playing
  calendar.py        match calendar
  diagnostics.py     diagnostics download
  repairs.py         repair flow: reload after upgrading the API-Football plan
  i18n.py            generated texts (calendar, event messages)
  strings.json       English UI strings (source)
  translations/      UI translations (en.json = copy of strings.json)
  messages/          generated-text catalogues per language
  icons.json         entity icons
  brand/             integration icon and logo (PNG, light/dark, @2x); source
                     drawing in docs/images/icon.svg
  frontend/soccer-tracker-card.js  dashboard cards (plain JS, no build step); served at
                     /soccer_tracker/soccer-tracker-card.js and loaded via add_extra_js_url
docs/                user and developer documentation
tests/               pytest suite (pytest-homeassistant-custom-component)
tests/fixtures/espn/ trimmed real ESPN responses used by tests/test_espn.py
scripts/smoke_espn.py  runs the ESPN provider against the live endpoints
```

## Architecture

- **One config entry per data source** (ESPN once, API-Football once per account).
  `data` holds `provider` (and `api_key` for API-Football); `options` hold language,
  live interval and pre-match window. Config entry version 2; version 1 entries
  (API-Football only, no `provider`) are migrated in `async_migrate_entry`.
- **Providers** (`providers/`) turn their API into the models in `models.py`: string
  IDs, match status as one of the state keys in `const.MATCH_STATES`, normalized
  event kinds/details. Coordinators and entities never see provider formats.
- **One subentry per followed team** (type `team`, unique ID = the provider's team
  ID). The initial flow creates them in one go; the subentry flow adds more. Any
  subentry change reloads the entry.
- **Coordinators** (`coordinator.py`):
  - `ScheduleCoordinator`: `provider.team_schedule()` per team. Keeps the previous
    data of a team when its update fails. `team_competitions()` returns only
    competitions with a match in the last 120 days or upcoming, which is how
    promotion/relegation is handled.
  - `StandingsCoordinator`: `provider.standings()` for every active competition.
  - `LiveCoordinator`: ticks every minute without requests. When a followed fixture
    is between *kick-off − pre-match window* and *kick-off + 3.5 h* and not
    finished, it switches to the live interval and calls `provider.live_fixtures()`.
    On full time it keeps the final fixture and requests a schedule and standings
    refresh.
- **Event detection** (`LiveCoordinator._process`): the first time a fixture is seen
  its state is recorded without firing anything (so a restart doesn't replay
  events). After that:
  - goals are detected from the score and enriched with a matching new goal event,
    if present;
  - other events are keyed by their ID (ESPN) or by
    `(kind, detail, team, minute, extra, n-th occurrence)` (API-Football), so a later
    player-name correction doesn't fire twice;
  - a generic `live` status while the match already has a specific live status
    (ESPN during VAR checks) is ignored;
  - status changes fire `status_changed`.
- **Entities** listen to all three coordinators and pick data via
  `team_fixtures()` (schedule with live data overlaid), `current_fixture()`,
  `next_fixture()` and `last_fixture()`.
- **Position sensors** are added per active competition with a table and removed from
  the entity registry when the competition is no longer active (`sensor.py`).
- **Errors**: `ProviderAuthError` → `ConfigEntryAuthFailed` (reauth);
  `ProviderPlanError` → `ConfigEntryError` (no retries) plus a fixable repair issue
  that reloads the entry; daily `ProviderRateLimitError` → repair issue; others →
  `UpdateFailed`. API-Football returns most errors as HTTP 200 with an `errors`
  object; `providers/api_football.py` maps them.

## Adding a data source

1. Create `providers/<name>.py` with a class implementing `providers.base.Provider`
   (`validate`, `search_teams`, `team_schedule`, `live_fixtures`, `standings`) that
   returns the models from `models.py`. Map statuses to `const.MATCH_STATES` and
   event types to the kinds/details documented in `models.MatchEvent`.
2. Add a `PROVIDER_<NAME>` constant to `PROVIDERS` and `PROVIDER_TITLES` in
   `const.py`, and a branch in `providers/create_provider()`.
3. Add the option to `selector.provider.options` in `strings.json` and every
   `translations/*.json`; if it needs credentials, add a config flow step.
4. Add tests with real (trimmed) responses in `tests/fixtures/<name>/`, and
   document it in `docs/data-source.md`.

## Running the tests

Home Assistant requires Python 3.14. `run-tests.sh` runs the suite in a
`python:3.14-slim` container and creates `.venv-docker` on first use:

```bash
./run-tests.sh              # all tests
./run-tests.sh -k live -vv  # a subset
```

Integration tests use `tests/helpers.py:FakeProvider`, which works at model level.
The providers are tested separately: `tests/test_espn.py` against trimmed real ESPN
responses in `tests/fixtures/espn/`, `tests/test_api_football.py` against
API-Football-format responses.

To check the ESPN provider against the live endpoints:

```bash
docker run --rm -v "$PWD:/src" -w /src python:3.14-slim \
  .venv-docker/bin/python -I scripts/smoke_espn.py Vitesse Feyenoord Netherlands
```

## Dashboard cards

`frontend/soccer-tracker-card.js` is plain JavaScript without a build step or
dependencies. `async_setup` serves it and registers it with the frontend; the URL
carries a hash of the file so browsers load new versions. The cards find the
integration's match sensors through `hass.entities` (`platform` and
`translation_key == "match"`). Check the syntax with `node --check`. To see the
cards, add them to a dashboard on a development instance (see below).

## Testing on a real Home Assistant

Use a separate development instance, not your production Home Assistant: a Home
Assistant OS virtual machine, a container, or the
[devcontainer](https://developers.home-assistant.io/docs/development_environment).

1. Copy `custom_components/soccer_tracker` to `/config/custom_components/` on the
   instance (Samba, SSH or Studio Code Server add-on).
2. Restart Home Assistant (**Settings → System → Restart**).
3. Add the integration and enable debug logging:

   ```yaml
   logger:
     logs:
       custom_components.soccer_tracker: debug
   ```

4. After code changes, copy the files again and restart. Browsers load the new card
   version automatically.

## Conventions

- Follow the Home Assistant [integration quality scale](https://developers.home-assistant.io/docs/core/integration-quality-scale/)
  rules where they apply to custom integrations: config flow with
  `data_description`, translations for entities, exceptions and issues,
  reauthentication, diagnostics, `has_entity_name`, `runtime_data`, and tests for
  the config flow.
- No YAML configuration.
- Every new user-facing string goes into `strings.json`, `translations/en.json` and
  every other language; every generated text goes into all `messages/*.json`.
- Update `CHANGELOG.md` and the docs in the same change.

## Releasing

1. Update `version` in `manifest.json` and add a section to `CHANGELOG.md`.
2. Tag the commit `vX.Y.Z`.
