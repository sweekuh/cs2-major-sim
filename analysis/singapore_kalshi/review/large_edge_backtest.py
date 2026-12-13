"""Replay small pre-match entries on archived books. This does not submit orders."""

import argparse
import gzip
import json
import sqlite3
from collections import defaultdict
from contextlib import closing
from datetime import UTC, datetime, timedelta
from decimal import ROUND_CEILING
from math import exp, log
from pathlib import Path

import httpx

from engine.probs import p_map, series_best_of

from ..events import normalize
from ..model import D, HERE, fit, order_cost, read
from ..paper import LEDGER, TOURNAMENTS, pgl_stage, scheduled_time

SIZES = (1, 2, 3, 5)
THRESHOLDS = (12.5, 15, 17.5, 20)
TARGET = "pgl-playoff-quarter-final-match-3"
CUTOFF = timedelta(minutes=2)


def official_results():
    fixtures = defaultdict(list)
    with httpx.Client(timeout=15) as client:
        for stage in range(1, 5):
            for raw in pgl_stage(client, stage):
                game = normalize(stage, raw)
                if game and game["status"] == "end" and game["consistent"]:
                    start = datetime.fromisoformat(game["start"])
                    winner = game["teams"][game["score"].index(max(game["score"]))]
                    fixtures[stage, tuple(game["teams"]), game["bo"]].append((start, winner))
    return fixtures


def match_result(mid, row, fixtures):
    if mid.startswith("pgl-playoff-") or row.get("playoff_id", "").startswith("pgl-playoff-"):
        stages = (4,)
    elif row.get("event") in TOURNAMENTS:
        stage = TOURNAMENTS.index(row["event"]) + 1
        stages = (3, 4) if stage == 3 else (stage,)
    else:
        return None
    start = datetime.fromisoformat(row["start"])
    pair = tuple(sorted(row["teams"]))
    matches = [
        (t, w) for stage in stages for t, w in fixtures[stage, pair, row["bo"]]
        if abs(start - t) <= timedelta(minutes=90)
    ]
    return matches[0] if len(matches) == 1 else None


def small_order(option, books, size):
    book = books[option["ticker"]]["book"]["orderbook_fp"]
    opposite = "no_dollars" if option["side"] == "yes" else "yes_dollars"
    levels = sorted((D(price), D(qty)) for price, qty in book[opposite])
    limit = (1 - levels[-1][0]).quantize(D(".01"), rounding=ROUND_CEILING)
    depth = sum(qty for price, qty in levels if 1 - price <= limit)
    if 0 < limit < 1 and depth >= size:
        gross, debit = order_cost([(limit, D(size))], D(str(option["fee_multiplier"])))
        return float(limit), float(debit), float(debit - gross)
    return None


def collect(fixtures):
    observations = defaultdict(list)
    canonical_ids = {}
    with closing(sqlite3.connect(LEDGER.as_uri() + "?mode=ro", uri=True)) as db:
        excluded = {r[0] for r in db.execute("SELECT at FROM excluded_close_scans")}
        for stamp, blob in db.execute("SELECT at,payload FROM scans ORDER BY at"):
            if stamp in excluded:
                continue
            at = datetime.fromisoformat(stamp)
            scan = json.loads(gzip.decompress(blob))
            if scan.get("exchange_open", True) is not True or scan.get("roster_changed") is True:
                continue
            upcoming = scan.get("pgl_matches", {})
            markets = {m["ticker"]: m for m in scan["contracts"]}
            for mid, row in scan["rows"].items():
                if not row.get("usable_close", True) or row["status"] != "upcoming" or any(row["score"]):
                    continue
                if not (result := match_result(mid, row, fixtures)):
                    continue
                official_start, winner = result
                start = min(official_start, datetime.fromisoformat(row["start"]))
                prior = upcoming.get(mid)
                if prior:
                    if prior["status"] != "upcoming" or prior["has_score"]:
                        continue
                    start = min(start, datetime.fromisoformat(prior["start"]))
                if "bo3_start" in row:
                    start = min(start, datetime.fromisoformat(row["bo3_start"]))
                if at >= start - CUTOFF:
                    continue
                options = {size: {} for size in SIZES}
                for opt in row["options"]:
                    ticker = opt["ticker"]
                    if opt["liquid_mid_c"] is None or ticker not in markets or ticker not in scan["books"]:
                        continue
                    market_start = scheduled_time(markets[ticker])
                    age = at - datetime.fromisoformat(scan["books"][ticker]["at"])
                    if market_start is None or at >= market_start - CUTOFF or not timedelta(0) <= age <= timedelta(seconds=30):
                        continue
                    team = opt["team"]
                    fair = row["fair"][team]
                    for size in SIZES:
                        if not (execution := small_order(opt, scan["books"], size)):
                            continue
                        limit, cost, fee = execution
                        current = options[size].get(team)
                        if current and cost >= current["cost"]:
                            continue
                        options[size][team] = dict(
                            team=team, ticker=ticker, side=opt["side"], p=fair["p"], lo=fair["low"],
                            price=limit, fee=fee, cost=cost, n=size, won=team == winner,
                        )
                if len(options[2]) == 2:
                    match_key = official_start, tuple(sorted(row["teams"])), row["bo"]
                    match_id = canonical_ids.setdefault(match_key, row.get("playoff_id", mid))
                    observations[match_id].append(dict(
                        at=at.astimezone(UTC), start=start.astimezone(UTC),
                        options=options, verified_open="exchange_open" in scan,
                    ))
    return observations


