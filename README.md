<picture>
  <source media="(prefers-color-scheme: dark)" srcset="custom_components/soccer_tracker/brand/dark_logo@2x.png">
  <img alt="Soccer Tracker" src="custom_components/soccer_tracker/brand/logo@2x.png" height="96">
</picture>

# Soccer Tracker for Home Assistant

Follow your favourite football (soccer) clubs and national teams in Home Assistant:

- **Match calendar** per team, kept up to date with kick-off changes, postponements and results.
- **Next match** sensor with date, time, opponent, home/away, stadium and competition.
- **League positions** for every competition the team plays in, with the full table.
- **Live match data**: status, score, minute and a timeline of goals, cards,
  substitutions and VAR decisions, updated every 15 seconds during a match.
- **Events for automations**: `soccer_tracker_goal`, `soccer_tracker_card`,
  `soccer_tracker_status_changed` and more, each with a ready-to-use message
  for notifications or text-to-speech.
- **Dashboard cards**: a rotating card with upcoming and live matches of your teams
  (logos, date, time, location, live events) and a league table card.
- **Languages**: English and Dutch, set per installation, and built so more languages
  can be added without code changes.

Data comes from **ESPN** (free, no account needed; default) or
[API-Football](https://www.api-football.com/) (official API, paid plan). See
[Data sources](docs/data-source.md) for the differences.

## Quick start

1. Install the integration from the Home Assistant Marketplace (formerly HACS)
   ([installation](docs/installation.md)).
2. Go to **Settings → Devices & services → Add integration → Soccer Tracker**.
3. Choose the data source (ESPN needs nothing else), a language and the live
   update interval.
4. Search for and select your teams, for example *Feyenoord* and *Vitesse*
   (clubs) and *Netherlands* (national team).

Each team becomes a device with these entities (Feyenoord shown as an example):

| Entity | What it shows |
|---|---|
| `calendar.feyenoord_matches` | All matches this season |
| `sensor.feyenoord_next_match` | Kick-off of the next match |
| `sensor.feyenoord_match` | Current match status, score, minute and events |
| `sensor.feyenoord_last_result` | Win, draw or loss in the last match |
| `sensor.feyenoord_position_eredivisie` | League position, with the table as an attribute |
| `binary_sensor.feyenoord_playing` | On while a match is in progress |

## Documentation

- [Overview](docs/index.md)
- [Installation](docs/installation.md)
- [Configuration](docs/configuration.md)
- [Entities](docs/entities.md)
- [Events](docs/events.md)
- [Automation examples](docs/automations.md)
- [Dashboard cards and examples](docs/dashboard.md)
- [Data sources](docs/data-source.md)
- [Languages](docs/languages.md)
- [Troubleshooting and FAQ](docs/troubleshooting.md)
- [Development](docs/development.md)
- [Changelog](CHANGELOG.md)

## Status

Version 0.3.0 is a development release. See the [changelog](CHANGELOG.md).

## License

[MIT](LICENSE)
