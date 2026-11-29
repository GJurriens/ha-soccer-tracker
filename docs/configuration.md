# Configuration

Soccer Tracker is set up in the UI: **Settings → Devices & services → Add
integration → Soccer Tracker**. There is no YAML configuration.

## Setup steps

### 1. Choose a data source

| Option | Description |
|---|---|
| ESPN (free, no account) | Default. No further input needed. |
| API-Football (API key, paid plan) | Asks for the API key from your [API-Football dashboard](https://dashboard.api-football.com/); it is checked right away. |

See [Data sources](data-source.md) for the differences. ESPN can be added once;
each API-Football account can be added once. Both can be configured at the same
time, as separate entries.

### 2. Settings

With API-Football the form also shows your plan and its daily request limit.

| Field | Default | Description |
|---|---|---|
| Language | Your Home Assistant language if supported, else English | Language of the texts the integration writes itself: calendar events and the `message` in events. See [Languages](languages.md). |
| Live update interval | 15 s | How often a match in progress is updated (15–300 s). Both data sources refresh live data about every 15 seconds, so a lower value would not be faster. |
| Start live updates before kick-off | 15 min | How long before kick-off live polling starts (0–120 min), so the kick-off and late kick-off changes are picked up. |

### 3. Choose your teams

| Field | Description |
|---|---|
| Type of team | **Club** or **National team**. Searches only return teams of this type. |
| Team name | At least 3 characters. Both sources use English names, e.g. *Netherlands*, not *Nederland*. |

### 4. Select teams

Tick one or more teams in the results. Each result shows the team's main
competition, e.g. *Feyenoord Rotterdam (Dutch Eredivisie)* or *Netherlands (UEFA
Nations League)*. Youth and women's teams are separate teams (for example
*Netherlands U21*, or *Netherlands (FIFA Women's World Cup Qualifying - UEFA)*).
Exact name matches and senior men's teams are listed first.

- Turn on **Search for another team** to run another search before finishing, for
  example to add a national team after your clubs.
- Turn it off and submit to finish setup.

Example: search *Vitesse* (club) → tick Vitesse, search more → *Feyenoord* (club)
→ tick Feyenoord, search more → *Netherlands* (national team) → tick Netherlands → submit.

## Add or remove teams later

Each team is a sub-entry of the integration entry.

- **Add**: open **Settings → Devices & services → Soccer Tracker** and select
  **Add team**. Teams you already follow are not listed in the results.
- **Remove**: open the ⋮ menu next to the team and select **Delete**. Its device and
  entities are removed.

The integration reloads after each change.

## Promotion and relegation

Nothing needs to be changed. The schedule follows the team, not a league:

1. The new season's matches appear in the calendar within 6 hours after the data
   source publishes them.
2. A position sensor for the new league is added automatically, e.g.
   *Position Eredivisie* after promotion.
3. The old league's position sensor is removed once the team has not played in that
   league for 120 days. Automations and dashboards that use it must be pointed at
   the new sensor.

The same applies to cups, European competitions and national team tournaments.

## Options

**Settings → Devices & services → Soccer Tracker → Configure** changes the
language, the live update interval and the pre-match window. Changing the language
changes texts from then on; calendar events are generated on request, so they
change right away.

## API key replaced or expired (API-Football)

When API-Football rejects the key, Home Assistant asks you to re-authenticate
(a notification on **Settings → Devices & services**). Enter a new key for the same account. A key for a different account is
refused, because the teams and options belong to the original entry.
