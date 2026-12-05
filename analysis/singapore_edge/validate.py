"""Walk-forward test of the map model against Polymarket closing prices (the step 2 gate).

Test matches: IEM Cologne 2026 Stages 1-2 (Polymarket 1-minute history saved by the derivative
backtest) and PGL Singapore 2026 Stages 1-2 (closing prices the live pricer cached). Austin and
Budapest have no saved price history, so they are not tested. For every test match the model is
refit on maps finished before the match started: the event's saved pre-event window plus the
event's own earlier maps from bo3.gg, counted only once their match had ended.

Pre-registered gate (December 5, before any result was computed): the map model with veto passes if
its mean log loss over all test matches is lower than the closing price's.

Usage: PYTHONPATH=. uv run --frozen python -m analysis.singapore_edge.validate
"""

from __future__ import annotations

import collections
import gzip
import json
import math
import re
from pathlib import Path

import httpx
import numpy as np

from analysis.singapore_live import markets as mk
from analysis.singapore_live.names import canon

from . import mapmodel as mm

ROOT = Path(__file__).resolve().parents[2]
HERE = Path(__file__).resolve().parent
CACHE = HERE / "data/bo3_event_matches.json.gz"
OUT = HERE / "validation.json"
TOURNAMENTS = {("cologne", 1): 5641, ("cologne", 2): 5637, ("singapore", 1): 6269, ("singapore", 2): 6268}
CLIP = 0.005


def norm(name: str) -> str:
    return re.sub(r"[^a-z0-9]", "", (name or "").lower())


def event_matches() -> dict:
    if CACHE.exists():
        return json.loads(gzip.open(CACHE, "rt").read())
    out = {}
    with httpx.Client(timeout=40) as c:
        for (event, stage), tid in TOURNAMENTS.items():
            out[f"{event}-{stage}"] = mm.bo3_matches(c, {"filter[matches.tournament_id][eq]": tid})
    CACHE.parent.mkdir(exist_ok=True)
    with gzip.open(CACHE, "wt") as f:
        json.dump(out, f)
    return out


def team_of(m: dict, side: str) -> dict:
    return m.get(side) or {}


def find_pair(bo3: list[dict], names: list[str], start: float, key=norm) -> tuple[dict, list[int]] | None:
    """The bo3.gg match for these two teams nearest to the start, with team ids in the given order."""
    best = None
    for m in bo3:
        t1, t2 = team_of(m, "team1"), team_of(m, "team2")
        labels = {t1.get("id"): {key(t1.get("name")), key(t1.get("slug") or "")},
                  t2.get("id"): {key(t2.get("name")), key(t2.get("slug") or "")}}
        ids = []
        for n in names:
            k = key(n)
            hit = [i for i, ls in labels.items() if any(k and (k == l or (len(k) > 3 and (k in l or l in k))) for l in ls if l)]
            if len(hit) != 1:
                break
            ids.append(hit[0])
        if len(ids) == 2 and ids[0] != ids[1] and m.get("start_date"):
            gap = abs(mm.ts(m["start_date"]) - start)
            if gap < 12 * 3600 and (best is None or gap < best[0]):
                best = (gap, m, ids)
    return (best[1], best[2]) if best else None


def pool_of(matches: list[dict]) -> list[str]:
    c = collections.Counter(mm.norm_map(g.get("map_name")) for m in matches for g in m.get("games") or []
                            if g.get("status") == "finished" and g.get("map_name"))
    return sorted(m for m, _ in c.most_common(7))


def cologne_tests(bo3: dict) -> list[dict]:
    data = json.loads(gzip.open(ROOT / "analysis/singapore_live/data/cologne_bt.json.gz", "rt").read())
    tests = []
    for m in data["matches"]:
        pre = [p for t, p in m["hist"] if t <= m["start"]]
        found = find_pair(bo3[f"cologne-{m['stage']}"], m["outcomes"], m["start"])
        if not pre or not found:
            print("cologne: skipped", m["slug"], "no price" if not pre else "no bo3.gg match")
            continue
        match, ids = found
        tests.append({"event": "cologne", "stage": m["stage"], "slug": m["slug"], "teams": m["outcomes"], "ids": ids,
                      "start": float(m["start"]), "bo": int(match["bo_type"]), "close": float(pre[-1]),
                      "y": int(m["result"][0] == "1")})
    return tests


