"""Map-level team strengths, a veto model, and bo3.gg map data for CS2 series prices.

Strength on a map is a team's overall strength plus a map-specific deviation that is pulled toward
zero (partial pooling), fitted as a weighted Bradley-Terry model on map winners. Weights halve every
HALF_LIFE days and only maps from the last WINDOW days count. Hyperparameters are fixed in advance:
the half-life and team ridge match the repo's recent-map challenger (scripts/validate_singapore.py);
the map ridge gives map deviations a prior standard deviation of 0.5 logits.

Series prices come from a rational veto: each team removes the map it is least likely to win and
picks the one it is most likely to win, in the Major order (Bo1: A bans 2, B bans 3, A picks from
the last 2; Bo3: A ban, B ban, A pick, B pick, A ban, B ban, decider). Team A is the team listed
first, which stands in for the higher seed.
"""

from __future__ import annotations

import csv
import gzip
import math
import time
from datetime import datetime
from pathlib import Path

import httpx
import numpy as np

HALF_LIFE = 30.0
WINDOW = 60.0
LAMBDA_TEAM = 1.0  # penalty lambda * theta^2: prior variance 0.5
LAMBDA_MAP = 2.0  # penalty lambda * delta^2: prior standard deviation 0.5
BO3 = "https://api.bo3.gg/api/v1/matches"
HEADERS = {"User-Agent": "Mozilla/5.0 (cs2-major-sim live watcher)"}
EVIDENCE = Path(__file__).resolve().parents[2] / "data/singapore2026/evidence"


def norm_map(name: str | None) -> str:
    return (name or "").lower().replace(" ", "").removeprefix("de_")


def ts(iso: str) -> float:
    return datetime.fromisoformat(iso.replace("Z", "+00:00")).timestamp()


# ---------------------------------------------------------------- data
def window_rows(label: str) -> list[tuple[float, str, int, int]]:
    """Pre-event maps saved for a Major: (finished, map, winner id, loser id)."""
    with gzip.open(EVIDENCE / f"{label}-maps.csv.gz", "rt") as f:
        return [(ts(r["finished_utc"]), norm_map(r["map"]), int(r["winner_id"]), int(r["loser_id"]))
                for r in csv.DictReader(f)]


def bo3_matches(client: httpx.Client, params: dict) -> list[dict]:
    """Finished bo3.gg matches with games and teams, every page."""
    out, offset = [], 0
    while True:
        query = {"filter[matches.status][eq]": "finished", "with": "games,teams", "sort": "id",
                 "page[limit]": 100, "page[offset]": offset, **params}
        for attempt in range(5):
            r = client.get(BO3, params=query, headers=HEADERS)
            if r.status_code == 200:
                break
            time.sleep(2 * (attempt + 1))
        r.raise_for_status()
        page = r.json()["results"]
        out += page
        if len(page) < 100:
            return out
        offset += 100
        time.sleep(0.3)


def match_rows(matches: list[dict]) -> list[tuple[float, str, int, int]]:
    """Maps from bo3.gg matches, available from the match's end (conservative)."""
    rows = []
    for m in matches:
        end = m.get("end_date")
        if not end:
            continue
        for g in m.get("games") or []:
            w = (g.get("winner_team_clan") or {}).get("team_id")
            l = (g.get("loser_team_clan") or {}).get("team_id")
            if g.get("status") == "finished" and w and l and g.get("map_name"):
                rows.append((ts(end), norm_map(g["map_name"]), int(w), int(l)))
    return rows


# ---------------------------------------------------------------- model
class MapModel:
    def __init__(self, theta: dict[int, float], delta: dict[tuple[int, str], float], counts: dict[int, int]):
        self.theta, self.delta, self.counts = theta, delta, counts

    def strength(self, team: int, m: str) -> float:
        return self.theta.get(team, 0.0) + self.delta.get((team, m), 0.0)

    def p_map(self, a: int, b: int, m: str) -> float:
        return 1 / (1 + math.exp(self.strength(b, m) - self.strength(a, m)))


