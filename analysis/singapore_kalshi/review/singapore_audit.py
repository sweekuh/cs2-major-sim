"""Regrade the Singapore forecast snapshot. No network, account or trading client.

Default input is the public, fixture-level export beside this script. To rebuild it,
supply --archive with the normalized PGL sheets (pairs of stage and game as
returned by events.normalize), --paper with paper.sqlite3, --events with
events.sqlite3 and --output with a new CSV path. Both databases open read-only.
"""

import argparse
import csv
import gzip
import json
import math
import sqlite3
from collections import Counter, defaultdict
from contextlib import closing
from datetime import UTC, datetime, timedelta
from pathlib import Path
from statistics import mean, median

import numpy as np

SNAPSHOT = Path(__file__).with_name("singapore_fixtures.csv")
STAGES = {6269: 1, 6268: 2, 4226: 3}


def utc(value):
    instant = datetime.fromisoformat(value)
    if instant.tzinfo is None:
        raise ValueError("Expected timezone-aware time")
    return instant.astimezone(UTC)


def eligible(row):
    return bool(row["forecast_at"]) and utc(row["forecast_at"]) < utc(row["start"])


def paired_mid(db, match, team, opponent, start, forecast_at, forecast):
    """Use the stored close only when two YES books agree on time and identity."""
    marks = db.execute(
        """SELECT at,ticker,mid FROM closes WHERE match=? AND side='yes'
           AND at NOT IN (SELECT at FROM excluded_close_scans)""",
        (match,),
    ).fetchall()
    if len(marks) != 2 or len({at for at, _, _ in marks}) != 1:
        return "", ""
    at = marks[0][0]
    if not (
        start - timedelta(minutes=30) <= utc(at) < start and utc(forecast_at) <= utc(at)
    ):
        return "", ""
    (blob,) = db.execute("SELECT payload FROM scans WHERE at=?", (at,)).fetchone()
    scan = json.loads(gzip.decompress(blob))["rows"][match]
    options = {v["ticker"]: v for v in scan["options"] if v["side"] == "yes"}
    if (
        set(scan["teams"]) != {team, opponent}
        or scan["status"] != "upcoming"
        or any(scan["score"])
        or scan["fair"][team]["p"] != forecast
        or {options[t]["team"] for _, t, _ in marks} != set(scan["teams"])
    ):
        raise ValueError("Inconsistent market participants")
    oriented = []
    for _, ticker, mid in marks:
        opt = options[ticker]
        if opt["liquid_mid_c"] != mid or not 0 < mid < 100:
            raise ValueError("Unverified midpoint")
        oriented.append(mid if opt["team"] == team else 100 - mid)
    return utc(at).isoformat(), round(mean(oriented) / 100, 8)


def prefix_quality(live, final, n):
    """Keep discrepancies visible without treating Dust II as a different map."""
    if min(len(live), len(final)) < n:
        return "incomplete"

    def name(value):
        return {"de_dust ii": "de_dust2", "de_dust 2": "de_dust2"}.get(value, value)

    pairs = list(zip(live[:n], final[:n]))
    if any(
        a["winner"] != b["winner"] or name(a["map"]) != name(b["map"]) for a, b in pairs
    ):
        return "conflict"
    if any(a["rounds"] != b["rounds"] for a, b in pairs):
        return "score"
    return "alias" if any(a["map"] != b["map"] for a, b in pairs) else "exact"


