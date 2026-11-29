# Troubleshooting and FAQ

## Enable debug logging

**Settings → Devices & services → Soccer Tracker → ⋮ → Enable debug logging**.
Reproduce the problem, then disable debug logging again; the log file is
downloaded automatically. Or in `configuration.yaml`:

```yaml
logger:
  logs:
    custom_components.soccer_tracker: debug
```

## Download diagnostics

**Settings → Devices & services → Soccer Tracker → ⋮ → Download diagnostics**.
The file contains the options, followed teams, competitions, request counters and
the matches being followed live. The API key and account are removed.

## Common problems

| Problem | Cause and fix |
|---|---|
| No updates with ESPN, errors *Error updating … from …* in the log | ESPN may have changed its data. Check whether espn.com itself works, download diagnostics and report it; API-Football is the fallback. |
| *The API key was rejected* during setup | Use the key from dashboard.api-football.com, not from RapidAPI. Check the subscription is active. |
| *Free plans do not have access to this season* / repair notice *API-Football plan does not include the current season* | The free plan doesn't cover the current season. Upgrade the plan, then select **Submit** in the repair notice. See [Data source](data-source.md#free-plan). |
| Repair notice *daily request limit reached* | See [Data source](data-source.md#when-the-limit-is-reached). Use a longer live interval or a bigger plan. |
| Team not found | Search in English (*Netherlands*, not *Nederland*), check **Club** vs **National team**, use at least 3 characters. ESPN uses full club names, e.g. *Feyenoord Rotterdam*, but finds them with *Feyenoord* too. |
| No position sensor for a competition | The competition has no table (most cups and friendlies), or the data source has no standings for it. |
| Position sensor disappeared | The team has not played in that competition for 120 days (e.g. after promotion or relegation); a sensor for the new competition replaces it. |
| A match is missing | The data sources only list matches of the current season(s). New seasons appear after the next schedule update (every 6 hours) once the source publishes them. |
| Kick-off time is wrong or changed | The data source updates kick-off times; the schedule is refreshed every 6 hours and the pre-match window picks up last-minute changes. |
| Goal event without scorer | Expected; see [Events](events.md#soccer_tracker_goal). |
| Entity names in the wrong language | Entity names use the Home Assistant server language at the moment the entity is created. Rename them, or remove and re-add the team. |

## FAQ

**Why not a Local calendar?**
The integration's own calendar always shows the current data: moved matches move,
cancelled matches are marked, and nothing is duplicated. A Local calendar would
need sync logic and would show stale data after changes.

**How fast are live updates?**
At most one interval (default 15 seconds) after API-Football has the data. See
[Events](events.md#timing-and-reliability).

**Does the integration make requests when no match is played?**
Only for the schedule (every 6 hours) and standings (every 12 hours): a few dozen
requests per day.

**Can I switch from API-Football to ESPN (or back)?**
Add the integration again with the other data source and select your teams again,
then delete the old entry. Team IDs differ between sources, so the teams can't be
moved over.

**Can I follow two teams that play each other?**
Yes. The match is polled once; events have both teams in `favourite_team_ids`, and
`for_favourite` is true for both sides.

**Women's and youth teams?**
Yes; they are separate teams in both sources, e.g. *Netherlands U21* or
*Feyenoord Rotterdam (Dutch Vrouwen Eredivisie)*.
