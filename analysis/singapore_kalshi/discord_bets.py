"""Post Singapore bet watches and confirmed fills to the existing research webhook."""

import argparse
import hashlib
import json
import sqlite3
import sys
from datetime import UTC, datetime
from decimal import Decimal

import httpx

from . import discord_hooks
from .trade import STATE


def fill_notices(orders):
    for ticker, side, raw, evidence in orders.execute(
        "SELECT ticker, side, receipt, evidence FROM orders "
        "WHERE state='confirmed' AND debit_c>0 ORDER BY at"
    ):
        receipt = json.loads(raw)
        qty = Decimal(receipt["count"])
        if qty <= 0 or not receipt["fill_ids"]:
            continue
        if (receipt["ticker"], receipt["side"]) != (ticker, side):
            raise ValueError("Fill receipt differs from the ledger")
        bet = json.loads(evidence)
        if bet["outcome"] == "match":
            subject = f"{' vs '.join(bet['teams'])} · backing {bet['team']}"
        elif bet["outcome"] == "map":
            subject = (f"{' vs '.join(bet['teams'])} · Map {bet['number']} "
                       f"({bet['arena']}) · backing {bet['team']}")
        else:
            outcomes = {"stage2": "reach Stage 2", "stage3": "reach Stage 3",
                        "playoffs": "reach playoffs", "champion": "win the Major"}
            subject = f"{bet['team']} to {outcomes[bet['outcome']]}"
        gross, fees = Decimal(receipt["gross_usd"]), Decimal(receipt["fees_usd"])
        at = datetime.fromisoformat(receipt["at"]).astimezone(UTC)
        basis = ""
        if bet["outcome"] != "match" and bet.get("stage_record"):
            wins, losses = bet["stage_record"]
            basis = (f"Both teams entered {wins}–{losses}. A {bet['series_winner']} series win "
                     f"pays this side. The model's lower bound after the map was {bet['floor']:.1%}.\n")
        yield "fill/" + receipt["order_id"], (
            f"**REAL FILL · PGL Singapore Major**\n{subject} · {side.upper()}\n"
            f"{qty.normalize():f} contracts at {100 * gross / qty:.2f}¢ average. "
            f"Fees ${fees.normalize():f}. Total cost ${(gross + fees).normalize():f}.\n"
            f"{basis}{at:%Y-%m-%d %H:%M:%S} UTC · `{ticker}`"
        )


def enqueue(db, key, body):
    # Only the digest appears in the public Discord footer.
    eid = hashlib.sha256(("singapore-bets/" + key).encode()).hexdigest()
    with db:
        db.execute("INSERT OR IGNORE INTO bet_notices VALUES(?,?)", (eid, body))


def publish(db, orders, notice, send):
    db.row_factory = sqlite3.Row
    db.execute("CREATE TABLE IF NOT EXISTS bet_notices(id TEXT PRIMARY KEY, body TEXT NOT NULL)")
    for key, body in fill_notices(orders):
        enqueue(db, key, body)
    if notice:
        kind, key, body = (notice[k].strip() for k in ("kind", "key", "body"))
        if kind not in ("WATCH", "PAPER") or not key or not 0 < len(body) <= 3900:
            raise ValueError("Expected a WATCH or PAPER notice with a key and message")
        enqueue(db, kind + "/" + key, f"**{kind} · PGL Singapore Major**\n{body}")
    rows = db.execute(
        "SELECT b.* FROM bet_notices b LEFT JOIN discord_attempts d ON b.id=d.id "
        "WHERE d.receipt IS NULL ORDER BY b.rowid"
    ).fetchall()
    for row in rows:
        receipt = send(row["id"], row["body"])
        if not receipt:
            raise RuntimeError("Discord acknowledgement pending; notice remains queued")
        print("Discord acknowledged", receipt)
    return len(rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--notice", action="store_true", help="Read kind, key and body as JSON on stdin")
    args = parser.parse_args()
    notice = json.load(sys.stdin.buffer) if args.notice else None
    with sqlite3.connect(STATE / "events.sqlite3", timeout=20) as db, sqlite3.connect(
        (STATE / "orders.sqlite3").as_uri() + "?mode=ro", uri=True
    ) as orders, httpx.Client(timeout=10) as client:
        config = hook = None

        def send(eid, body):
            nonlocal config, hook
            if hook is None:
                config = discord_hooks.settings()
                hook = discord_hooks.incoming(client, config)
            return discord_hooks.deliver(db, client, config, hook, eid, body)

        print("Bet notices delivered:", publish(db, orders, notice, send))


if __name__ == "__main__":
    main()
