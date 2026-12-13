"""Offline Singapore FACEIT study. No live feeds, trading code or credentials."""

import csv
import json
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import date, timedelta
from pathlib import Path

HERE = Path(__file__).resolve().parent
CUTOFF = date(2026, 12, 13)
FIRST_GAME = date(2026, 11, 16)
FINAL_FOUR = ("Natus Vincere", "FURIA", "G2", "1win")
POOL = ("Ancient", "Anubis", "Cache", "Dust2", "Inferno", "Mirage", "Nuke")


def read_csv(name):
    with (HERE / name).open(encoding="utf-8", newline="") as stream:
        return list(csv.DictReader(stream))


@dataclass
class Profile:
    last: date
    oldest: date | None
    games: list[tuple[date, str, str]] = field(default_factory=list)

    def covers(self, start):
        # A ten-row page may omit other games on its oldest date. For a
        # date-only profile, a last match before the window suffices.
        return self.last < start or (self.oldest is not None and self.oldest < start)


def load_profiles(rosters):
    profiles = {}
    ids = set()
    for row in read_csv("players.csv"):
        key = row["team"], row["player"]
        if key in profiles or row["faceit_id"] in ids or key[1] not in rosters[key[0]]:
            raise ValueError(f"Unmatched or duplicate player {key}")
        ids.add(row["faceit_id"])
        oldest = row["oldest_shown"]
        profiles[key] = Profile(date.fromisoformat(row["last_match"]),
                                date.fromisoformat(oldest) if oldest else None)
    for row in read_csv("games.csv"):
        profile = profiles[row["team"], row["player"]]
        day = date.fromisoformat(row["day"])
        game = day, row["map"], row["lobby"]
        if (not FIRST_GAME <= day < CUTOFF or not profile.oldest
                or not profile.oldest <= day <= profile.last or game in profile.games
                or row["map"] not in POOL):
            raise ValueError(f"Invalid FACEIT record {row}")
        profile.games.append(game)
    return profiles


@dataclass
class Activity:
    complete: bool = True
    players: dict[str, set[str]] = field(default_factory=lambda: defaultdict(set))
    shared: dict[str, set[str]] = field(default_factory=lambda: defaultdict(set))


def activity(team, five, profiles, day, days):
    start = day - timedelta(days=days)
    if start < FIRST_GAME or day > CUTOFF or days < 1:
        raise ValueError("Window outside the frozen data")
    result = Activity()
    lobbies = defaultdict(set)
    for name in five:
        profile = profiles.get((team, name))
        if profile is None:
            result.complete = False
            continue
        if not profile.covers(start):
            result.complete = False
        for played, arena, lobby in profile.games:
            if start <= played < day:
                result.players[arena].add(name)
                lobbies[arena, lobby].add(name)
    for (arena, lobby), players in lobbies.items():
        if len(players) >= 2:
            result.shared[arena].add(lobby)
    return result


def load_series():
    fixtures = defaultdict(list)
    names = {name.lower(): name for name in POOL}
    for r in read_csv("maps.csv"):
        teams = (r["team_a"], r["team_b"])
        key = (date.fromisoformat(r["day"]), int(r["stage"]), *teams)
        maps = fixtures[key]
        if int(r["number"]) != len(maps) + 1 or r["winner"] not in teams:
            raise ValueError(f"Invalid map or winner {r}")
        maps.append((names[r["map"]], r["winner"]))
    return fixtures


@dataclass
class Study:
    complete_maps: int = 0
    eligible: int = 0
    comparisons: list = field(default_factory=list)
    shared: list = field(default_factory=list)
    lobbies: set = field(default_factory=set)

    def stats(self, strict=True):
        rows = [r for r in self.comparisons if r["complete"] or not strict]
        series = {(r["fixture"], r["team"]): r["series_win"] for r in rows}
        return sum(r["win"] for r in rows), len(rows), sum(series.values()), len(series)


def study(rosters, profiles, fixtures, days):
    result = Study()
    for fixture, maps in fixtures.items():
        day, _, a, b = fixture
        sides = {t: activity(t, rosters[t], profiles, day, days) for t in (a, b)}
        complete = all(side.complete for side in sides.values())
        if complete:
            result.complete_maps += len(maps)
        for team, opponent in ((a, b), (b, a)):
            side, other = sides[team], sides[opponent]
            if len(maps) >= 2 and side.complete:
                result.eligible += 1
                if side.shared:
                    opening = [arena for arena, _ in maps[:2]]
                    result.shared.append((day, team, opponent, set(side.shared), opening))
                    result.lobbies.update(*side.shared.values())
            # Even in the wider test, zero requires coverage for all opponents.
            if not other.complete:
                continue
            won = sum(winner == team for _, winner in maps) > len(maps) / 2
            for arena, winner in maps:
                if arena in side.players and arena not in other.players:
                    result.comparisons.append(dict(
                        fixture=fixture, team=team, opponent=opponent, arena=arena,
                        players=sorted(side.players[arena]), complete=complete,
                        win=winner == team, series_win=won,
                    ))
    return result

