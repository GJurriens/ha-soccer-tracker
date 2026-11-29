# Automation examples

Replace entity IDs with your own. All examples can be pasted in YAML mode of the
automation editor.

## Flash the lights when your team scores

```yaml
alias: Goal – flash living room lights
triggers:
  - trigger: event
    event_type: soccer_tracker_goal
    event_data:
      for_favourite: true
actions:
  - action: light.turn_on
    target:
      entity_id: light.living_room
    data:
      flash: long
      color_name: red
mode: single
```

Only for one team when you follow several: use `team_id` instead of
`for_favourite`, e.g. `event_data: {team_id: 209}`.

## Announce goals on a speaker

```yaml
alias: Goal – announce
triggers:
  - trigger: event
    event_type: soccer_tracker_goal
actions:
  - action: tts.speak
    target:
      entity_id: tts.piper
    data:
      media_player_entity_id: media_player.kitchen
      message: "{{ trigger.event.data.message }}"
```

The `message` is in the language configured in the integration options.

## Notify about red cards against your team's opponent

```yaml
alias: Red card notification
triggers:
  - trigger: event
    event_type: soccer_tracker_card
    event_data:
      detail: red_card
actions:
  - action: notify.mobile_app_phone
    data:
      title: "{{ trigger.event.data.home_team }} – {{ trigger.event.data.away_team }}"
      message: "{{ trigger.event.data.message }}"
```

## Kick-off and full-time notifications

```yaml
alias: Kick-off and full time
triggers:
  - trigger: event
    event_type: soccer_tracker_status_changed
    event_data:
      status: first_half
      old_status: scheduled
  - trigger: event
    event_type: soccer_tracker_status_changed
    event_data:
      status: finished
actions:
  - action: notify.mobile_app_phone
    data:
      message: "{{ trigger.event.data.message }}"
```

`finished_after_extra_time` and `finished_after_penalties` are separate statuses;
add triggers for them for cup matches.

## Reminder one hour before kick-off

With the calendar trigger:

```yaml
alias: Match reminder
triggers:
  - trigger: calendar
    entity_id: calendar.feyenoord_matches
    event: start
    offset: "-1:00:00"
actions:
  - action: notify.mobile_app_phone
    data:
      message: >
        {{ trigger.calendar_event.summary }} starts at
        {{ as_timestamp(trigger.calendar_event.start) | timestamp_custom('%H:%M') }}
        ({{ trigger.calendar_event.location }})
```

## Turn on the TV when the match starts

```yaml
alias: Match – TV on
triggers:
  - trigger: state
    entity_id: binary_sensor.feyenoord_playing
    to: "on"
conditions:
  - condition: state
    entity_id: person.me
    state: home
actions:
  - action: media_player.turn_on
    target:
      entity_id: media_player.tv
```

## Weekly summary of the league position

```yaml
alias: League position on Monday
triggers:
  - trigger: time
    at: "09:00:00"
conditions:
  - condition: time
    weekday: mon
actions:
  - action: notify.mobile_app_phone
    data:
      message: >
        Feyenoord is number {{ states('sensor.feyenoord_position_eredivisie') }}
        with {{ state_attr('sensor.feyenoord_position_eredivisie', 'points') }} points
        (form {{ state_attr('sensor.feyenoord_position_eredivisie', 'form') }}).
```
