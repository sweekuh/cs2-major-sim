"""Prospective, public order-book study of the Singapore Round 4 BO3s."""

import argparse
import gzip
import json
import sqlite3
import time
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from datetime import datetime

import httpx

from ..model import HERE
from ..paper import belongs
from ..trade import BASE, STATE


FREEZE = "2026-11-25T22:13:00+00:00"
END = datetime.fromisoformat("2026-11-26T16:00:00+00:00").timestamp()
JOURNAL = STATE / "round4-break-books.sqlite3"
STAGE2_FREEZE = "2026-11-29T21:48:20.592075+00:00"
STAGE2_END = datetime.fromisoformat("2026-11-30T16:00:00+00:00").timestamp()


def readonly(path):
    return sqlite3.connect(path.as_uri() + "?mode=ro", uri=True, timeout=3)


def fixtures(stage=1):
    freeze = FREEZE if stage == 1 else STAGE2_FREEZE
    date = "2026-11-26" if stage == 1 else "2026-11-30"
    with closing(readonly(HERE / "paper.sqlite3")) as db:
        (raw,) = db.execute(
            "SELECT payload FROM scans WHERE at<=? ORDER BY at DESC LIMIT 1", (freeze,)
        ).fetchone()
    cohort = {}
    for row in json.loads(gzip.decompress(raw))["rows"].values():
        teams = sorted(row["teams"])
        tickers = sorted({o["ticker"] for o in row["options"]})
        if row["bo"] != 3 or not row["start"].startswith(date) or len(tickers) != 2:
            raise ValueError("Unexpected frozen cohort")
        cohort[f"{stage}/" + "/".join(teams)] = (row, tickers)
    if len(cohort) != 6:
        raise ValueError("Incomplete frozen Round 4 observations")
    return cohort


def fetch_book(client, ticker):
    sent = time.time()
    try:
        reply = client.get(f"{BASE}/markets/{ticker}/orderbook", headers={"Cache-Control": "no-cache"})
        received = time.time()
        reply.raise_for_status()
        book = reply.json()["orderbook_fp"]
        if not all(isinstance(book[k], list) for k in ("yes_dollars", "no_dollars")):
            raise ValueError("Invalid order book")
        return (ticker, sent, received, reply.headers.get("date"), reply.headers.get("age"),
                json.dumps(book), None)
    except (httpx.HTTPError, KeyError, ValueError, TypeError) as exc:
        return (ticker, sent, time.time(), None, None, None, type(exc).__name__)


def sample(db, pool, client, event_id, phase, tickers):
    if db.execute("SELECT 1 FROM books WHERE event=? AND phase=?", (event_id, phase)).fetchone():
        return
    futures = [pool.submit(fetch_book, client, t) for t in tickers]
    rows = [(event_id, phase, *f.result()) for f in futures]
    with db:
        db.executemany("INSERT OR IGNORE INTO books VALUES(?,?,?,?,?,?,?,?,?)", rows)


def run(stage=1):
    cohort = fixtures(stage)
    journal = JOURNAL if stage == 1 else STATE / "stage2-round4-break-books.sqlite3"
    end = END if stage == 1 else STAGE2_END
    start = min(datetime.fromisoformat(row["start"]).timestamp() for row, _ in cohort.values())
    with (closing(sqlite3.connect(journal)) as db, closing(readonly(STATE / "events.sqlite3")) as events,
          httpx.Client(timeout=3) as client, ThreadPoolExecutor(max_workers=2) as pool):
        db.executescript("""
            CREATE TABLE IF NOT EXISTS books(event TEXT,phase TEXT,ticker TEXT,sent REAL,received REAL,
                server_date TEXT,cache_age TEXT,book TEXT,error TEXT,PRIMARY KEY(event,phase,ticker));
            CREATE TABLE IF NOT EXISTS breaks(event TEXT PRIMARY KEY,payload TEXT,first_seen REAL,
                first_check_seen REAL,worker_state TEXT);
        """)
        for fixture, (row, tickers) in cohort.items():
            for ticker in tickers:
                market = client.get(f"{BASE}/markets/{ticker}").raise_for_status().json()["market"]
                if market["ticker"] != ticker or not belongs(market, row):
                    raise ValueError("Frozen ticker failed fixture validation")
            sample(db, pool, client, fixture, "prematch_probe", tickers)
        completed = set()
        while time.time() < end:
            if time.time() < start - 1800:
                time.sleep(30)
                continue
            for raw, decision, attempts in events.execute("""
                SELECT e.payload,e.decision,a.n FROM events e LEFT JOIN attempts a ON a.id=e.id
                WHERE e.kind='map_end' AND json_extract(e.payload,'$.observed')>=?
            """, (start - 1800,)).fetchall():
                p = json.loads(raw)
                if p["fixture"] not in cohort or p["bo"] != 3 or p["status"] != "live":
                    continue
                event_id, seen = p["id"], time.time()
                if event_id in completed:
                    continue
                with db:
                    db.execute("INSERT OR IGNORE INTO breaks(event,payload,first_seen) VALUES(?,?,?)",
                               (event_id, raw, seen))
                state = json.loads(decision)["state"] if decision else None
                checked = bool(attempts) or state in ("filled", "checked")
                if checked:
                    with db:
                        db.execute("UPDATE breaks SET first_check_seen=? WHERE event=? AND first_check_seen IS NULL",
                                   (seen, event_id))
                if state:
                    with db:
                        db.execute("UPDATE breaks SET worker_state=? WHERE event=? AND worker_state IS NOT ?",
                                   (state, event_id, state))
                if not p["timely"] or not 0 <= seen - p["observed"] < 90:
                    if state:
                        completed.add(event_id)
                    continue
                _, tickers = cohort[p["fixture"]]
                sample(db, pool, client, event_id, "first_observed", tickers)
                if checked and time.time() - p["observed"] < 90:
                    sample(db, pool, client, event_id, "first_check_observed", tickers)
                if state:
                    completed.add(event_id)
            time.sleep(0.5)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--stage", type=int, choices=(1, 2), default=1)
    run(parser.parse_args().stage)