def table(header, rows):
    yield "| " + " | ".join(header) + " |"
    yield "|" + "---|" * len(header)
    for row in rows:
        yield "| " + " | ".join(map(str, row)) + " |"
    yield ""


def report():
    rosters = json.loads((HERE.parents[1] / "rosters.json").read_text(encoding="utf-8"))["five"]
    profiles = load_profiles(rosters)
    series = load_series()
    results = {n: study(rosters, profiles, series, n) for n in (6, 7, 8)}
    main = results[7]
    yield "# Singapore 2026 · Public FACEIT activity through December 12"
    yield ""
    yield "[Method, sources and limitations](README.md)"
    yield ""
    yield "## Final four · December 6–12"
    yield ""
    yield "Official PGL map wins and losses. A dash means the team did not play that map."
    yield ""
    records = []
    for team in FINAL_FOUR:
        record = Counter((arena, winner == team)
                         for (day, _, a, b), maps in series.items()
                         if team in (a, b) and CUTOFF - timedelta(days=7) <= day < CUTOFF
                         for arena, winner in maps)
        scores = []
        for arena in POOL:
            w, l = record[arena, True], record[arena, False]
            scores.append(f"{w}–{l}" if w + l else "—")
        records.append([team, *scores])
    yield from table(["Team", *POOL], records)
    accounts = []
    for r in read_csv("players.csv"):
        if r["team"] not in FINAL_FOUR:
            continue
        profile = profiles[r["team"], r["player"]]
        latest = next((arena for day, arena, _ in profile.games if day == profile.last), "—")
        handle = r["account"].split("/")[-1]
        sources = [f"[{name}]({r[key]})" for key, name in
                   [("steam", "Steam"), ("check", "CSWatch"), ("history", "History")] if r[key]]
        accounts.append([r["team"], r["player"], f"[{handle}]({r['account']})",
                         profile.last, latest, " · ".join(sources)])
    yield "The last date is for FACEIT. Map names are available only for the saved game window."
    yield ""
    yield from table(["Team", "Player", "FACEIT", "Last date", "Latest map", "Sources"], accounts)
    yield "## Same-map activity before a series"
    yield ""
    total = sum(map(len, series.values()))
    yield (f"{len(profiles)} players matched across {len(series)} series and {total} maps. "
           f"All ten histories covered the seven-day window for {main.complete_maps} maps.")
    yield ""
    yield "Win counts refer to the side with recorded activity. Wider samples include strict rows."
    yield ""
    counts = []
    for days, result in results.items():
        for strict in (True, False):
            wins, maps, won, fixtures = result.stats(strict)
            counts.append([days, "Strict" if strict else "Wider", f"{wins}/{maps}", f"{won}/{fixtures}"])
    yield from table(["Days", "Sample", "Maps won", "Series won"], counts)
    yield "### Seven-day comparisons"
    yield ""
    comparisons = []
    for r in sorted(main.comparisons, key=lambda x: not x["complete"]):
        comparisons.append([r["fixture"][0], r["team"], ", ".join(r["players"]), r["arena"],
                            r["opponent"], "W" if r["win"] else "L",
                            "Strict" if r["complete"] else "Wider only"])
    yield from table(["Date", "Active side", "Players", "Map", "Opponent", "Result", "Sample"],
                     comparisons)
    yield "## Teammates in a shared lobby"
    yield ""
    yield (f"{len(main.shared)} of {main.eligible} eligible team appearances had a shared lobby. "
           f"These observations came from {len(main.lobbies)} distinct lobbies.")
    yield ""
    overlaps = []
    for day, team, opponent, shared, opening in main.shared:
        overlaps.append([day, team, opponent, ", ".join(sorted(shared)),
                         ", ".join(opening), ", ".join(sorted(shared.intersection(opening))) or "—"])
    yield from table(["Date", "Team", "Opponent", "Shared maps", "Opening two", "Overlap"], overlaps)
    trials = sum(len(shared) for _, _, _, shared, _ in main.shared)
    hits = sum(len(shared.intersection(opening)) for _, _, _, shared, opening in main.shared)
    yield (f"{hits} of {trials} team–series–map combinations appeared in the opening two. "
           f"Uniform baseline across seven maps gives {trials * 2 / len(POOL):.2f} expected hits.")


if __name__ == "__main__":
    print("\n".join(report()))
