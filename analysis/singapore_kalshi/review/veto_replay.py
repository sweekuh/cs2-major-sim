"""Research-only comparison of score, map identity and pick ownership in BO3s."""

import csv
import gzip
import json
import math
from collections import Counter
from datetime import date, datetime, timedelta

import httpx
import numpy as np

from engine.probs import p_map
from scripts.singapore_stage1 import SPREAD
from scripts.validate_singapore import EVIDENCE, fit_form

from ..model import HERE, fit, forecast, name
from ..paper import MATCHES, get, pgl_stage, pgl_start
from ..veto_order import veto

STAGES = {
    "austin": (3567, 4523, 4524),
    "budapest": (4473, 4863, 3579),
    "cologne": (5641, 5637, 4209),
}
VARIANTS = ("score", "maps", "maps+picks")


def map_effects(label):
    """Fit a team deviation for each map, after accounting for opponent strength."""
    window = json.loads((EVIDENCE / "map-sources.json").read_text())["windows"][label]
    cutoff = datetime.fromisoformat(window["before_utc"])
    strength, _ = fit_form(label, cutoff)
    with gzip.open(EVIDENCE / f"{label}-maps.csv.gz", "rt") as stream:
        rows = list(csv.DictReader(stream))
    effects, counts = {}, Counter()
    for arena in sorted({r["map"] for r in rows}):
        maps = [r for r in rows if r["map"] == arena]
        ids, inverse = np.unique(
            [(int(r["winner_id"]), int(r["loser_id"])) for r in maps],
            return_inverse=True,
        )
        w, l = inverse.reshape(-1, 2).T
        pooled = np.array([strength[i] * math.log(10) / SPREAD for i in ids])
        weight = np.array(
            [
                0.5
                ** (
                    (cutoff - datetime.fromisoformat(r["finished_utc"])).total_seconds()
                    / (30 * 86400)
                )
                for r in maps
            ]
        )
        offset = np.zeros(len(ids))
        # Same ridge precision as the repository's pooled fit. Unobserved effects are zero.
        for _ in range(4000):
            total = pooled + offset
            p = 1 / (1 + np.exp(total[l] - total[w]))
            residual = weight * (1 - p)
            curvature = residual * p
            grad = (
                np.bincount(w, residual, len(ids))
                - np.bincount(l, residual, len(ids))
                - 2 * offset
            )
            step = grad / (
                2
                + np.bincount(w, curvature, len(ids))
                + np.bincount(l, curvature, len(ids))
            )
            offset += 0.5 * step
            if np.max(abs(step)) < 1e-8:
                break
        else:
            raise ValueError("Map fit failed to converge")
        effects.update({(i, arena): float(x) for i, x in zip(ids, offset)})
        counts.update(
            {
                (i, arena): int(n)
                for i, n in zip(ids, np.bincount(np.r_[w, l], minlength=len(ids)))
            }
        )
    return effects, counts


def series_maps(p, ids, order, effects):
    left, right = ids
    prior = math.log(p / (1 - p))
    return [
        (
            prior + effects.get((left, arena), 0) - effects.get((right, arena), 0),
            int(picker == left) - int(picker == right),
        )
        for arena, picker in order
    ]


def matches(client, tid):
    d = get(
        client,
        MATCHES,
        **{
            "filter[matches.tournament_id][eq]": tid,
            "with": "teams,games,match_maps",
            "page[limit]": 100,
        },
    )
    if len(d["results"]) != d["total"]["count"]:
        raise ValueError("Incomplete fixture archive")
    return d["results"]


def verified_series(client, label):
    ratings = json.loads((HERE / "historical_series.json").read_text())["rows"]
    ratings = [r for r in ratings if r["event"].lower().startswith(label) and r["bo3"]]
    verified = 0
    for stage, tid in enumerate(STAGES[label], 1):
        games = matches(client, tid)
        for r in (r for r in ratings if r["stage"] == stage):
            target = [name(r[k]).casefold() for k in ("a", "b")]
            found = [
                m
                for m in games
                if m["bo_type"] == 3
                and m["status"] == "finished"
                and {name(m[k]["name"]).casefold() for k in ("team1", "team2")}
                == set(target)
                and abs(
                    datetime.fromisoformat(m["start_date"]).date()
                    - date.fromisoformat(r["date"])
                )
                <= timedelta(days=1)
            ]
            if len(found) != 1:
                continue
            (m,) = found
            order = veto(m)
            played = sorted(
                (g for g in m["games"] if g["status"] == "finished"),
                key=lambda g: g["number"],
            )
            if not order or len(played) not in (2, 3):
                continue
            ids = [m["team1_id"], m["team2_id"]]
            if name(m["team1"]["name"]).casefold() != target[0]:
                ids.reverse()
            winners = [(g.get("winner_team_clan") or {}).get("team_id") for g in played]
            if any(w not in ids for w in winners) or any(
                g["number"] != i + 1 or g["map_name"] != order[i][0]
                for i, g in enumerate(played)
            ):
                continue
            outcomes = [int(w == ids[0]) for w in winners]
            y = int(sum(outcomes) == 2)
            if (
                y != r["y"]
                or y != int(m["winner_team_id"] == ids[0])
                or outcomes.count(y) != 2
            ):
                raise ValueError("Winner disagrees with independent series record")
            verified += 1
            yield r, m, ids, order, played, outcomes
    print(label, "verified veto and result", verified, "/", len(ratings))