def export_rows(archive, paper, events):
    (latest,) = paper.execute(
        "SELECT payload FROM scans ORDER BY at DESC LIMIT 1"
    ).fetchone()
    games = json.loads(gzip.decompress(latest))["games"]
    lookup = defaultdict(list)
    for key, game in games.items():
        stage = 4 if game.get("pgl_playoff") else STAGES[game["event"]]
        lookup[stage, tuple(sorted(game["teams"])), game["bo"]].append(key)
    first = {
        key: (at, json.loads(raw))
        for key, at, raw in paper.execute("SELECT match,at,row FROM first_forecasts")
    }
    timely = {}
    for raw, decision in events.execute(
        "SELECT payload,decision FROM events WHERE kind='map_end'"
    ):
        e = json.loads(raw)
        if (
            e["status"] == "live"
            and e["timely"]
            and e["consistent"]
            and not e["disputed"]
            and not e["next_rounds"]
        ):
            timely[e["fixture"], e["number"]] = (e, json.loads(decision or "{}"))
    used = set()
    for stage, g in archive:
        teams = g["teams"]
        start = utc(g["start"])
        (key,) = lookup[stage, tuple(sorted(teams)), g["bo"]]
        winner = teams[g["score"].index(max(g["score"]))]
        if (
            key in used
            or not g["consistent"]
            or g["status"] != "end"
            or games[key]["winner"] != winner
            or len(g["maps"]) != sum(g["score"])
        ):
            raise ValueError(f"Unresolved result {key}")
        used.add(key)
        at, r = first.get(key, ("", {}))
        team = r["teams"][0] if r else teams[0]
        if r and (set(r["teams"]) != set(teams) or r["bo"] != g["bo"]):
            raise ValueError(f"Forecast mismatch {key}")
        close_at, mid = (
            paired_mid(
                paper,
                key,
                team,
                teams[1 - teams.index(team)],
                start,
                at,
                r["fair"][team]["p"],
            )
            if at
            else ("", "")
        )
        lags = []
        quality = []
        checked = 0
        for m in g["maps"][:-1]:
            hit = timely.get((g["fixture"], m["number"]))
            if hit:
                e, decision = hit
                if e["teams"] != teams:
                    raise ValueError("Participant order changed")
                quality.append(prefix_quality(e["maps"], g["maps"], m["number"]))
                lags.append(round(e["observed"] - utc(e["published"]).timestamp(), 3))
                checked += decision.get("state") == "checked"
        yield {
            "stage": stage,
            "start": start.isoformat(),
            "team": team,
            "opponent": teams[1 - teams.index(team)],
            "bo": g["bo"],
            "winner": winner,
            "maps": "|".join(m["map"].removeprefix("de_") for m in g["maps"]),
            "scores": "|".join(
                f"{m['rounds'][teams.index(team)]}-{m['rounds'][1 - teams.index(team)]}"
                for m in g["maps"]
            ),
            "forecast_at": at,
            "probability": r["fair"][team]["p"] if r else "",
            "close_at": close_at,
            "midpoint": mid,
            "break_lags": "|".join(map(str, lags)),
            "break_quality": "|".join(quality),
            "checked": checked,
        }
    if used != set(games) or not first.keys() <= used:
        raise ValueError("Incomplete archive")


def score(rows, field="probability"):
    y = np.array([r["team"] == r["winner"] for r in rows], dtype=float)
    p = np.array([float(r[field]) for r in rows])
    if not len(p) or not np.all((p > 0) & (p < 1)):
        raise ValueError("Missing or invalid probability")
    return (p - y) ** 2, -np.log(np.where(y, p, 1 - p)), ((p > 0.5) == y) & (p != 0.5)


def interval(rows, delta):
    """Resample entire scheduled UTC days. Weight fixtures equally within a draw."""
    clusters = defaultdict(list)
    for r, v in zip(rows, delta, strict=True):
        clusters[utc(r["start"]).date()].append(v)
    sums = np.array([sum(v) for v in clusters.values()])
    counts = np.array([len(v) for v in clusters.values()])
    i = np.random.default_rng(20261213).integers(len(sums), size=(10000, len(sums)))
    samples = sums[i].sum(axis=1) / counts[i].sum(axis=1)
    return len(sums), np.quantile(samples, [0.025, 0.975]).round(5).tolist()


