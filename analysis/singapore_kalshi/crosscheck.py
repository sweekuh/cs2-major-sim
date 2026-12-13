"""Match an independently quoted outcome and price the entire corroborating bid."""

import hashlib
import json
import re
import time
from datetime import datetime
from email.utils import parsedate_to_datetime

from .model import D, name
from .paper import get, now, scheduled_time

GAMMA = "https://gamma-api.polymarket.com"
CLOB = "https://clob.polymarket.com"
FUTURES = {
    "stage2": ("qualify-to-stage-2", "qualify to Stage 2 at", "f79ff8679cb97ff76eefe88dcc67396a1543dd9876cb9f8fa33d92ed43fb7a7b"),
    "stage3": ("qualify-to-stage-3", "qualify to Stage 3 at", "a28bae23e9b320fa0ab5baf9114f96de68f7a7d5fbb8ed3c9bced2a612d91093"),
    "playoffs": ("qualify-to-playoffs", "qualify to the Playoffs at", "f020d664bb54e3af5de4a18c2decce3975a8e44c4ebaec671741ee74a523f163"),
    "champion": ("winner-1793811600000", "Win the", "da29d96ccccd91685879115e10bb340f67df70af1a3db1bd1c0529bda3121c4c"),
}


def counterpart(client, candidate, market):
    outcome = candidate["outcome"]
    matches = []
    if outcome in FUTURES:
        suffix, clause, digest = FUTURES[outcome]
        slug = "pgl-major-singapore-2026-" + suffix
        for event in get(client, GAMMA + "/events", slug=slug):
            if event["slug"] != slug:
                continue
            for m in event["markets"]:
                subject = re.fullmatch(rf"Will (.+?) {clause} PGL Major Singapore 2026\?", m["question"], re.I)
                if subject and name(subject[1]).casefold() == candidate["team"].casefold():
                    if hashlib.sha256(m["description"].encode()).hexdigest() != digest:
                        raise ValueError("Independent settlement wording changed")
                    matches.append((m, candidate["side"].title()))
    else:
        teams = re.search(r": (.+?) vs\. (.+?) CS2 match", market["rules_primary"]).groups()
        events = get(client, GAMMA + "/public-search", q=" ".join(teams), limit_per_type=30)
        for event in events.get("events", []):
            for m in event["markets"]:
                if m.get("sportsMarketType") != "moneyline" or "PGL Major Singapore" not in m["question"]:
                    continue
                labels = json.loads(m["outcomes"])
                if len(labels) != 2 or {name(t) for t in labels} != set(candidate["teams"]):
                    continue
                if datetime.fromisoformat(m["gameStartTime"]) != scheduled_time(market):
                    continue
                if f"(BO{candidate['bo']})" not in m["question"]:
                    continue
                if not all(f'if {a} win the match against {b}.' in m["description"]
                           for a, b in (labels, labels[::-1])):
                    continue
                if "If the match is canceled (not played at all) or ends in a tie, this market will resolve to 50-50." not in m["description"]:
                    continue
                matches.append((m, next(t for t in labels if name(t) == candidate["team"])))
    if len(matches) != 1:
        return None
    m, outcome_label = matches[0]
    if m.get("closed") or not m.get("active") or not m.get("acceptingOrders") or not m.get("enableOrderBook"):
        return None
    labels = json.loads(m["outcomes"])
    token = json.loads(m["clobTokenIds"])[labels.index(outcome_label)]
    fee = m.get("feeSchedule") or {}
    if m.get("feesEnabled") is not False and (not m.get("feesEnabled") or fee.get("exponent") != 1):
        raise ValueError("Unknown independent fee schedule")
    rate = D(str(fee["rate"])) if m["feesEnabled"] else D(0)
    if not 0 <= rate < 1:
        raise ValueError("Invalid independent taker fee")
    response = client.get(CLOB + "/book", params={"token_id": token, "_": time.time_ns()},
                          headers={"Cache-Control": "no-cache"})
    response.raise_for_status()
    book = response.json()
    # Venue snapshot timestamp can denote the last change, including overnight.
    # Require a fresh origin response as well as an exact outcome token.
    if abs((now() - parsedate_to_datetime(response.headers["date"])).total_seconds()) > 20:
        raise ValueError("Stale independent order-book response")
    if book["asset_id"] != token or book["market"] != m["conditionId"]:
        raise ValueError("Independent outcome token mismatch")
    return m["slug"], rate, book


def bid_proceeds(book, rate, count):
    """Net dollars for selling exactly count on the independent book (no hedge is placed)."""
    left, total = D(count), D(0)
    for p, q in sorted(((D(v["price"]), D(v["size"])) for v in book["bids"]), reverse=True):
        if not 0 < p < 1 or q <= 0:
            raise ValueError("Invalid independent depth")
        take = min(q, left)
        total += take * (p - rate * p * (1 - p))
        left -= take
        if left == 0:
            return total
    return None