def examples(client, label, spread):
    effects, _ = map_effects(label)
    out = []
    for r, _, ids, order, _, outcomes in verified_series(client, label):
        p = p_map(r["ra"], r["rb"], spread)
        out.append((p, series_maps(p, ids, order, effects), outcomes, r["y"]))
    return out


def sigmoid(x):
    return 1 / (1 + math.exp(-x))


def pick_coefficient(train):
    # A common signed pick effect conditional on rating and map, fit on earlier Majors only.
    picked = [
        (z, s, y)
        for _, maps, outcomes, _ in train
        for (z, s), y in zip(maps, outcomes)
        if s
    ]
    beta = 0.0
    for _ in range(40):
        grad, curvature = -2 * beta, 2.0
        for z, sign, y in picked:
            p = sigmoid(z + beta * sign)
            grad += sign * (y - p)
            curvature += p * (1 - p)
        step = grad / curvature
        beta += step
        if abs(step) < 1e-10:
            return beta
    raise ValueError("Pick fit failed to converge")


def after_first(won, second, third):
    return 1 - (1 - second) * (1 - third) if won else second * third


def benchmark(sample, beta):
    for n in (1, 2):
        rows = []
        for p, maps, wins, y in sample:
            if n >= len(wins):
                continue
            forecasts = []
            for variant in VARIANTS:
                probs = [
                    p
                    if variant == "score"
                    else sigmoid(z + (beta * s if variant == "maps+picks" else 0))
                    for z, s in maps
                ]
                forecasts.append(
                    after_first(wins[0], *probs[1:]) if n == 1 else probs[2]
                )
            rows.append((y, forecasts))
        y = np.array([r[0] for r in rows])[:, None]
        pred = np.array([r[1] for r in rows])
        brier = (y - pred) ** 2
        loss = -np.log(np.where(y, pred, 1 - pred))
        # One row per series at each break; resample the paired differences.
        ix = np.random.default_rng(2026).integers(0, len(rows), size=(5000, len(rows)))
        delta = (brier[:, -1] - brier[:, 0])[ix].mean(axis=1)
        print(
            "after map",
            n,
            "series",
            len(rows),
            "Brier",
            brier.mean(axis=0).round(4),
            "log loss",
            loss.mean(axis=0).round(4),
            "paired Brier difference 95% bootstrap",
            np.quantile(delta, [0.025, 0.975]).round(4),
        )


def live_examples(client, beta):
    effects, counts = map_effects("singapore")
    recent = matches(client, 6269)
    fitted = fit()
    for m in pgl_stage(client, 1):
        if (
            m["format"] != "BO3"
            or m["status"] == "end"
            or len(m["maps"]) != 3
            or not all(g["map"] for g in m["maps"])
        ):
            continue
        teams = [name(m[k]) for k in ("leftTeam", "rightTeam")]
        found = [
            g
            for g in recent
            if g.get("team1")
            and g.get("team2")
            and {name(g[k]["name"]) for k in ("team1", "team2")} == set(teams)
            and g["bo_type"] == 3
            and abs(datetime.fromisoformat(g["start_date"]) - pgl_start(m))
            <= timedelta(minutes=90)
            and g["status"] in ("current", "upcoming")
        ]
        if len(found) != 1:
            continue
        (g,) = found
        ids = [g["team1_id"], g["team2_id"]]
        if name(g["team1"]["name"]) != teams[0]:
            ids.reverse()
        sequence = [a["map"] for a in m["maps"]]
        owner = veto(g)
        if owner and sequence != [arena for arena, _ in owner]:
            print("Sources disagree on veto", teams)
            continue
        ratings = forecast(*teams, 1, fitted)
        prior = ratings["p"]
        maps = series_maps(
            prior, ids, owner or [(arena, None) for arena in sequence], effects
        )
        probs = [sigmoid(z + beta * s) for z, s in maps]
        print(
            teams,
            sequence,
            "pick owners",
            owner,
            "map samples",
            [[counts[i, a] for a in sequence] for i in ids],
            "map chances",
            np.round(probs, 4),
            "rating-only map",
            round(prior, 4),
            "series if left wins/loses first",
            np.round([after_first(w, *probs[1:]) for w in (1, 0)], 4),
            "rating-only branches",
            np.round([after_first(w, prior, prior) for w in (1, 0)], 4),
            "map chances at rating stress endpoints",
            [
                [
                    round(sigmoid(z + beta * s), 4)
                    for z, s in series_maps(
                        ratings[k],
                        ids,
                        owner or [(arena, None) for arena in sequence],
                        effects,
                    )
                ]
                for k in ("low", "high")
            ],
        )


def main():
    spread = fit(before_event="Cologne 2026")["fitted"]
    with httpx.Client(timeout=25) as client:
        train = examples(client, "austin", spread) + examples(
            client, "budapest", spread
        )
        beta = pick_coefficient(train)
        print("earlier-event pick log odds", round(beta, 4), "variants", VARIANTS)
        benchmark(examples(client, "cologne", spread), beta)
        live_examples(client, beta)


if __name__ == "__main__":
    main()