def fit(rows: list[tuple[float, str, int, int]], cutoff: float, pool: list[str]) -> MapModel:
    use = [r for r in rows if 0 < (cutoff - r[0]) <= WINDOW * 86400]
    ids, inverse = np.unique([[r[2], r[3]] for r in use], return_inverse=True)
    win, lose = inverse.reshape(-1, 2).T
    age = np.array([(cutoff - r[0]) / 86400 for r in use])
    wt = 0.5 ** (age / HALF_LIFE)
    midx = {m: i for i, m in enumerate(pool)}
    mi = np.array([midx.get(r[1], -1) for r in use])
    on = mi >= 0
    T, M = len(ids), len(pool)
    theta, delta = np.zeros(T), np.zeros(T * M)
    wk, lk = win[on] * M + mi[on], lose[on] * M + mi[on]
    for _ in range(20000):
        z = theta[win] - theta[lose]
        z[on] += delta[wk] - delta[lk]
        p = 1 / (1 + np.exp(-z))
        res, cur = wt * (1 - p), wt * p * (1 - p)
        g_t = np.bincount(win, res, T) - np.bincount(lose, res, T) - 2 * LAMBDA_TEAM * theta
        d_t = np.bincount(win, cur, T) + np.bincount(lose, cur, T) + 2 * LAMBDA_TEAM
        g_d = np.bincount(wk, res[on], T * M) - np.bincount(lk, res[on], T * M) - 2 * LAMBDA_MAP * delta
        d_d = np.bincount(wk, cur[on], T * M) + np.bincount(lk, cur[on], T * M) + 2 * LAMBDA_MAP
        s_t, s_d = 0.5 * g_t / d_t, 0.5 * g_d / d_d
        theta += s_t
        delta += s_d
        if max(np.abs(s_t).max(), np.abs(s_d).max()) < 1e-8:
            break
    else:
        raise RuntimeError("map model did not converge")
    counts = np.bincount(win, minlength=T) + np.bincount(lose, minlength=T)
    th = {int(t): float(theta[i]) for i, t in enumerate(ids)}
    de = {(int(t), m): float(delta[i * M + j]) for i, t in enumerate(ids) for j, m in enumerate(pool)}
    return MapModel(th, de, {int(t): int(c) for t, c in zip(ids, counts)})


# ---------------------------------------------------------------- veto and series
def veto(p: dict[str, float], bo: int) -> list[str]:
    """Maps played under a rational veto; p maps each pool map to team A's win chance."""
    left = sorted(p)
    worst_a = lambda: min(left, key=lambda m: p[m])
    worst_b = lambda: max(left, key=lambda m: p[m])
    if bo == 1:
        for step in ("a", "a", "b", "b", "b"):
            left.remove(worst_a() if step == "a" else worst_b())
        return [max(left, key=lambda m: p[m])]
    left.remove(worst_a())
    left.remove(worst_b())
    pick_a = max(left, key=lambda m: p[m]); left.remove(pick_a)
    pick_b = min(left, key=lambda m: p[m]); left.remove(pick_b)
    left.remove(worst_a())
    left.remove(worst_b())
    return [pick_a, pick_b, left[0]]


def series_from_maps(ps: list[float], bo: int) -> float:
    if bo == 1:
        return ps[0]
    p1, p2, p3 = ps
    return p1 * p2 + p1 * (1 - p2) * p3 + (1 - p1) * p2 * p3


def series_prob(model: MapModel, a: int, b: int, pool: list[str], bo: int) -> tuple[float, float]:
    """(with veto, without veto) series probability that team A wins."""
    p = {m: model.p_map(a, b, m) for m in pool}
    with_veto = series_from_maps([p[m] for m in veto(p, bo)], bo)
    q = sum(p.values()) / len(p)
    flat = q if bo == 1 else q * q * (3 - 2 * q)
    return with_veto, flat
