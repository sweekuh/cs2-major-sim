"""Singapore Major IOC executor. Defaults to a signed-account preview; --execute opts in."""

import argparse
import gzip
import hashlib
import json
import sqlite3
import sys
import time
import uuid
from datetime import datetime, timedelta
from decimal import ROUND_CEILING
from pathlib import Path

import httpx
from dotenv import dotenv_values

from .live import EVENTS, fixtures
from .model import D, HERE, ROOT, name, order_cost
from .paper import belongs, get, now, playoff_schedule, roster_check, scheduled_time

HOST = "https://external-api.kalshi.com"
BASE = HOST + "/trade-api/v2"
PREFIX = "/trade-api/v2/portfolio/"
STATE = Path.home() / ".local/state/cs2-major-sim/singapore-2026"
CAP, TEAM_CAP = 5000, 250  # starting bankroll and cumulative linked-team limit, cents
FINAL_CAP, FINAL_TARGET = 5000, 2000  # fee-inclusive cents, no recycling inside the final
FINAL_TEAMS = ("FURIA", "Natus Vincere")
FINAL_RISK = "fixture-pgl-playoff-final"
FINAL_STEM = "26DEC130500FURIANAVI"
FINAL_WINNERS = {f"KXCS2GAME-{FINAL_STEM}-{s}" for s in ("FURIA", "NAVI")}
FINAL_MAPS = {f"KXCS2MAP-{FINAL_STEM}-{n}-{s}" for n in (1, 2, 3) for s in ("FURIA", "NAVI")}
FINAL_TITLES = {f"KXCS2-PGLSG26-{s}" for s in ("FURIA", "NAVI")}
FINAL_CONTRACTS = FINAL_WINNERS | FINAL_MAPS | FINAL_TITLES
START = int(datetime.fromisoformat("2026-11-01T00:00:00+00:00").timestamp())
ESPORTSWIN = ("ESPORTSWIN", "0df62a3cbef04654af23db648e43e500440968423cdd20e06f447a72f4f824b0")
PDF = {
    "KXCS2QUALIFIERS": ("ESPORTSMILESTONES", "b2ec79a21760b14a717c89069a58a2f1c73fd84d5173783d5d6dc761e8429366"),
    "KXCS2": ("ESPORTSFUTURE", "d59473d21d70e271ac3fa64eed5f3577a3209de770ea4be8fb3ebfd2c86c4f82"),
    "KXCS2GAME": ESPORTSWIN,
    "KXCS2MAP": ESPORTSWIN,
}


def shared_client():
    shared = ROOT.parent / "sports-sim"
    sys.path.insert(0, str(shared))
    from odds.kalshi_trade import KalshiTradeClient

    conf = dotenv_values(shared / ".env", interpolate=False)
    env = {k: conf[k] for k in ("KALSHI_API_KEY_ID", "KALSHI_PRIVATE_KEY_PATH")}
    env["KALSHI_PRIVATE_KEY_PATH"] = str(shared / env["KALSHI_PRIVATE_KEY_PATH"])
    client = KalshiTradeClient.from_env(env, base_url=HOST, timeout=10)
    if not client.authenticated:
        raise RuntimeError("Singapore trading credential unavailable")
    return client


def initialize(db):
    db.row_factory = sqlite3.Row
    db.execute("""CREATE TABLE IF NOT EXISTS orders(
        cid TEXT PRIMARY KEY, at TEXT NOT NULL, ticker TEXT NOT NULL, side TEXT NOT NULL,
        risk TEXT NOT NULL, teams TEXT NOT NULL, qty INTEGER NOT NULL, limit_c INTEGER NOT NULL,
        reserved INTEGER NOT NULL, state TEXT NOT NULL, debit_c INTEGER NOT NULL DEFAULT 0,
        evidence TEXT NOT NULL, order_id TEXT, receipt TEXT)""")
    db.execute("""CREATE TABLE IF NOT EXISTS settlements(
        ticker TEXT PRIMARY KEY, result TEXT NOT NULL, revenue_c INTEGER NOT NULL,
        receipt TEXT NOT NULL)""")


