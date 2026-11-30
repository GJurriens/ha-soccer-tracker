# Changelog

All notable changes are listed here. The format is based on
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the project uses
[semantic versioning](https://semver.org/).

## [Unreleased]

### Planned

- Line-ups before kick-off.

## [0.4.0] - 2026-11-30

### Added

- Integration icon and logo (light and dark), shipped in the integration's `brand/`
  folder so Home Assistant shows it without an entry in the central brands repository.

### Changed

- Installation docs use the Home Assistant Marketplace (formerly HACS).

### Fixed

- Dashboard cards now fill whole rows in the sections view instead of leaving an
  empty band below the card; the leftover space shows extra event or table rows.
- Match card: the kick-off time is no longer cut off by a long stadium name.

## [0.3.0] - 2026-11-29

### Added

- Dashboard cards, loaded automatically: `soccer-tracker-match-card` (rotating
  upcoming/live matches with logos, date, time, location and live events, fixed
  height, team selection) and `soccer-tracker-table-card` (table around your team).
- `home_team_id` and `away_team_id` attributes on the match and next match sensors.

## [0.2.0] - 2026-11-29

### Added

- ESPN as data source: free, no account, and the new default. API-Football stays
  available as an option. The data source is chosen in the first setup step.
- Position sensors of competitions a team no longer plays in (e.g. the old league
  after promotion or relegation) are removed automatically.
- `player_out` in substitution events and the match sensor's event list.

### Changed

- Config entries are version 2; existing API-Football entries are migrated.
- Search results list exact name matches and senior men's teams first, and show
  each team's main competition.
- The API requests sensor only exists for API-Football.
- Substitution events: `player` is now the player coming on (was: going off for
  API-Football).

### Fixed

- A plan restriction (free plan, current season) no longer makes Home Assistant
  retry setup over and over, which used up requests. Setup stops and a repair
  notice offers to try again after upgrading.
- Error messages are fully translated; "schedule", "standings" and "live" were
  shown in English in Dutch messages.

## [0.1.0] - 2026-11-29

### Added

- Setup in the UI: API-Football key, language, live interval, pre-match window, and
  choosing clubs and national teams by search.
- Add or remove teams later as sub-entries; reauthentication when the key is
  rejected; options flow.
- Per team: match calendar, next match, match (status, score, minute, events), last
  result and playing entities, and a position sensor per competition with a table.
- Live polling (default every 15 seconds) only while a followed match is about to
  start or in progress.
- Events: `soccer_tracker_goal`, `_missed_penalty`, `_card`, `_substitution`, `_var`,
  `_status_changed`, with a message in the configured language.
- English and Dutch translations; language catalogue for generated texts.
- Diagnostics, repair issues for plan restrictions and the daily request limit, and
  a diagnostic sensor for remaining requests.
