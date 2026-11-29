# Dashboard

Soccer Tracker comes with two dashboard cards. They are loaded automatically when
the integration is installed; you don't need to add a resource. In the dashboard
editor, choose **Add card** and search for *Soccer Tracker*. Both cards can be set
up in the visual editor or in YAML.

Both cards have a **fixed height**: the space for live events and table rows is
always reserved, so the dashboard doesn't jump when a match starts or the card
rotates to another match.

## Matches card

![Matches card during a live match](images/match-card-live.png)

`custom:soccer-tracker-match-card` rotates through the matches of your teams in the
coming days. For each match:

- home team left, away team right, with logos;
- competition, date, kick-off time, stadium and city;
- once the match has started: score, status and minute, and below that the last
  events (goals, cards, substitutions, VAR, missed penalties). Events of the home
  team are on the left, of the away team on the right, newest at the top.

Behaviour:

- While one or more matches are being played, the card rotates between the live
  matches only; otherwise between all upcoming matches in the period, earliest first.
- A match between two of your teams is shown once.
- Rotation pauses while the mouse is over the card; the dots at the bottom jump to a
  match. Clicking the match opens the match sensor's details.
- Without upcoming matches the card shows *No matches in the next X days* at the same
  height.

| Option | Default | Description |
|---|---|---|
| `teams` | all followed teams | Devices (teams) to show. In the visual editor: pick one or more teams. |
| `entities` | | Alternative to `teams`: a list of match sensors (`sensor.<team>_match`). |
| `days` | `7` | Show matches starting within this many days. |
| `rotate_seconds` | `10` | Seconds per match when rotating (minimum 3). |
| `events` | `5` | Minimum number of event rows reserved below a match (0–12). Only the most recent events are shown. In the sections view the card fills whole grid rows, so there may be one or two more. |
| `show_finished` | `true` | Keep a finished match (with its final score) in the rotation for 6 hours. |
| `title` | | Optional title above the card. |

```yaml
type: custom:soccer-tracker-match-card
teams:
  - 4c8f2e...   # device IDs; easiest to pick in the visual editor
days: 14
rotate_seconds: 8
events: 6
```

```yaml
type: custom:soccer-tracker-match-card
entities:
  - sensor.vitesse_match
  - sensor.netherlands_match
```

## Table card

![Table card](images/table-card.png)

`custom:soccer-tracker-table-card` shows a part of a league table around your team,
with your team highlighted.

| Option | Default | Description |
|---|---|---|
| `entity` | required | A position sensor, e.g. `sensor.vitesse_position_keuken_kampioen_divisie`. |
| `rows` | `7` | Minimum number of table rows; in the sections view the card fills whole grid rows, so there may be one or two more. The rows around your team are shown; at the top or bottom of the table the window shifts so it stays full. |
| `title` | competition name | Optional title. |

```yaml
type: custom:soccer-tracker-table-card
entity: sensor.feyenoord_position_eredivisie
rows: 9
```

For competitions with groups (e.g. Nations League) the team's group is shown.

## Language and time

The cards use your Home Assistant profile language (English and Dutch included)
and your profile's time zone setting. Match states such as *Second half* come from
the integration's translations.

## Examples with built-in cards

The cards below use only built-in Home Assistant cards, for when you want a
different layout.

## Next match

```yaml
type: markdown
content: >
  {% set s = 'sensor.feyenoord_next_match' %}
  {% if states(s) not in ['unknown', 'unavailable'] %}
  ## {{ state_attr(s, 'home_team') }} – {{ state_attr(s, 'away_team') }}
  **{{ as_timestamp(states(s)) | timestamp_custom('%A %d %B, %H:%M') }}**
  {% if not state_attr(s, 'kickoff_confirmed') %}(time not confirmed){% endif %}

  {{ state_attr(s, 'competition') }} · {{ state_attr(s, 'round') }}

  📍 {{ state_attr(s, 'venue') }}, {{ state_attr(s, 'city') }}
  {% else %}
  No match scheduled.
  {% endif %}
```

## Live score with event timeline

Shown only while the match sensor has a match in progress or just finished:

```yaml
type: conditional
conditions:
  - condition: state
    entity: sensor.feyenoord_match
    state_not: scheduled
  - condition: state
    entity: sensor.feyenoord_match
    state_not: no_match
card:
  type: markdown
  content: >
    {% set m = 'sensor.feyenoord_match' %}
    ## {{ state_attr(m, 'home_team') }} {{ state_attr(m, 'score') }} {{ state_attr(m, 'away_team') }}
    {{ state_translated(m) }}
    {% if state_attr(m, 'live') %}· {{ state_attr(m, 'minute_text') }}'{% endif %}

    {% for e in state_attr(m, 'events') or [] %}
    {%- set icon = {'goal': '⚽', 'missed_penalty': '❌', 'card': ('🟥' if e.detail == 'red_card' else '🟨'), 'substitution': '🔁', 'var': '📺'}[e.kind] | default('•') %}
    {{ e.minute }}{% if e.extra_minute %}+{{ e.extra_minute }}{% endif %}' {{ icon }} {{ e.player or '' }}{% if e.kind == 'substitution' and e.assist %} ↔ {{ e.assist }}{% endif %} ({{ e.team }})
    {% endfor %}
```

## League table

```yaml
type: markdown
content: >
  {% set p = 'sensor.feyenoord_position_eredivisie' %}
  ## {{ state_attr(p, 'competition') }}
  | # | Team | P | GD | Pts |
  |--:|:--|--:|--:|--:|
  {% for r in state_attr(p, 'table') or [] -%}
  | {{ r.rank }} | {{ '**' ~ r.team ~ '**' if r.team_id == 209 else r.team }} | {{ r.played }} | {{ r.goal_difference }} | {{ r.points }} |
  {% endfor %}
```

Replace `209` with your team's ID (the `team_id` in the integration's sub-entry, or
look it up in the `table` attribute).

## Calendar

```yaml
type: calendar
entities:
  - calendar.feyenoord_matches
  - calendar.vitesse_matches
  - calendar.netherlands_matches
initial_view: listWeek
```

## Compact tiles

```yaml
type: grid
columns: 3
cards:
  - type: tile
    entity: sensor.feyenoord_next_match
  - type: tile
    entity: sensor.feyenoord_match
  - type: tile
    entity: sensor.feyenoord_position_eredivisie
```