def budget(db):
    spent, reserved, payouts = db.execute("""SELECT coalesce(sum(debit_c),0),
        coalesce(sum(CASE WHEN state='pending' THEN reserved ELSE 0 END),0),
        (SELECT coalesce(sum(revenue_c),0) FROM settlements) FROM orders""").fetchone()
    return dict(base_c=CAP, spent_c=spent, reserved_c=reserved, payouts_c=payouts,
                available_c=max(0, CAP + payouts - spent - reserved))


def final_exposure(db, *, new_only=False):
    """Count both title sides and every final fill exactly once, even after settlement."""
    return sum(
        row["reserved"] if row["state"] == "pending" else row["debit_c"]
        for row in db.execute("SELECT risk,ticker,state,reserved,debit_c FROM orders")
        if (row["risk"] == FINAL_RISK or row["ticker"] in FINAL_CONTRACTS)
        and not (new_only and row["ticker"] in FINAL_TITLES)
    )


def final_target_left(db):
    return max(0, FINAL_TARGET - final_exposure(db, new_only=True))


def final_contract(risk, teams, ticker):
    return (risk == FINAL_RISK and sorted(teams) == list(FINAL_TEAMS)
            and ticker in FINAL_WINNERS | FINAL_MAPS)


def allowance(db, risk, teams, ticker=None, decider=None):
    linked = {t: 0 for t in teams}
    for row in db.execute("SELECT * FROM orders"):
        if row["state"] == "pending":
            return 0
        spent = row["debit_c"]
        # One match winner and at most one map winner. Mirrors of either
        # contract and any later break for the same winner share that slot.
        separate = final_contract(risk, teams, ticker) and (
            (ticker in FINAL_MAPS and row["ticker"] in FINAL_WINNERS)
            or (ticker in FINAL_WINNERS and row["ticker"] in FINAL_MAPS)
        )
        if spent and not separate and (risk == row["risk"] or ticker == row["ticker"]):
            return 0
        if (spent and decider and row["ticker"].rpartition("-")[0] == EVENTS[decider]
                and json.loads(row["evidence"])["team"] in teams):
            return 0
        for team in set(json.loads(row["teams"])) & set(teams):
            linked[team] += spent
    available = budget(db)["available_c"]
    if risk == FINAL_RISK or ticker in FINAL_CONTRACTS:
        available = min(available, FINAL_CAP - final_exposure(db))
    if final_contract(risk, teams, ticker) or (
            ticker is None and risk == FINAL_RISK and sorted(teams) == list(FINAL_TEAMS)):
        return max(0, available)
    return max(0, min(available, TEAM_CAP - max(linked.values())))


def reserve(db, candidate, plan, *, deadline=None):
    with db:
        db.execute("BEGIN IMMEDIATE")
        available = allowance(db, candidate["risk"], candidate["teams"], candidate["ticker"], candidate.get("decider"))
        if candidate["ticker"] in FINAL_MAPS | FINAL_WINNERS:
            if not final_contract(candidate["risk"], candidate["teams"], candidate["ticker"]):
                return None
            available = min(available, FINAL_TARGET)
            qty, limit = plan["count"], plan["limit_c"]
            if (type(qty) is not int or qty < 1 or type(limit) is not int or not 1 <= limit <= 99
                    or money_c(order_cost([(D(limit)/100, D(qty))], D(1))[1]) != plan["max_c"]):
                return None
            if not positive_after_fees(candidate["floor"], plan):
                if not (candidate.get("main_allowed") and plan["max_c"] <= final_target_left(db)
                        and positive_after_fees(candidate["fair"], plan)):
                    return None
        if (plan["max_c"] > available or (STATE / "PAUSED").exists()
                or (deadline is not None and time.monotonic() >= deadline)):
            return None
        cid = "sg26-" + str(uuid.uuid4())
        db.execute("""INSERT INTO orders
            (cid,at,ticker,side,risk,teams,qty,limit_c,reserved,state,evidence)
            VALUES(?,?,?,?,?,?,?,?,?,'pending',?)""",
            (cid, now().isoformat(), candidate["ticker"], candidate["side"], candidate["risk"],
             json.dumps(candidate["teams"]), plan["count"], plan["limit_c"], plan["max_c"],
             json.dumps({**candidate, **plan})))
        return cid


