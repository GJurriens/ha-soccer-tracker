# Events

While a favourite team's match is followed live, Soccer Tracker fires events on the
Home Assistant event bus. Use them as **Event** triggers in automations.

To see them live: **Developer tools → Events → Listen to events**, enter
`soccer_tracker_goal` (or another type) and select **Start listening**.

## Event types

| Event type | Fired when |
|---|---|
| `soccer_tracker_goal` | The score changes upwards |
| `soccer_tracker_missed_penalty` | A penalty is missed or saved |
| `soccer_tracker_card` | A yellow or red card is given |
| `soccer_tracker_substitution` | A player is substituted |
| `soccer_tracker_var` | A VAR decision is made (e.g. goal cancelled, penalty confirmed) |
| `soccer_tracker_status_changed` | The match status changes: kick-off, half time, second half, extra time, penalties, full time, suspended, abandoned, … |

## Common data

Every event contains:

| Field | Example | Description |
|---|---|---|
| `fixture_id` | `401876066` | Fixture ID of the data source |
| `competition` | `Eredivisie` | |
| `home_team`, `home_team_id` | `Feyenoord`, `209` | |
| `away_team`, `away_team_id` | `Ajax`, `194` | |
| `score_home`, `score_away` | `1`, `0` | Score after the event |
| `minute` | `12` | Match minute at the time of the update |
| `status` | `first_half` | Match status, see [entities](entities.md#sensor-match) |
| `favourite_team_ids` | `[209]` | The followed teams playing in this match (two when two of your teams meet) |
| `message` | `GOAL! Feyenoord 1–0 Ajax` | Ready-made text in the configured language |

## soccer_tracker_goal

| Field | Example | Description |
|---|---|---|
| `team`, `team_id` | `Feyenoord`, `209` | The team the goal counts for |
| `side` | `home` | `home` or `away` |
| `for_favourite` | `true` | Whether the goal is for one of your teams. Use this to cheer only for your own goals. |
| `player` | `S. Giménez` | Scorer, or `null` (see below) |
| `assist` | `Q. Timber` | Or `null` |
| `detail` | `normal_goal` | `normal_goal`, `own_goal`, `penalty`, ESPN also `header`, `free_kick`, …; or `null` |
| `event_minute` | `11` | Minute of the goal |

**Why the scorer can be `null`.** Both data sources can update the score before
the goal appears in their event list (ESPN: up to about 30 seconds; API-Football:
often longer). To be as fast as possible the goal event fires on the score change.
If the scorer is already known it is included; if not, `player` is `null` and the
goal is not announced a second time. The match sensor's `events` attribute gets
the scorer as soon as the data source sends it.

If a goal is disallowed afterwards, a `soccer_tracker_var` event follows and the
score goes down. No "negative goal" event is fired.

Example message with scorer: `GOAL! Feyenoord 1–1 Ajax – B. Brobbey (30'), penalty`.

## soccer_tracker_card, _substitution, _var, _missed_penalty

| Field | Example | Description |
|---|---|---|
| `kind` | `card` | `card`, `substitution`, `var` or `missed_penalty` |
| `detail` | `yellow_card` | Normalized detail, e.g. `yellow_card`, `red_card`, `substitution`, `missed_penalty`; for VAR e.g. `goal_cancelled`, `penalty_not_awarded` |
| `team`, `team_id` | `Ajax`, `194` | Team of the player |
| `for_favourite` | `false` | Whether that team is one of yours |
| `player` | `J. Henderson` | |
| `assist` | `null` | Not used for these events |
| `event_minute`, `extra_minute` | `90`, `3` | Minute of the event, plus added time |

`soccer_tracker_substitution` also has `player_in` and `player_out`; `player` is
the player coming on.

## soccer_tracker_status_changed

| Field | Example | Description |
|---|---|---|
| `status` | `first_half` | New status |
| `old_status` | `scheduled` | Previous status |

Useful values of `status`: `first_half` (kick-off), `half_time`, `second_half`,
`extra_time`, `penalties`, `finished`, `finished_after_extra_time`,
`finished_after_penalties`, `suspended`, `abandoned`.

## Timing and reliability

- An event fires on the first update after the data source has the information.
  With the default 15-second interval that is up to 15 seconds after the source,
  which itself typically lags the real match by 15–60 seconds. TV broadcasts are often
  delayed too, so an event can arrive before you see the goal on TV.
- After a Home Assistant restart during a match, events that already happened are
  not fired again. The integration starts from the state at that moment.
- Events are only fired for matches of followed teams, from the pre-match window
  until the final whistle.
- ESPN events have an ID, so corrections don't cause duplicates. API-Football
  events don't: if API-Football corrects the minute of a card or substitution
  afterwards, that event can be fired a second time.
