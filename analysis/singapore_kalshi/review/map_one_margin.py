"""Does the winning margin on map one help predict map two in a Swiss BO3?"""

import argparse
import csv
import math
from pathlib import Path

import httpx
import numpy as np

from ..model import fit
from .veto_replay import STAGES, map_effects, verified_series


ARCHIVE = Path(__file__).with_name("map_one_margin.csv")


def extract():
    rows = []
    seen = set()
    with httpx.Client(timeout=30) as client:
        for event in STAGES:
            for r, m, ids, order, played, wins in verified_series(client, event):
                first = played[0]
                hi, lo = first["winner_clan_score"], first["loser_clan_score"]
                if not isinstance(hi, int) or not isinstance(lo, int):
                    continue
                regulation = hi == 13 and 0 <= lo <= 11
                overtime = hi >= 16 and (hi - 16) % 3 == 0 and 2 <= hi - lo <= 4
                if hi + lo != first["rounds_count"] or not (regulation or overtime):
                    continue
                if m["id"] in seen:
                    raise ValueError(f"Duplicate match {m['id']}")
                seen.add(m["id"])
                winner, other = ids if wins[0] else reversed(ids)
                rows.append(dict(
                    event=event, date=m["start_date"][:10], match_id=m["id"],
                    winner_id=winner, opponent_id=other,
                    winner_rating=r["ra"] if wins[0] else r["rb"],
                    opponent_rating=r["rb"] if wins[0] else r["ra"],
                    first_map=order[0][0], rounds_won=hi, rounds_lost=lo,
                    second_map=order[1][0], second_picker=order[1][1],
                    won_second=int(wins[1] == wins[0]),
                ))
    if {r["event"] for r in rows} != set(STAGES):
        raise ValueError("Missing event archive")
    temp = ARCHIVE.with_suffix(".csv.tmp")
    with temp.open("w", encoding="utf-8", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=rows[0], lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    temp.replace(ARCHIVE)


def model_inputs(rows, spread):
    effects = {event: map_effects(event)[0] for event in {r["event"] for r in rows}}
    offsets, features = [], []
    for row in rows:
        winner, other = int(row["winner_id"]), int(row["opponent_id"])
        arena = row["second_map"]
        diff = int(row["winner_rating"]) - int(row["opponent_rating"])
        table = effects[row["event"]]
        offsets.append(diff * math.log(10) / spread + table.get((winner, arena), 0)
                       - table.get((other, arena), 0))
        pick = 1 if int(row["second_picker"]) == winner else -1
        margin = int(row["rounds_won"]) - int(row["rounds_lost"])
        features.append([1, pick, (margin - 6) / 6])
    return np.array(offsets), np.array(features), np.array([int(r["won_second"]) for r in rows])


def logistic_fit(offset, x, y):
    # Same ridge precision as the veto study. The intercept measures carryover
    # for the map-one winner after team, map, and pick adjustments.
    beta = np.zeros(x.shape[1])
    for _ in range(50):
        p = 1 / (1 + np.exp(-(offset + x @ beta)))
        grad = x.T @ (y - p) - 2 * beta
        curvature = (x.T * (p * (1 - p))) @ x + 2 * np.eye(len(beta))
        step = np.linalg.solve(curvature, grad)
        beta += step
        if np.max(np.abs(step)) < 1e-10:
            return beta
    raise ValueError("Margin fit failed to converge")


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--fetch", action="store_true", help="Rebuild the compact historical map extract")
    if ap.parse_args().fetch:
        extract()
    with ARCHIVE.open(encoding="utf-8", newline="") as file:
        rows = list(csv.DictReader(file))
    train = np.array([r["event"] in ("austin", "budapest") for r in rows])
    test = np.array([r["event"] == "cologne" for r in rows])
    spread = fit(before_event="Cologne 2026")["fitted"]
    off, x, y = model_inputs(rows, spread)
    print("Spread", spread, "series by event", {e: sum(r["event"] == e for r in rows) for e in STAGES})
    scores = []
    for label, cols in [("result", 2), ("result + round margin", 3)]:
        beta = logistic_fit(off[train], x[train, :cols], y[train])
        z = off[test] + x[test, :cols] @ beta
        p = 1 / (1 + np.exp(-z))
        brier = (p - y[test]) ** 2
        loss = np.logaddexp(0, z) - y[test] * z
        print(label, "fit", beta.round(5), "Brier", round(brier.mean(), 5),
              "log loss", round(loss.mean(), 5))
        scores.append(brier)
    # Resample complete UTC match days, weighting each sampled series equally.
    delta = scores[1] - scores[0]
    dates = np.array([r["date"] for r in rows])[test]
    groups = [delta[dates == day] for day in np.unique(dates)]
    draws = np.random.default_rng(20261125).integers(len(groups), size=(10000, len(groups)))
    replicates = (np.array([g.sum() for g in groups])[draws].sum(axis=1)
                  / np.array([g.size for g in groups])[draws].sum(axis=1))
    print("Paired Brier difference", round(delta.mean(), 5), "UTC match days", len(groups),
          "95% bootstrap interval", np.quantile(replicates, [.025, .975]).round(5))


if __name__ == "__main__":
    main()