def paged(venue, resource, **params):
    data, complete = venue._paged_status(PREFIX + resource, resource, params=params)
    if not complete:
        raise RuntimeError(f"Unable to verify all venue {resource}")
    return data


def money_c(value):
    return int((value * 100).to_integral_value(rounding=ROUND_CEILING))


def reconcile_settlements(db, venue):
    """Credit each signed binary payout once, only for positions owned by this ledger."""
    settlements = paged(venue, "settlements", min_ts=START)
    with db:
        db.execute("BEGIN IMMEDIATE")
        held = {}
        for r in db.execute("SELECT ticker,side,receipt FROM orders WHERE state='confirmed' AND debit_c>0"):
            position = held.setdefault(r["ticker"], {"yes": D(0), "no": D(0)})
            position[r["side"]] += D(json.loads(r["receipt"])["count"])
        previous = {r["ticker"]: (r["result"], r["revenue_c"]) for r in db.execute("SELECT * FROM settlements")}
        seen = set()
        for s in settlements:
            ticker = s["ticker"]
            if ticker not in held:
                continue
            result, revenue = s["market_result"], s["revenue"]
            qty = held[ticker]
            if (ticker in seen or result not in ("yes", "no") or type(revenue) is not int
                    or s["value"] != (100 if result == "yes" else 0)
                    or any(D(s[side + "_count_fp"]) != qty[side] for side in ("yes", "no"))
                    or revenue != qty[result] * 100
                    or (ticker in previous and previous[ticker] != (result, revenue))):
                raise RuntimeError(f"Review Kalshi settlement for {ticker} before trading")
            seen.add(ticker)
            if ticker not in previous:
                db.execute("INSERT INTO settlements VALUES(?,?,?,?)",
                           (ticker, result, revenue, json.dumps(s)))
        if previous.keys() - seen:
            raise RuntimeError("Previously verified tournament settlement missing from Kalshi")


def confirm(db, venue, row, order):
    if (order["client_order_id"] != row["cid"] or order["ticker"] != row["ticker"]
            or order["outcome_side"] != row["side"] or D(order["initial_count_fp"]) != row["qty"]
            or D(order[row["side"] + "_price_dollars"]) != D(row["limit_c"]) / 100):
        raise RuntimeError("Exchange order differs from the reserved instruction")
    if order["status"] not in ("executed", "canceled") or D(order["remaining_count_fp"]) != 0:
        raise RuntimeError("Waiting for a terminal exchange order")
    fills = paged(venue, "fills", order_id=order["order_id"], ticker=row["ticker"])
    qty = gross = fees = D(0)
    ids = set()
    for f in fills:
        price, count, fee = D(f[row["side"] + "_price_dollars"]), D(f["count_fp"]), D(f["fee_cost"])
        if (f["order_id"] != order["order_id"] or f["ticker"] != row["ticker"]
                or f["outcome_side"] != row["side"] or f["fill_id"] in ids or fee < 0
                or not 0 < price <= D(row["limit_c"]) / 100 or count <= 0):
            raise RuntimeError("Unexpected fill on Singapore order")
        ids.add(f["fill_id"])
        qty, gross, fees = qty + count, gross + price * count, fees + fee
    debit = money_c(gross + fees)
    if (qty != D(order["fill_count_fp"]) or not 0 <= qty <= row["qty"]
            or debit > row["reserved"]):
        raise RuntimeError("Exchange fills and local reservation need reconciliation")
    receipt = dict(order_id=order["order_id"], ticker=row["ticker"], side=row["side"], count=str(qty),
                   gross_usd=str(gross), fees_usd=str(fees), debit_c=debit, status=order["status"],
                   fill_ids=sorted(ids), at=order["last_update_time"])
    with db:
        db.execute("UPDATE orders SET state='confirmed', debit_c=?,order_id=?,receipt=? WHERE cid=?",
                   (debit, order["order_id"], json.dumps(receipt), row["cid"]))
    return receipt


