# Data sources

Soccer Tracker can get its data from two sources. You choose one when adding the
integration. Each followed team belongs to one source, because team IDs differ
between sources; to switch, add the integration again with the other source and
re-add your teams.

| | ESPN (default) | API-Football |
|---|---|---|
| Account | None | API key from [api-football.com](https://www.api-football.com/) |
| Cost | Free | Paid plan needed for the current season (free plan: older seasons only) |
| Official API | No: the public data behind espn.com, without documentation or guarantees | Yes, documented and supported |
| Coverage | Clubs and national teams worldwide, including Eredivisie, Keuken Kampioen Divisie, KNVB Beker, UEFA competitions, World Cup, Nations League, qualifiers and friendlies | More than 1,000 competitions |
| Live updates | About every 15 seconds | About every 15 seconds |
| Scorer with goal events | Usually included in the goal event; sometimes up to 30 seconds after the score | Often only in a later update |
| Request limit | None known; the integration keeps its requests low anyway | Per plan per day, shown by a diagnostic sensor |

**Recommendation:** use ESPN unless you need guarantees. If ESPN changes its
data format, the integration stops updating until it is adapted; API-Football
is the fallback for that case.

## ESPN

Soccer Tracker uses the public JSON endpoints that espn.com and the ESPN apps
use. They are not an official API: ESPN does not document or support them and
can change them at any time. They are widely used, for example by the
TeamTracker integration for Home Assistant.

What is used:

| Data | Endpoint | When |
|---|---|---|
| Team search | `site.web.api.espn.com/apis/common/v3/search` | During setup |
| Team details (league name) | `.../soccer/all/teams/{id}` | During setup |
| Schedule | `.../soccer/all/teams/{id}/schedule` (results and upcoming) | Every 6 hours and after each followed match: 2 requests per team |
| Standings | `.../soccer/{league}/standings` | Every 12 hours and after each followed match: 1 request per competition |
| Live | `.../soccer/{league}/scoreboard` (clock) and `.../soccer/{league}/summary` (score, status, events) | Every live interval during a followed match |

Observed during live matches (November 2026):

- The score and status change in the match summary first; the scoreboard follows
  about 15 seconds later. Soccer Tracker takes score and status from the summary
  and the match clock from the scoreboard.
- Goal details (scorer, assist) arrive together with the score or up to about 30
  seconds later.
- During VAR checks and drinks breaks ESPN briefly reports a generic "in progress"
  status; Soccer Tracker keeps the previous status (e.g. second half) so no
  status events are fired for it.

Team names are ESPN's English names, e.g. *Feyenoord Rotterdam*, *Ajax Amsterdam*.

## API-Football

[API-Football](https://www.api-football.com/) (API-Sports, v3) is an official,
documented API. You need an API key from the
[dashboard](https://dashboard.api-football.com/register).

### Plans

Check the [pricing page](https://www.api-football.com/pricing) for current details.
At the time of writing:

| Plan | Requests per day | Enough for |
|---|---|---|
| Free | 100 | Not usable: the free plan only gives access to older seasons (in November 2026: 2022 to 2024), so current fixtures and standings are refused. See [below](#free-plan). |
| Pro | 7,500 | Live updates every 15 seconds for several teams |
| Ultra / Mega | 75,000 / 150,000 | More than this integration needs |

### Requests used

| What | When | Requests |
|---|---|---|
| Check API key | Setup and re-authentication | 1 (does not count towards the quota) |
| Team search | Each search during setup | 1 |
| Schedule | Every 6 hours, and after each followed match | Per team: 1 + 1 per season (usually 2–3) |
| Standings | Every 12 hours, and after each followed match | 1 per competition with a table |
| Live | Every interval, from the pre-match window to full time | 1 per update, for all followed matches together (up to 20) |

Example with Vitesse, Feyenoord and the Netherlands, 15-second interval:

- Schedule: 3 teams × ~3 requests × 4 per day ≈ 36 per day.
- Standings: ~4 competitions × 2 per day ≈ 8 per day.
- One match: (15 min pre-match + ~115 min match) × 4 per minute ≈ 520 requests.
  Two followed matches at the same time cost the same as one.

A match day with three separate matches uses about 1,600 requests, well within the
Pro plan.

### Free plan

With a free key, setup fails with *Free plans do not have access to this season*.
Soccer Tracker then:

- stops instead of retrying, because retrying cannot help and each attempt uses
  requests;
- shows a repair notice *API-Football plan does not include the current season*.

After upgrading the plan in the API-Football dashboard, open the repair notice
(**Settings → System → Repairs**) and select **Submit**. The integration is loaded
again. Reloading the integration from **Settings → Devices & services** works too.

### When the limit is reached

- API-Football refuses further requests until the daily limit resets at 00:00 UTC.
- Home Assistant shows a repair notice *API-Football daily request limit reached*.
- Entities keep their last known state; the notice disappears after the first
  successful update.

Watch the diagnostic sensor *API requests remaining today*.

## Data quality (both sources)

- Team and competition names are in English, as provided by the source.
- Kick-off times of Dutch league matches are often set a few weeks in advance; until
  then the calendar description says the time is not confirmed.
- Event coverage differs per competition; lower leagues sometimes have goals and
  cards but no substitutions.