def report(rows):
    early = [r for r in rows if eligible(r)]
    paired = [r for r in early if r["midpoint"]]
    for r in paired:
        if not (
            utc(r["start"]) - timedelta(minutes=30)
            <= utc(r["close_at"])
            < utc(r["start"])
            and utc(r["forecast_at"]) <= utc(r["close_at"])
        ):
            raise ValueError("Invalid closing mark")
        r["blend"] = (float(r["probability"]) + float(r["midpoint"])) / 2
    print(
        "Series, maps, rounds:",
        len(rows),
        sum(len(r["maps"].split("|")) for r in rows),
        sum(sum(map(int, s.split("-"))) for r in rows for s in r["scores"].split("|")),
    )
    print("Group / n / favorite wins / ties / Brier / log loss")
    for group in [
        "all",
        "1",
        "2",
        "3",
        "4",
        "BO1",
        "BO3",
        "BO5",
        "matched",
        "unmatched",
    ]:
        subset = [
            r
            for r in early
            if group
            in (
                "all",
                r["stage"],
                "BO" + r["bo"],
                "matched" if r["midpoint"] else "unmatched",
            )
        ]
        b, ll, win = score(subset)
        print(
            group,
            len(b),
            win.sum(),
            sum(float(r["probability"]) == 0.5 for r in subset),
            round(b.mean(), 5),
            round(ll.mean(), 5),
        )
    print(
        "Model minus even Brier, days and 95% interval:",
        interval(early, score(early)[0] - 0.25),
    )
    for field in ["probability", "midpoint", "blend"]:
        b, ll, win = score(paired, field)
        print(field, len(b), win.sum(), round(b.mean(), 5), round(ll.mean(), 5))
    print(
        "Model minus midpoint Brier, days and 95% interval:",
        interval(paired, score(paired)[0] - score(paired, "midpoint")[0]),
    )
    print("Matched by stage", Counter(r["stage"] for r in paired))
    print(
        "Median delay to mark in hours",
        median(
            (utc(r["close_at"]) - utc(r["forecast_at"])).total_seconds() / 3600
            for r in paired
        ),
    )
    print(
        "Map break quality",
        Counter(x for r in rows for x in r["break_quality"].split("|") if x),
    )
    for stage in "1234":
        subset = [r for r in rows if r["stage"] == stage]
        gaps = [float(x) for r in subset for x in r["break_lags"].split("|") if x]
        print(
            "Stage, breaks, timely, checked, median lag:",
            stage,
            sum(r["maps"].count("|") for r in subset),
            len(gaps),
            sum(int(r["checked"]) for r in subset),
            median(gaps),
        )
    print("Favorite bands: lower / n / forecast / observed")
    bands = defaultdict(list)
    for r in early:
        p = float(r["probability"])
        if p == 0.5:
            continue
        bands[math.floor(max(p, 1 - p) * 10)].append(
            (max(p, 1 - p), (p > 0.5) == (r["team"] == r["winner"]))
        )
    for band, values in sorted(bands.items()):
        print(band * 10, len(values), [round(mean(v), 4) for v in zip(*values)])


def playoff_scores(rows, maps):
    """Check every map and its orientation against the separate result sheet."""
    outcomes = {}
    for r in rows:
        if r["stage"] != "4":
            continue
        for n, (arena, scoreline) in enumerate(
            zip(r["maps"].split("|"), r["scores"].split("|"), strict=True), 1
        ):
            a, b = map(int, scoreline.split("-"))
            outcomes[frozenset((r["team"], r["opponent"])), n] = (
                arena,
                r["team"] if a > b else r["opponent"],
            )
    by_series = defaultdict(list)
    for m in maps:
        pair = frozenset((m["team"], m["opponent"]))
        arena, winner = outcomes.pop((pair, int(m["number"])))
        if m["map"] != arena or int(m["won"]) != int(m["team"] == winner):
            raise ValueError("Incorrect map or team orientation")
        p = np.array([float(m[k]) for k in ("ratings", "half", "full")])
        if not np.all((p > 0) & (p < 1)):
            raise ValueError("Invalid map probability")
        by_series[pair].append((p - int(m["won"])) ** 2)
    if outcomes:
        raise ValueError("Missing playoff map")
    return (
        np.mean(np.concatenate(list(by_series.values())), axis=0),
        np.mean([np.mean(loss, axis=0) for loss in by_series.values()], axis=0),
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ["archive", "paper", "events", "output"]:
        parser.add_argument("--" + arg, type=Path)
    args = parser.parse_args()
    if any(vars(args).values()):
        if not all(vars(args).values()):
            parser.error("Export requires all four paths")
        with (
            closing(
                sqlite3.connect(args.paper.resolve().as_uri() + "?mode=ro", uri=True)
            ) as paper,
            closing(
                sqlite3.connect(args.events.resolve().as_uri() + "?mode=ro", uri=True)
            ) as events,
        ):
            rows = list(
                export_rows(
                    json.loads(args.archive.read_text(encoding="utf8")), paper, events
                )
            )
        with args.output.open("x", newline="", encoding="utf8") as f:
            writer = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
            writer.writeheader()
            writer.writerows(rows)
    with (args.output or SNAPSHOT).open(encoding="utf8", newline="") as f:
        rows = list(csv.DictReader(f))
    report(rows)
    with SNAPSHOT.with_name("singapore_playoff_maps.csv").open(
        encoding="utf8", newline=""
    ) as f:
        per_map, per_series = playoff_scores(rows, list(csv.DictReader(f)))
    print("Playoff Brier (ratings, half, full) per map", per_map.round(6))
    print("Playoff Brier (ratings, half, full) per series", per_series.round(6))


if __name__ == "__main__":
    main()