def reconcile(db, venue):
    history = paged(venue, "orders", min_ts=START)
    own = {r["cid"] for r in db.execute("SELECT cid FROM orders")}
    for o in history:
        identity = o["client_order_id"] or ""
        if identity.startswith("sg26-") and identity not in own:
            raise RuntimeError("Exchange has Singapore orders missing from the local ledger")
        if identity in own or (o["status"] != "resting" and D(o["fill_count_fp"]) == 0):
            continue
        event = o["ticker"].rpartition("-")[0]
        singapore = event in EVENTS.values()
        if event.startswith(("KXCS2GAME-26", "KXCS2MAP-26")) and any(m in event for m in ("NOV", "DEC")):
            market = venue.get_market(o["ticker"])
            if not market or not market.get("rules_primary"):
                raise RuntimeError("Unable to attribute existing CS2 exposure")
            singapore = "PGL Major Singapore 2026" in market["rules_primary"]
        if singapore:
            raise RuntimeError("Unaccounted Singapore exposure on the exchange")
    for r in db.execute("SELECT * FROM orders WHERE state='pending'").fetchall():
        found = [o for o in history if o["client_order_id"] == r["cid"]]
        if len(found) != 1:
            raise RuntimeError(f"Unconfirmed submission {r['cid']}. Budget reserved; no retry.")
        print(json.dumps(confirm(db, venue, r, found[0])))
    reconcile_settlements(db, venue)
    return history


def recent(at):
    age = now() - datetime.fromisoformat(at)
    return timedelta(0) <= age <= timedelta(minutes=5)


def signals(*, final_maps=False):
    with sqlite3.connect(f"file:{(HERE / 'live.sqlite3').as_posix()}?mode=ro", uri=True) as db:
        at, blob, state = db.execute("""SELECT m.at,m.snapshot,f.state FROM markets m
            JOIN forecasts f ON f.id=m.forecast ORDER BY m.at DESC LIMIT 1""").fetchone()
    snap = json.loads(gzip.decompress(blob))
    if not recent(at):
        raise ValueError("Refresh the live simulation scan before execution")
    if not snap["roster_reviewed"] or (final_maps and snap["exchange_open"] is not True):
        return [], None
    found = []
    for b in snap["books"]:
        p, low, high = b["fair"]
        if not 0 < p < 1:
            continue
        for s in b["sides"]:
            if s["candidate"]:
                yes = s["side"] == "yes"
                found.append(dict(ticker=b["ticker"], side=s["side"], team=b["team"], teams=[b["team"]],
                                  outcome=b["outcome"], risk=b["ticker"], fair=p if yes else 1-p,
                                  floor=low if yes else 1-high, rank=s["low_net_c"]))
    state = json.loads(state)
    paper_path = HERE / "paper.sqlite3"
    paper_scan = None
    if paper_path.exists():
        with sqlite3.connect(f"file:{paper_path.as_posix()}?mode=ro", uri=True) as db:
            paper_scan = db.execute("SELECT at,payload FROM scans ORDER BY at DESC LIMIT 1").fetchone()
    if paper_scan is None or not recent(paper_scan[0]):
        if final_maps:
            return [], None
        print("Skipping pre-match orders until the match scan is refreshed.", file=sys.stderr)
        return sorted(found, key=lambda s: -s["rank"]), state
    paper = json.loads(gzip.decompress(paper_scan[1]))
    if paper["roster_changed"] or paper["roster_hash"] != state["roster"]:
        return [], None
    if final_maps:
        if paper.get("exchange_open") is not True:
            return [], None
        return [], {**state, "final_pregame": any(
            row.get("playoff_id") == "pgl-playoff-final" and row["usable_close"]
            and row["status"] == "upcoming" and not any(row["score"])
            for row in paper["rows"].values()
        )}
    for mid, r in paper["rows"].items():
        if not r["usable_close"]:
            continue
        for o in r["options"]:
            risk = "fixture-" + r.get("playoff_id", mid)
            main = (o["ticker"] in FINAL_WINNERS and r.get("pgl_playoff") and r["bo"] == 5
                    and final_contract(risk, r["teams"], o["ticker"])
                    and r["status"] == "upcoming" and not any(r["score"])
                    and paper.get("exchange_open") is True and snap.get("exchange_open") is True)
            edge = o["net_c"] if main else o["conservative_net_c"]
            if o["liquid_mid_c"] is None or edge <= 0:
                continue
            t = o["team"]
            found.append(dict(ticker=o["ticker"], side=o["side"], team=t, teams=r["teams"],
                              outcome="match", risk=risk, fair=r["fair"][t]["p"],
                              floor=r["fair"][t]["low"], rank=edge, bo=r["bo"], main_allowed=bool(main),
                              start=r["start"], pgl_playoff=r.get("pgl_playoff", False)))
    return sorted(found, key=lambda s: (-s["rank"], s["side"] != "yes")), state


