# Soccer Tracker

Soccer Tracker is a custom integration for Home Assistant that follows football
(soccer) teams: their fixtures, league tables and live matches.

## What it does

| Feature | How |
|---|---|
| Choose favourite teams | During setup, search for clubs and national teams and tick the ones to follow. Add or remove teams later. |
| Match calendar | One calendar per team, with every match of the current season(s). Finished matches show the result. |
| Next match | A sensor with the kick-off time, and attributes for opponent, home/away, stadium, city and competition. |
| Standings | A position sensor per team per competition with a table, with the full table as an attribute. |
| Live matches | During a match the integration polls every 15 seconds (configurable) for score, minute and events. |
| Automations | Goals, cards, substitutions, VAR decisions, missed penalties and status changes are fired as Home Assistant events. |
| Data sources | ESPN (free, default) or API-Football (paid); see [Data sources](data-source.md). |
| Promotion and relegation | Handled automatically; see [Configuration](configuration.md#promotion-and-relegation). |
| Languages | English and Dutch; see [Languages](languages.md). |

## How it works

```
                 every 6 h                every 12 h + after full time
ESPN or      ──► Schedule coordinator ──► Standings coordinator
API-Football
     ▲               │ fixtures              │ tables
     │               ▼                       ▼
     │  every 15 s  Live coordinator ──► entities (sensors, calendar, binary sensor)
     └───────────── (only while a match       │
                     is about to start         └──► events on the event bus
                     or in progress)
```

- The **schedule** (competitions and fixtures of each team) is refreshed every 6 hours.
- **Standings** are refreshed every 12 hours and right after a favourite team's match ends.
- The **live** updater checks every minute whether a favourite team's match is about
  to start. This check makes no requests. From 15 minutes before kick-off
  (configurable) until the match ends, it polls the data source at the live update interval.

## Requirements

- Home Assistant 2025.4 or newer.
- Nothing else with the default data source, ESPN. Optionally an API-Football key
  with a paid plan; see [Data sources](data-source.md).

## Next steps

- [Install the integration](installation.md)
- [Configure it](configuration.md)
