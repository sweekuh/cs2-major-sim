"""Record public scoreboard and book receipt times on a Singapore Major playoff day."""

import argparse
import gzip
import json
import sqlite3
import time
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from datetime import datetime

import httpx

from ..events import normalize
from ..model import name
from ..paper import BASE, PGL, get, scheduled_time
from .break_books import STATE
from .round5_timing import observe


MATCHES = {
    "semi-final match 1": "KXCS2GAME-26DEC120700NAVIG2",
    "semi-final match 2": "KXCS2GAME-26DEC120700FURIAONE",
}
FILE = STATE / "playoff-semifinal-public-timing.sqlite3"
END = datetime.fromisoformat("2026-12-12T18:00:00+00:00").timestamp()
FINAL_DAY_MATCHES = {
    "third place decider": "KXCS2GAME-26DEC130130ONEG2",
    "final": "KXCS2GAME-26DEC130500FURIANAVI",
}
FINAL_DAY_FILE = STATE / "playoff-final-day-public-timing.sqlite3"
FINAL_DAY_END = datetime.fromisoformat("2026-12-13T18:00:00+00:00").timestamp()
FINAL_DAY_TITLE_TICKERS = ("KXCS2-PGLSG26-NAVI", "KXCS2-PGLSG26-FURIA")


def map_fixtures(client, matches):
    fixtures = {}
    rows = get(client, PGL + "playoffsEndpoint")
    for row in rows:
        slot = row["round"].strip().casefold()
        if slot not in matches:
            continue
        fixture = normalize(4, row)
        expected_format = 5 if slot == "final" else 3
        if not fixture or not fixture["consistent"] or fixture["bo"] != expected_format or slot in fixtures:
            raise ValueError(f"Invalid official playoff fixture: {slot}")
        ticker = matches[slot]
        start = datetime.fromisoformat(fixture["start"])
        milestones = get(client, BASE + "/milestones", related_event_ticker=ticker, limit=20)
        matching = [
            m for m in milestones["milestones"]
            if m["type"] == "esports_match"
            and m["details"]["main_game_event_ticker"] == ticker
            and m["details"]["tournament_name"] == "PGL Major Singapore 2026"
            and m["details"]["num_periods"] == fixture["bo"]
            and datetime.fromisoformat(m["start_date"]) == start
        ]
        if len(matching) != 1 or milestones.get("cursor"):
            raise ValueError(f"Unable to verify the public data milestone for {slot}")
        market_rows = get(client, BASE + "/events/" + ticker)["markets"]
        markets = [m for m in market_rows if m["event_ticker"] == ticker]
        if len(markets) != 2 or {name(m["yes_sub_title"]) for m in markets} != set(fixture["teams"]):
            raise ValueError(f"Unexpected series listings for {slot}")
        fixtures[slot] = {
            "fixture": fixture,
            "milestone": matching[0],
            "markets": markets,
            "contract_times_match": all(scheduled_time(m) == start for m in markets),
        }
    if set(fixtures) != set(matches):
        raise ValueError("The official schedule must contain both requested fixtures")
    return fixtures


def run(probe=False, final_day=False):
    matches = FINAL_DAY_MATCHES if final_day else MATCHES
    archive = FINAL_DAY_FILE if final_day else FILE
    deadline = FINAL_DAY_END if final_day else END
    STATE.mkdir(parents=True, exist_ok=True)
    with (
        closing(sqlite3.connect(archive, timeout=10)) as db,
        httpx.Client(timeout=5) as client,
        ThreadPoolExecutor(max_workers=10) as pool,
    ):
        fixtures = map_fixtures(client, matches)
        starts = {
            slot: datetime.fromisoformat(info["fixture"]["start"]).timestamp()
            for slot, info in fixtures.items()
        }
        db.execute("CREATE TABLE IF NOT EXISTS samples(at REAL PRIMARY KEY, probe INTEGER, payload BLOB)")
        ended = {}
        while probe or time.time() < deadline:
            at = time.time()
            remaining = [slot for slot in fixtures if at < ended.get(slot, deadline) + 300]
            if not probe and not remaining:
                return
            active = [slot for slot in remaining if probe or at >= starts[slot] - 1800]
            if not active:
                time.sleep(30)
                continue
            tasks = {
                "pgl": pool.submit(observe, client, PGL + "playoffsEndpoint", {}, lambda data: data),
                "exchange": pool.submit(
                    observe, client, BASE + "/exchange/status", {}, lambda data: data["trading_active"]
                ),
            }
            for slot in active:
                milestone_id = fixtures[slot]["milestone"]["id"]
                tasks[slot] = pool.submit(
                    observe, client, BASE + "/live_data/milestone/" + milestone_id, {},
                    lambda payload: payload["live_data"],
                )
            book_tickers = [m["ticker"] for slot in active for m in fixtures[slot]["markets"]]
            if final_day and "final" in active:
                book_tickers.extend(FINAL_DAY_TITLE_TICKERS)
            for ticker in book_tickers:
                tasks[ticker] = pool.submit(
                    observe, client, BASE + "/markets/" + ticker + "/orderbook", {},
                    lambda payload: payload["orderbook_fp"],
                )
            sample = {key: task.result() for key, task in tasks.items()}
            for row in sample["pgl"].get("data", []):
                slot = row["round"].strip().casefold()
                if slot in active and row["status"] == "end":
                    game = normalize(4, row)
                    if game and game["consistent"] and game["teams"] == fixtures[slot]["fixture"]["teams"]:
                        ended.setdefault(slot, sample["pgl"]["received"])
            sample["fixtures"] = {slot: fixtures[slot] for slot in active}
            with db:
                db.execute("INSERT INTO samples VALUES(?,?,?)", (at, int(probe), gzip.compress(json.dumps(sample).encode())))
            if probe:
                return
            time.sleep(max(0.25, at + 6 - time.time()))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--probe", action="store_true", help="Save one labeled connectivity sample.")
    parser.add_argument("--final-day", action="store_true", help="Record the third-place match and BO5 final.")
    options = parser.parse_args()
    run(options.probe, options.final_day)