def current_fixture(client, c, state, market):
    stages, live = fixtures(client)
    if (json.loads(json.dumps(stages)) != state["stages"] or roster_check(client) != (state["roster"], False)
            or live.intersection(c["teams"])):
        return False
    # Allow for PGL starting a stream a little before the scheduled minute.
    cutoff = now() + timedelta(minutes=2)
    games = [g for stage in stages for g in stage if not g.winner and {g.a, g.b}.intersection(c["teams"])]
    if any(datetime.fromisoformat(g.start) <= cutoff for g in games):
        return False
    if c["outcome"] != "match":
        return market["event_ticker"] == EVENTS[c["outcome"]] and name(market["yes_sub_title"]) == c["team"]
    market_start = scheduled_time(market)
    if c.get("pgl_playoff"):
        official = playoff_schedule(client).get(c["risk"].removeprefix("fixture-"))
        return (official is not None and official["status"] == "upcoming"
                and not any(official["score"]) and official["teams"] == c["teams"]
                and official["bo"] == c["bo"] and official["start"] == c["start"]
                and market_start is not None and market_start > cutoff and belongs(market, official))
    return (market_start is not None and market_start > cutoff and belongs(market, c)
            and any({g.a, g.b} == set(c["teams"]) and g.bo == c["bo"] and not (g.left or g.right)
                    and abs(datetime.fromisoformat(g.start) - datetime.fromisoformat(c["start"]))
                    < timedelta(minutes=90)
                    and abs(datetime.fromisoformat(g.start) - market_start) <= timedelta(minutes=90)
                    for g in games))


def choose_plan(book, c, available, *, max_count=5):
    opp, own = ("no_dollars", "yes_dollars") if c["side"] == "yes" else ("yes_dollars", "no_dollars")
    bids = sorted(((D(p), D(q)) for p, q in book[opp]), reverse=True)
    same = [(D(p), D(q)) for p, q in book[own]]
    if not bids or not same or not 0 <= 1 - bids[0][0] - max(p for p, _ in same) <= D(".05"):
        return None
    ask = 1 - bids[0][0]
    limit = money_c(ask)
    if limit < 1 or limit > 99:
        return None
    depth = sum(q for p, q in bids if 1 - p <= D(limit)/100)
    for qty in range(min(5, max_count, int(depth)), 0, -1):
        cost = order_cost([(D(limit)/100, D(qty))], D(1))[1]
        if money_c(cost) <= available and D(str(c["floor"])) * qty > cost:
            return dict(count=qty, limit_c=limit, max_c=money_c(cost))
    return None


def positive_after_fees(probability, plan):
    return D(str(probability)) * plan["count"] * 100 > plan["max_c"]


