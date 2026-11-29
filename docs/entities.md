# Entities

Each followed team is a device named after the team. The entity IDs below use
Feyenoord as an example; Home Assistant derives them from the device and entity
name, so with a Dutch Home Assistant language they are Dutch
(`sensor.feyenoord_volgende_wedstrijd`). Rename them as you like.

Times are stored in UTC and shown in your Home Assistant time zone.

## Calendar: Matches

`calendar.feyenoord_matches`

All matches of the team in the current season(s) of all its competitions
(league, cup, European and national team competitions).

| Field | Content |
|---|---|
| Title | `Feyenoord – Ajax`; after the match `Feyenoord 2–1 Ajax`; postponed/cancelled/abandoned matches are prefixed, e.g. `POSTPONED: Feyenoord – Ajax` |
| Start / end | Kick-off; end is kick-off + 2 hours |
| Location | Stadium and city |
| Description | Competition, round, stadium, referee, and a note when the kick-off time is not confirmed yet |

The calendar state is **on** while a match is in progress (from kick-off until 2
hours later). It works with the calendar card, calendar triggers in automations and
`calendar.get_events`.

This is the integration's own calendar, not a *Local calendar*. It is updated by the
integration: rescheduled matches move and do not create duplicates. Events cannot
be edited in Home Assistant.

## Sensor: Next match

`sensor.feyenoord_next_match`, a timestamp sensor.

State: kick-off of the match being played now or, if none, the next scheduled
match. `unknown` if no match is scheduled.

| Attribute | Example | Description |
|---|---|---|
| `fixture_id` | `401876066` | Fixture ID of the data source |
| `kickoff` | `2026-12-06T19:00:00+00:00` | Kick-off (UTC) |
| `kickoff_confirmed` | `true` | `false` when only the date is known |
| `competition` | `Eredivisie` | |
| `competition_logo` | URL | |
| `round` | `Regular Season - 15` | As named by the data source (API-Football only) |
| `home_away` | `home` | `home` or `away` from the team's point of view |
| `opponent` | `Ajax` | |
| `opponent_logo` | URL | |
| `home_team`, `away_team` | `Feyenoord`, `Ajax` | |
| `home_team_id`, `away_team_id` | `142`, `139` | Team IDs of the data source |
| `home_logo`, `away_logo` | URL | |
| `venue`, `city` | `Stadion Feijenoord`, `Rotterdam` | |
| `referee` | `D. Makkelie` | API-Football only; often only known close to the match |
| `status` | `scheduled` | See the states of the match sensor |

## Sensor: Match

`sensor.feyenoord_match`, an enum sensor.

The match that matters now, in this order:

1. a match in progress;
2. otherwise a match that finished less than 6 hours ago;
3. otherwise the next scheduled match.

| State | Meaning |
|---|---|
| `scheduled` | Not started yet |
| `first_half`, `half_time`, `second_half` | In progress |
| `extra_time`, `break_time`, `penalties` | Extra time, the break before it, penalty shoot-out |
| `suspended`, `interrupted`, `live` | In progress, play stopped, or live without detail |
| `finished`, `finished_after_extra_time`, `finished_after_penalties` | Finished |
| `postponed`, `cancelled`, `abandoned` | Not played (yet) |
| `awarded`, `walkover` | Result decided off the pitch |
| `no_match` | No match known |

Attributes: everything the next match sensor has, plus:

| Attribute | Example | Description |
|---|---|---|
| `score_home`, `score_away` | `2`, `1` | `null` before kick-off |
| `score` | `2–1` | Ready for display |
| `penalties_home`, `penalties_away` | `4`, `3` | Penalty shoot-out score, if any |
| `minute` | `67` | Elapsed minute |
| `minute_text` | `45+2` | Minute including added time |
| `live` | `true` | Whether the match is in progress |
| `events` | list | Goals, cards, substitutions and VAR decisions so far, available while the match is followed live. Each item has `kind` (`goal`, `missed_penalty`, `card`, `substitution`, `var`), `detail` (e.g. `normal_goal`, `own_goal`, `penalty`, `yellow_card`, `red_card`), `minute`, `extra_minute`, `team_id`, `team`, `player`, `assist`, and for substitutions `player_out` (then `player` is the player coming on) |

The events list and logos are not stored in the recorder, to keep the database small.

## Sensor: Last result

`sensor.feyenoord_last_result`, an enum sensor: `win`, `draw` or `loss` for the
most recent finished match, from the team's point of view. A match decided on
penalties counts as a win or loss. Attributes as for the next match, plus
`score_home`, `score_away` and `score`.

## Sensor: Position \<competition\>

`sensor.feyenoord_position_eredivisie`

One per team per competition that has a table, e.g. *Position Eredivisie*,
*Position UEFA Europa League* (league phase) or *Position World Cup - Qualification
Europe* (group). Cups without a table (e.g. KNVB Beker) have no position sensor.
Sensors are added automatically when a team starts playing in a new competition,
and removed when the team has not played in it for 120 days (for example the old
league after promotion or relegation; see
[Configuration](configuration.md#promotion-and-relegation)).

State: position in the table.

| Attribute | Description |
|---|---|
| `competition`, `season`, `logo` | |
| `group` | Group or table name, for competitions with groups |
| `points`, `played`, `won`, `drawn`, `lost` | |
| `goals_for`, `goals_against`, `goal_difference` | |
| `form` | Last results, newest last, e.g. `WWDLW` (API-Football only) |
| `description` | What the position means, e.g. `Champions League` |
| `table` | The full table (the team's group only), each row with `rank`, `team_id`, `team`, `logo`, `points`, `played`, `won`, `drawn`, `lost`, `goals_for`, `goals_against`, `goal_difference`, `form`. Not stored in the recorder. |

## Binary sensor: Playing

`binary_sensor.feyenoord_playing`: on while the team's match is in progress,
including half time and extra time.

## Diagnostic sensor: API requests remaining today

API-Football only: `sensor.api_football_api_requests_remaining_today`, on the
*API-Football* device. Shows the requests left today, as reported by API-Football. Attributes:
`daily_limit` and `requests_since_start` (requests made since Home Assistant started).

## Availability

Team entities are unavailable when the schedule cannot be fetched for that team, for
example while API-Football is down. Position sensors are unavailable when the
standings cannot be fetched or the team is no longer in the table. During a short
live polling error the entities keep their last state.
