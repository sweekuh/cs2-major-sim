"""Out-of-time Cologne check of match win probabilities directly after a played map."""

import json
from datetime import date, datetime
from math import log

import httpx

from engine.probs import p_map

from ..live import remaining_series
from ..model import HERE, fit, name
from ..paper import MATCHES, get


def main():
    source = json.loads((HERE / "historical_series.json").read_text())["rows"]
    sample = [r for r in source if r["event"] == "Cologne 2026" and r["bo3"]]
    spread = fit(before_event="Cologne 2026")["fitted"]
    stages = {}
    with httpx.Client(timeout=30) as client:
        for stage, tid in enumerate((5641, 5637, 4209), 1):
            data = get(
                client,
                MATCHES,
                **{
                    "filter[matches.tournament_id][eq]": tid,
                    "with": "teams,games",
                    "page[limit]": 100,
                },
            )
            if len(data["results"]) != data["total"]["count"]:
                raise ValueError("Incomplete archive")
            stages[stage] = data["results"]
    stats = {1: [], 2: []}
    used = 0
    for r in sample:
        teams = [name(r["a"]).casefold(), name(r["b"]).casefold()]
        ms = [
            m
            for m in stages[r["stage"]]
            if m["bo_type"] == 3
            and m["status"] == "finished"
            and {name(m[k]["name"]).casefold() for k in ("team1", "team2")}
            == set(teams)
            and abs(
                (
                    datetime.fromisoformat(m["start_date"]).date()
                    - date.fromisoformat(r["date"])
                ).days
            )
            <= 1
        ]
        if len(ms) != 1:
            continue
        m = ms[0]
        first = (
            m["team1_id"]
            if name(m["team1"]["name"]).casefold() == teams[0]
            else m["team2_id"]
        )
        maps = sorted(
            [g for g in m["games"] if g["status"] == "finished"],
            key=lambda g: g["number"],
        )
        if len(maps) not in (2, 3) or [g["number"] for g in maps] != list(
            range(1, len(maps) + 1)
        ):
            continue
        winners = [(g.get("winner_team_clan") or {}).get("team_id") for g in maps]
        if any(w not in (m["team1_id"], m["team2_id"]) for w in winners):
            continue
        y = int(m["winner_team_id"] == first)
        if r["y"] != y or (winners.count(first) == 2) != bool(y):
            raise ValueError("Independent series outcomes disagree")
        used += 1
        p = p_map(r["ra"], r["rb"], spread)
        for n in range(1, len(winners)):
            left = winners[:n].count(first)
            stats[n].append(
                (
                    y,
                    remaining_series(p, 3, left, n - left),
                    remaining_series(0.5, 3, left, n - left),
                    remaining_series(p, 3, 0, 0),
                )
            )
    print(f"{used}/{len(sample)} held-out BO3s verified. Training spread {spread}.")
    for n, observations in stats.items():
        for i, model in enumerate(("ratings and score", "score only", "pre-match"), 1):
            loss = -sum(log(x[i] if x[0] else 1 - x[i]) for x in observations) / len(
                observations
            )
            brier = sum((x[i] - x[0]) ** 2 for x in observations) / len(observations)
            print(
                f"After map {n}: {len(observations)} series, {model}, Brier {brier:.4f}, log loss {loss:.4f}"
            )


if __name__ == "__main__":
    main()