def final_plan(book, side, probability, available):
    """Size one IOC at real depth. Charge every contract the limit plus taker fees."""
    if side not in ("yes", "no"):
        return None
    cap = min(available, FINAL_TARGET)
    opposite = "no" if side == "yes" else "yes"
    bids = sorted(((D(p), D(q)) for p, q in book[opposite + "_dollars"]), reverse=True)
    own = [(D(p), D(q)) for p, q in book[side + "_dollars"]]
    if (not bids or not own or cap <= 0
            or any(not 0 < p < 1 or q <= 0 for p, q in bids + own)):
        return None
    best_bid = max(p for p, _ in own)
    if 1 - bids[0][0] < best_bid:
        return None
    depth, best = D(0), None
    for bid, size in bids:
        limit = money_c(1 - bid)
        price = D(limit)/100
        if price - best_bid > D(".05") or price >= D(str(probability)) or limit > 99:
            break
        depth += size
        # The full allocation may need more than one book level. Never widen a
        # limit once all affordable contracts fit at a better price.
        qty = min(int(depth), cap // limit)
        if best and qty <= best["count"]:
            continue
        while qty > 0:
            maximum = money_c(order_cost([(price, D(qty))], D(1))[1])
            if maximum <= cap and D(str(probability)) * qty * 100 > maximum:
                if not best or qty > best["count"]:
                    best = dict(count=qty, limit_c=limit, max_c=maximum)
                break
            qty -= 1
    return best


def final_entry(db, book, c, available):
    """The model-only exception is cumulative across both winners and never resets."""
    strict = final_plan(book, c["side"], c["floor"], available)
    main = None
    if c.get("main_allowed"):
        main = final_plan(book, c["side"], c["fair"], min(available, final_target_left(db)))
    def expected(plan):
        return D(str(c["fair"])) * plan["count"] * 100 - plan["max_c"]
    plan = max((p for p in (strict, main) if p), key=expected, default=None)
    if plan:
        plan["pricing_rule"] = "stress" if positive_after_fees(c["floor"], plan) else "main"
    return plan


def wait_order(venue, oid, ready):
    for delay in (0, .2, .5, 1, 2, 3, 4):
        time.sleep(delay)
        try:
            order = venue._request("GET", PREFIX + "orders/" + oid, signed=True)["order"]
        except httpx.HTTPStatusError as exc:
            if exc.response.status_code == 404:
                continue
            raise
        if ready(order):
            return order
    raise RuntimeError(f"Waiting for Kalshi to publish order state for {oid}")


def verify_amend(venue, row, expiry):
    """Change only the expiry of our just-created probe and verify it before cancellation."""
    oid, tick = row["order_id"], row["ticker"]
    path = PREFIX + "events/orders/" + oid
    order = wait_order(venue, oid, lambda o: True)
    if order["client_order_id"] != row["cid"] or order["ticker"] != tick:
        raise RuntimeError("Unexpected lifecycle probe identity")
    if order["status"] != "resting":
        return False
    try:
        new_expiry = expiry - 15
        body = venue.build_order(ticker=tick, side=row["side"], count=row["qty"],
                                 limit_price_cents=row["limit_c"], client_order_id=row["cid"])
        payload = {k: body[k] for k in ("ticker", "side", "price", "count", "client_order_id")}
        payload["expiration_time"] = new_expiry
        reply = venue._post_signed(path + "/amend", payload)
        amended = wait_order(venue, oid, lambda o: o["status"] != "resting" or
                             int(datetime.fromisoformat(o["expiration_time"]).timestamp()) == new_expiry)
        if (reply["order_id"] != oid or amended["order_id"] != oid
                or amended["status"] != "resting"
                or int(datetime.fromisoformat(amended["expiration_time"]).timestamp()) != new_expiry):
            raise RuntimeError("Amended expiry unverified")
        print(json.dumps(dict(amended_order_id=oid, original_expiry=expiry, verified_expiry=new_expiry)))
        return True
    finally:
        venue._request("DELETE", path, params={"market_ticker": tick}, signed=True)


def trade(db, public, venue, execute, probe=False, *, map_event=None, record_quote=None, only_risk=None,
          veto_window=None):
    from odds.kalshi_trade import SettlementRefused, singapore_settlement

    orders = reconcile(db, venue)
    if (STATE / "PAUSED").exists():
        print("Trading paused")
        return
    final_map = veto_window is not None
    map_flags = {"final_map": True} if final_map else {}
    if final_map:
        from . import final_veto

        if probe or map_event is not None:
            raise ValueError("A final veto cannot be combined with a probe or a break")
        candidates, state = final_veto.candidates(public, veto_window)
    elif map_event is None:
        candidates, state = signals()
    else:
        from .inplay import candidates as map_candidates, confirm_break

        if probe:
            raise ValueError("Order lifecycle probes are unavailable during play")
        candidates, state = map_candidates(public, map_event)
    for c in candidates:
        if only_risk is not None and c["risk"] != only_risk:
            continue
        tick = c["ticker"]
        sized_final = final_contract(c["risk"], c["teams"], tick)
        if tick in FINAL_MAPS | FINAL_WINNERS and (
            not sized_final or (tick in FINAL_MAPS) != final_map or probe
        ):
            continue
        available = allowance(db, c["risk"], c["teams"], tick, c.get("decider"))
        if not available:
            continue
        market = venue.get_market(tick) or {}
        if not singapore_settlement(tick, market, **map_flags):
            continue
        event = market["event_ticker"]
        if any(o["ticker"].rpartition("-")[0] == event and (o["ticker"] == tick or c["outcome"] in ("match", "map"))
               and (o["status"] == "resting" or D(o["fill_count_fp"]) > 0) for o in orders):
            continue
        series = tick.partition("-")[0]
        terms, digest = PDF[series]
        info = get(public, BASE + "/series/" + series)["series"]
        url = f"https://assets.kalshi.com/contract_terms/{terms}.pdf"
        if (info["contract_terms_url"] != url or info["fee_type"] not in ("quadratic", "quadratic_with_maker_fees")
                or D(str(info["fee_multiplier"])) != 1 or hashlib.sha256(public.get(url).content).hexdigest() != digest):
            raise ValueError("Review changed series terms or fees")
        if final_map:
            if (info["product_metadata"]["scope"] != "Map Winner"
                    or not final_veto.aligned(c, market, veto_window)):
                continue
        elif map_event is None and not current_fixture(public, c, state, market):
            continue
        if map_event is not None and c["outcome"] != "match" and (
            event != EVENTS[c["outcome"]] or name(market["yes_sub_title"]) != c["team"]
        ):
            continue
        if c["outcome"] == "match" and ((name(market["yes_sub_title"]) == c["team"]) != (c["side"] == "yes")):
            raise ValueError("Directional match selection disagrees with Kalshi outcome")
        from . import flyquest_veto
        focus = c["risk"] == flyquest_veto.RISK
        veto_evidence = None
        if focus:
            veto_evidence = flyquest_veto.guard(public, c, map_event)
            if not veto_evidence:
                continue
            c = {**c, "floor": veto_evidence["floor"], "veto": veto_evidence}
        sampled = time.monotonic()
        if final_map:
            book_data, stamp = flyquest_veto.fresh(public, BASE + f"/markets/{tick}/orderbook")
            if stamp.timestamp() < veto_window["published"]:
                continue
            book = book_data["orderbook_fp"]
            c = {**c, "book_at": stamp.isoformat()}
        elif (focus or sized_final) and map_event is None:
            book_data, _ = flyquest_veto.fresh(public, BASE + f"/markets/{tick}/orderbook")
            book = book_data["orderbook_fp"]
        elif map_event is None:
            book = get(public, BASE + f"/markets/{tick}/orderbook")["orderbook_fp"]
        else:
            from email.utils import parsedate_to_datetime
            response = public.get(BASE + f"/markets/{tick}/orderbook", headers={"Cache-Control":"no-cache"})
            response.raise_for_status()
            book_at = parsedate_to_datetime(response.headers["date"])
            if (book_at < datetime.fromisoformat(map_event["published"])
                    or abs((now() - book_at).total_seconds()) > 8):
                continue
            book = response.json()["orderbook_fp"]
        quoted_at = now().isoformat()
        plan = (final_entry(db, book, c, available) if sized_final
                else choose_plan(book, c, available))
        if map_event is not None and record_quote is not None:
            record_quote(c, {
                "kalshi_book": book, "kalshi_response_at": book_at.isoformat(), "quoted_at": quoted_at,
                "fair": c["fair"], "floor": c["floor"], "available_c": available, "plan": plan,
                "fair_kind": c["fair_kind"], "stage_record": c["stage_record"],
                "series_winner": c["series_winner"], "outcome": c["outcome"],
            })
        if not plan:
            continue
        plan.update(quoted_at=quoted_at)
        status = get(public, BASE + "/exchange/status")
        if not (status["exchange_active"] and status["trading_active"]):
            raise RuntimeError("Exchange trading paused")
        balance = venue.get_balance()
        if balance is None or D(str(balance))*100 < plan["max_c"]:
            raise RuntimeError("Insufficient verified available cash for the qualifying order")
        if map_event is not None and (roster_check(public)[1] or confirm_break(public, map_event) != state):
            continue
        if c.get("pgl_playoff") and not current_fixture(public, c, state, market):
            continue
        if final_map and not final_veto.recheck(public, c, veto_window, state):
            continue
        if focus and (flyquest_veto.guard(public, c, map_event) != veto_evidence
                      or (map_event is None and scheduled_time(market) <= now()+timedelta(minutes=2))):
            continue
        if not execute:
            print(json.dumps({"preview": {**c, **plan}}))
            return
        deadline = sampled + 12
        if final_map:
            deadline = min(deadline, time.monotonic() + final_veto.expires(veto_window, c["number"]) - time.time())
        if map_event is not None:
            expiry_at = min(map_event["observed"], datetime.fromisoformat(map_event["published"]).timestamp()) + 90
            deadline = min(deadline, time.monotonic() + expiry_at - time.time())
        if time.monotonic() >= deadline:
            continue
        expiry = None
        if probe:
            if plan["limit_c"] < 3:
                continue
            price = plan["limit_c"] - 2
            plan.update(count=1, limit_c=price, max_c=money_c(order_cost([(D(price)/100, D(1))], D(1))[1]),
                        lifecycle_probe=True)
            expiry = int(time.time()) + 55
        cid = reserve(db, c, plan, deadline=deadline)
        if not cid:
            continue
        try:
            reply = venue.place_order(ticker=tick, side=c["side"], count=plan["count"],
                                      limit_price_cents=plan["limit_c"], client_order_id=cid,
                                      dry_run=False, singapore_major=True, probe_expiry=expiry,
                                      **({"final_map": final_map, "submit_before": deadline,
                                          "final_max_c": plan["max_c"]} if sized_final else {}))
        except SettlementRefused:
            with db:
                db.execute("UPDATE orders SET state='refused' WHERE cid=?", (cid,))
            raise
        except httpx.HTTPStatusError as exc:
            # A documented explicit rejection excluded from ambiguous transport failures.
            code = exc.response.json().get("error", {}).get("code")
            if exc.response.status_code in (400, 401, 403, 422) and code:
                with db:
                    db.execute("UPDATE orders SET state='rejected',receipt=? WHERE cid=?", (code, cid))
            raise RuntimeError(f"Kalshi returned HTTP {exc.response.status_code}, code {code}, client order {cid}") from None
        with db:
            db.execute("UPDATE orders SET order_id=? WHERE cid=?", (reply["order_id"], cid))
        row = db.execute("SELECT * FROM orders WHERE cid=?", (cid,)).fetchone()
        if probe:
            verify_amend(venue, row, expiry)
        order = wait_order(venue, reply["order_id"], lambda o: o["status"] in ("executed", "canceled"))
        receipt = confirm(db, venue, row, order)
        print(json.dumps(receipt))
        return receipt
    print("No qualifying new position")


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--execute", action="store_true")
    ap.add_argument("--status", action="store_true")
    ap.add_argument("--verify-amend", action="store_true", help="One expiring contract, amend expiry and cancel")
    args = ap.parse_args()
    venue = shared_client()
    STATE.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(STATE / "orders.sqlite3", timeout=20) as db, httpx.Client(timeout=12) as public:
        initialize(db)
        if args.status:
            reconcile(db, venue)
        else:
            trade(db, public, venue, args.execute, args.verify_amend)
        print(json.dumps(budget(db)))


if __name__ == "__main__":
    main()