def pick(row, size, threshold=None):
    choices = []
    for opt in row["options"][size].values():
        floor = opt["lo"] * size - opt["cost"]
        edge = (opt["p"] - opt["cost"] / size) * 100
        if threshold is None and floor > 1e-9:
            choices.append((floor, opt))
        elif threshold is not None and floor <= 1e-9 and edge >= threshold:
            choices.append((edge, opt))
    if choices:
        return max(choices, key=lambda case: case[0])[1]
    return None


def replay(observations, size, threshold, mode):
    entries = []
    for mid, rows in observations.items():
        choices = rows[-1:] if mode == "last" else rows
        for row in choices:
            if opt := pick(row, size, threshold):
                entries.append(dict(mid=mid, at=row["at"], start=row["start"], **opt))
                break
    return sorted(entries, key=lambda row: (row["start"], row["mid"]))


def summarize(entries):
    cost = sum(row["cost"] for row in entries)
    pnl = sum(row["n"] * row["won"] - row["cost"] for row in entries)
    return dict(
        bets=len(entries), wins=sum(r["won"] for r in entries), cost=round(cost, 2),
        pnl=round(pnl, 2), roi=round(100 * pnl / cost, 1) if cost else None,
        central_ev=round(sum(r["n"] * r["p"] - r["cost"] for r in entries), 2),
        max_stake=max((r["cost"] for r in entries), default=0),
    )


def cologne(size, threshold, slippage):
    history = read(HERE / "review/cologne_joined.json")
    fitted = fit(before_event="Cologne 2026")
    entries = []
    for j in history:
        if not 0 < j["pm"] < 1 or j["lag"] >= 0:
            continue
        bo = 3 if j["bo3"] else 1
        p = series_best_of(p_map(j["ra"], j["rb"], fitted["fitted"]), bo)
        options = []
        for name, gap, fair, mid, won in (
            (j["a"], j["ra"] - j["rb"], p, j["pm"], j["y"]),
            (j["b"], j["rb"] - j["ra"], 1 - p, 1 - j["pm"], 1 - j["y"]),
        ):
            price = min(D(".99"), (D(str(round(mid, 6))) + D(str(slippage))).quantize(D(".01"), rounding=ROUND_CEILING))
            _, debit = order_cost([(price, D(size))], D(1))
            cost = float(debit)
            # Cologne has one pre-event rating snapshot per team. Keep the historical
            # fit uncertainty and residual, with no synthetic alternate team ratings.
            worst_gap = min(gap / spread for spread in fitted["spread90"])
            low = series_best_of(1 / (1 + exp(fitted["residual80"] - log(10) * worst_gap)), bo)
            if low * size <= cost + 1e-9 and (fair - cost / size) * 100 >= threshold:
                options.append(dict(n=size, team=name, p=fair, won=won, cost=cost, edge=fair-cost/size))
        if options:
            entries.append(max(options, key=lambda row: row["edge"]))
    return entries


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, help="Optional path for detailed JSON results")
    args = parser.parse_args()
    fixtures = official_results()
    data = collect(fixtures)
    report = {
        "replayed_at": datetime.now(UTC),
        "settled_fixtures": sum(map(len, fixtures.values())),
        "singapore": {},
        "cologne_proxy": {},
    }
    for window in (30, 360):
        for explicit in (False, True):
            sample = {
                mid: eligible for mid, rows in data.items() if (eligible := [
                    r for r in rows if r["start"] - r["at"] <= timedelta(minutes=window)
                    and (not explicit or r["verified_open"])
                ])
            }
            for mode in ("last", "first"):
                key = f"{window}m/{'explicit' if explicit else 'archive'}/{mode}"
                block = {"coverage": len(sample), "rules": {}}
                for size in SIZES:
                    for threshold in (None, *THRESHOLDS):
                        label = f"{size}x/{threshold if threshold is not None else 'floor'}"
                        bets = replay(sample, size, threshold, mode)
                        block["rules"][label] = dict(
                            all=summarize(bets),
                            ex_1win=summarize([r for r in bets if r["mid"] != TARGET]),
                            entries=bets,
                        )
                report["singapore"][key] = block
    for slip in (.005, .02):
        report["cologne_proxy"][str(slip)] = {
            str(t): summarize(cologne(2, t, slip)) for t in THRESHOLDS
        }
    if args.output:
        args.output.write_text(json.dumps(report, default=str, indent=2), encoding="utf-8")
    for name, block in report["singapore"].items():
        print(name, block["coverage"], {k: block["rules"][k]["ex_1win"] for k in ("2x/floor", "2x/15")})
    print("Cologne proxy:", report["cologne_proxy"])


if __name__ == "__main__":
    main()