def singapore_tests(bo3: dict) -> list[dict]:
    closes = json.loads((ROOT / "analysis/singapore_live/ledger/closing.json").read_text())
    feed = json.loads((ROOT / "analysis/singapore_live/ledger/feed.json").read_text())["fixtures"]
    events = []
    with httpx.Client(timeout=40) as c:
        for off in range(0, 2000, 200):
            page = mk._json(c, "GET", f"{mk.GAMMA}/events", params={"tag_id": mk.SINGAPORE_TAG, "limit": 200, "offset": off})
            events += page
            if len(page) < 200:
                break
    by_slug = {info["slug"]: info for info in mk.poly_matches(events).values()}
    canon_key = lambda n: norm(canon(n, strict=False))
    tests = []
    for slug, close in closes.items():
        info = by_slug.get(slug)
        if close is None or not info or info["stage"] not in (1, 2):
            print("singapore: skipped", slug, "no close" if close is None else "no market")
            continue
        a, b = info["outcomes"]
        fx = [f for f in feed.values() if f["stage"] == info["stage"] and {f["a"], f["b"]} == {a, b}]
        if len(fx) != 1:
            print("singapore: skipped", slug, "fixture", len(fx))
            continue
        f = fx[0]
        start = min(mm.ts(f["start"]), mm.ts(info["start"].replace(" ", "T").replace("+00", "+00:00")) if info.get("start") else 1e12)
        found = find_pair(bo3[f"singapore-{info['stage']}"], [a, b], start, key=canon_key)
        if not found or f["status"] != "end":
            print("singapore: skipped", slug, "no bo3.gg match" if not found else "unfinished")
            continue
        winner = f["a"] if f["score"][0] > f["score"][1] else f["b"]
        tests.append({"event": "singapore", "stage": info["stage"], "slug": slug, "teams": [a, b], "ids": found[1],
                      "start": start, "bo": int(f["bo"]), "close": float(close), "y": int(winner == a)})
    return tests


def ll(p: np.ndarray, y: np.ndarray) -> np.ndarray:
    p = np.clip(p, CLIP, 1 - CLIP)
    return -(y * np.log(p) + (1 - y) * np.log(1 - p))


def logit(p):
    p = np.clip(p, CLIP, 1 - CLIP)
    return np.log(p / (1 - p))


def summarize(rows: list[dict], rng) -> dict:
    y = np.array([r["y"] for r in rows], float)
    close, veto, flat = (np.array([r[k] for r in rows]) for k in ("close", "veto", "flat"))
    l_close, l_veto, l_flat = ll(close, y), ll(veto, y), ll(flat, y)
    n = len(y)
    idx = rng.integers(0, n, (20000, n))
    def ci(d):
        means = d[idx].mean(axis=1)
        return [round(float(np.percentile(means, 2.5)), 4), round(float(np.percentile(means, 97.5)), 4)]
    ws = np.linspace(-0.5, 1.5, 81)
    blend = lambda sel: [float(ll(1 / (1 + np.exp(-((1 - w) * logit(close[sel]) + w * logit(veto[sel])))), y[sel]).mean()) for w in ws]
    best = float(ws[int(np.argmin(blend(slice(None))))])
    boot_w = [float(ws[int(np.argmin(blend(i)))]) for i in idx[:2000]]
    return {"n": n, "log_loss": {"close": round(float(l_close.mean()), 4), "veto": round(float(l_veto.mean()), 4),
                                 "flat": round(float(l_flat.mean()), 4), "coin": round(math.log(2), 4)},
            "veto_minus_close": {"mean": round(float((l_veto - l_close).mean()), 4), "ci95": ci(l_veto - l_close)},
            "flat_minus_close": {"mean": round(float((l_flat - l_close).mean()), 4), "ci95": ci(l_flat - l_close)},
            "best_blend_weight_on_model": {"w": best, "ci95": [float(np.percentile(boot_w, 2.5)), float(np.percentile(boot_w, 97.5))]},
            "favorite_won": {"close": round(float(np.mean((close > 0.5) == (y == 1))), 3),
                             "veto": round(float(np.mean((veto > 0.5) == (y == 1))), 3)}}


def main() -> dict:
    bo3 = event_matches()
    windows = {"cologne": mm.window_rows("cologne"), "singapore": mm.window_rows("singapore")}
    in_event = {e: mm.match_rows(bo3[f"{e}-1"] + bo3[f"{e}-2"]) for e in windows}
    pools = {e: pool_of(bo3[f"{e}-1"] + bo3[f"{e}-2"]) for e in windows}
    tests = cologne_tests(bo3) + singapore_tests(bo3)
    fits = {}
    for t in sorted(tests, key=lambda r: r["start"]):
        key = (t["event"], t["start"])
        if key not in fits:
            rows = windows[t["event"]] + [r for r in in_event[t["event"]] if r[0] < t["start"]]
            fits[key] = mm.fit(rows, t["start"], pools[t["event"]])
        model = fits[key]
        a, b = t["ids"]
        t["veto"], t["flat"] = mm.series_prob(model, a, b, pools[t["event"]], t["bo"])
        t["maps_seen"] = [model.counts.get(a, 0), model.counts.get(b, 0)]
    rng = np.random.default_rng(20261205)
    out = {"gate": "veto log loss < close log loss over all test matches",
           "hyperparameters": {"half_life_days": mm.HALF_LIFE, "window_days": mm.WINDOW,
                               "lambda_team": mm.LAMBDA_TEAM, "lambda_map": mm.LAMBDA_MAP},
           "pools": pools, "summary": {}, "rows": tests}
    for name, sel in (("all", lambda r: True), ("cologne", lambda r: r["event"] == "cologne"),
                      ("singapore", lambda r: r["event"] == "singapore")):
        out["summary"][name] = summarize([r for r in tests if sel(r)], rng)
    s = out["summary"]["all"]["log_loss"]
    out["gate_passed"] = s["veto"] < s["close"]
    OUT.write_text(json.dumps(out, indent=1) + "\n", encoding="utf-8")
    return out


if __name__ == "__main__":
    res = main()
    print(json.dumps({"pools": res["pools"], "summary": res["summary"], "gate_passed": res["gate_passed"]}, indent=1))
