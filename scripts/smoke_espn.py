"""Smoke test the ESPN provider against the live ESPN endpoints.

Usage (Python 3.14 container, see run-tests.sh):
    .venv-docker/bin/python scripts/smoke_espn.py Vitesse Feyenoord Netherlands
"""

from __future__ import annotations

import asyncio
from datetime import UTC, datetime, timedelta
import sys

import aiohttp

sys.path.insert(0, ".")
from custom_components.soccer_tracker.providers.espn import EspnProvider  # noqa: E402


async def main(queries: list[str]) -> None:
    async with aiohttp.ClientSession() as session:
        provider = EspnProvider(session)
        now = datetime.now(UTC)
        for query in queries:
            teams = await provider.search_teams(query)
            print(
                f"\n== search {query!r}: {[(t.id, t.label, 'national' if t.national else 'club') for t in teams[:4]]}"
            )
            team = teams[0]
            schedule = await provider.team_schedule(team.id)
            upcoming = [f for f in schedule.fixtures if f.kickoff > now][:3]
            played = [f for f in schedule.fixtures if f.is_finished][-2:]
            print(
                f"   {team.name}: {len(schedule.fixtures)} fixtures, competitions {[c.key for c in schedule.competitions]}"
            )
            for f in played + upcoming:
                score = f"{f.goals_home}-{f.goals_away}" if f.goals_home is not None else "  "
                print(
                    f"   {f.kickoff:%Y-%m-%d %H:%M} {f.status:<9} {f.home.name} {score} {f.away.name} [{f.competition_name}] {f.venue or ''}"
                )
            for competition in schedule.competitions:
                if not any(
                    f.competition_key == competition.key and f.kickoff > now - timedelta(days=120)
                    for f in schedule.fixtures
                ):
                    continue
                standings = await provider.standings(competition)
                row = standings.row_of(team.id) if standings else None
                print(
                    f"   table {competition.name}: "
                    + (f"#{row.rank}, {row.points} pts, {row.played} played" if row else "none")
                )
        print(f"\nrequests: {provider.request_count}")


asyncio.run(main(sys.argv[1:] or ["Vitesse", "Feyenoord", "Netherlands"]))
