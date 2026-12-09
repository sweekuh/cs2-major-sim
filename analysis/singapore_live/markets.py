"""Public market data for Singapore: Polymarket (Gamma + CLOB) and Kalshi. Read-only.

Nothing here places orders or touches an account. Prices are best bid/ask and the cost of
a fixed-size taker order walked through the displayed book, including the venue's taker fee.
"""

from __future__ import annotations

import json
import re
import time
from collections import Counter, defaultdict
from decimal import Decimal
from functools import partial

from analysis.singapore_kalshi.paper import belongs

from .names import canon

GAMMA = "https://gamma-api.polymarket.com"
CLOB = "https://clob.polymarket.com"
KALSHI = "https://api.elections.kalshi.com/trade-api/v2"
SINGAPORE_TAG = 106580
DERIVATIVES = {
    "pgl-major-singapore-2026-teams-to-go-3-0-in-stage-1": "3-0",
    "pgl-major-singapore-2026-teams-to-go-3-1-in-stage-1": "3-1",
    "pgl-major-singapore-2026-teams-to-go-3-2-in-stage-1": "3-2",
    "pgl-major-singapore-2026-teams-to-go-0-3-in-stage-1": "0-3",
    "pgl-major-singapore-2026-qualify-to-stage-2": "qualify",
}
KALSHI_S2 = "KXCS2QUALIFIERS-26PGLSGS2"  # reach Stage 2 (Stage 1 qualification)
KALSHI_S3 = "KXCS2QUALIFIERS-26PGLSGS3"  # reach Stage 3 (Stage 2 qualification)
POLY_SPORTS_FEE = 0.05  # docs.polymarket.com/trading/fees: fee = C x feeRate x p x (1 - p), takers only


def _json(client, method, url, **kw):
    for attempt in range(5):
        r = client.request(method, url, **kw)
        if r.status_code not in (429, 502, 503) or attempt == 4:
            r.raise_for_status()
            return r.json()
        delay = r.headers.get("retry-after", "")
        time.sleep(float(delay) if delay.replace(".", "", 1).isdigit() else 1.5 * 2**attempt)


# ---------------------------------------------------------------- Polymarket
def poly_events(client) -> list[dict]:
    return _json(client, "GET", f"{GAMMA}/events", params={"tag_id": SINGAPORE_TAG, "limit": 200})


def poly_rate(market: dict) -> float:
    schedule = market.get("feeSchedule") or {}
    if not market.get("feesEnabled"):
        return 0.0
    if schedule.get("exponent", 1) != 1 or not schedule.get("takerOnly", True):
        raise ValueError(f"Review the fee schedule for {market.get('slug')}: {schedule}")
    return float(schedule.get("rate", POLY_SPORTS_FEE))


def poly_fee(price: float, shares: float, rate: float = POLY_SPORTS_FEE) -> float:
    return shares * rate * price * (1 - price)


def poly_matches(events: list[dict]) -> dict[tuple[int, frozenset], dict]:
    """Match-winner markets keyed by (stage, {team, team}). Stage 4 is Playoffs."""
    out = {}
    for e in events:
        found = re.search(r"\(BO(\d)\) - PGL Major Singapore (?:Stage (\d)|(Playoffs))\b", e.get("title", ""))
        if not found:
            continue
        bo = int(found[1])
        stage = 4 if found[3] else int(found[2])
        for m in e["markets"]:
            if m.get("sportsMarketType") != "moneyline" or m.get("slug") != e["slug"]:
                continue
            teams = [canon(t, strict=False) for t in json.loads(m["outcomes"])]
            prices = [float(x) for x in json.loads(m["outcomePrices"])] if m.get("outcomePrices") else None
            out[(stage, frozenset(teams))] = {
                "slug": e["slug"], "stage": stage, "bo": bo, "outcomes": teams,
                "tokens": json.loads(m["clobTokenIds"]), "start": m.get("gameStartTime"),
                "closed": bool(m.get("closed")), "accepting": bool(m.get("acceptingOrders")),
                "volume": float(m.get("volumeNum") or 0), "fee_rate": poly_rate(m),
                "delay_s": m.get("secondsDelay"),
                "prices": prices,
                "best_bid": float(m["bestBid"]) if m.get("bestBid") is not None else None,
                "best_ask": float(m["bestAsk"]) if m.get("bestAsk") is not None else None,
            }
    return out


_PLACEHOLDER_OUTCOMES = frozenset({"a", "b", "c", "d", "e", "other"})


def _poly_event_team_mids(events: list[dict], slug_prefix: str) -> dict[str, dict]:
    """Extract active per-team YES midpoints from a multi-outcome Polymarket futures event."""
    out: dict[str, dict] = {}
    for e in events:
        if not (e.get("slug") or "").startswith(slug_prefix):
            continue
        for m in e.get("markets", []):
            if m.get("closed"):
                continue
            raw_name = (m.get("groupItemTitle") or "").strip()
            if not raw_name or raw_name.casefold() in _PLACEHOLDER_OUTCOMES:
                continue
            prices = json.loads(m["outcomePrices"]) if m.get("outcomePrices") else None
            if not prices:
                continue
            mid = float(prices[0])
            bid = float(m["bestBid"]) if m.get("bestBid") is not None else None
            ask = float(m["bestAsk"]) if m.get("bestAsk") is not None else None
            vol = float(m.get("volumeNum") or 0.0)
            if vol == 0.0 and bid == 0.0 and ask == 1.0:
                continue
            team = canon(raw_name, strict=False)
            if not team:
                continue
            out[team] = {
                "mid": mid, "bid": bid, "ask": ask, "volume": vol,
                "slug": m.get("slug"), "tokens": json.loads(m["clobTokenIds"]),
            }
    return out


def poly_champion_futures(events: list[dict]) -> dict[str, dict]:
    """Active PGL Major Singapore 2026 tournament-winner futures keyed by canonical team name."""
    return _poly_event_team_mids(events, "pgl-major-singapore-2026-winner")


def poly_reach_final(events: list[dict]) -> dict[str, dict]:
    """Active PGL Major Singapore 2026 reach-the-grand-final markets keyed by canonical team name."""
    return _poly_event_team_mids(events, "pgl-major-singapore-2026-reach-the-grand-final")


def poly_derivatives(events: list[dict]) -> list[dict]:
    out = []
    for e in events:
        family = DERIVATIVES.get(e.get("slug"))
        if not family:
            continue
        for m in e["markets"]:
            outcomes = json.loads(m["outcomes"])
            if [o.casefold() for o in outcomes] != ["yes", "no"]:
                raise ValueError(f"Unexpected outcomes on {m.get('slug')}: {outcomes}")
            out.append({
                "venue": "polymarket", "family": family, "team": canon(m["groupItemTitle"]),
                "market": m["slug"], "question": m["question"], "rules": m.get("description", ""),
                "tokens": json.loads(m["clobTokenIds"]),
                "closed": bool(m.get("closed")), "accepting": bool(m.get("acceptingOrders")),
                "fee_rate": poly_rate(m), "volume": float(m.get("volumeNum") or 0),
            })
    return out


def poly_books(client, tokens: list[str]) -> dict[str, dict]:
    books = {}
    for i in range(0, len(tokens), 40):
        chunk = tokens[i:i + 40]
        for b in _json(client, "POST", f"{CLOB}/books", json=[{"token_id": t} for t in chunk]):
            books[b["asset_id"]] = {
                "bids": sorted(((float(x["price"]), float(x["size"])) for x in b.get("bids", [])), reverse=True),
                "asks": sorted((float(x["price"]), float(x["size"])) for x in b.get("asks", [])),
                "ts": b.get("timestamp"),
            }
    return books


def poly_midpoints(client, tokens: list[str]) -> dict[str, float]:
    if not tokens:
        return {}
    raw = _json(client, "POST", f"{CLOB}/midpoints", json=[{"token_id": t} for t in tokens])
    return {t: float(v) for t, v in raw.items()}


_TOKEN_CACHE: dict = {"at": 0.0, "map": {}}


def poly_match_tokens(client, ttl: float = 600) -> dict[frozenset, dict]:
    """Open match markets keyed by team pair, cached. Used for per-poll price ticks."""
    if time.time() - _TOKEN_CACHE["at"] > ttl:
        matches = poly_matches(poly_events(client))
        _TOKEN_CACHE["map"] = {teams: info for (_, teams), info in matches.items() if not info["closed"]}
        _TOKEN_CACHE["at"] = time.time()
    return _TOKEN_CACHE["map"]


def walk_asks(asks: list[tuple[float, float]], shares: float):
    """Average price to buy ``shares`` from ascending asks, or None if the book is too thin."""
    left, cost = shares, 0.0
    for price, size in asks:
        take = min(size, left)
        cost += take * price
        left -= take
        if left <= 1e-9:
            return cost / shares
    return None


def poly_mid(book: dict | None) -> float | None:
    if not book or not book["bids"] or not book["asks"]:
        return None
    bid, ask = book["bids"][0][0], book["asks"][0][0]
    return (bid + ask) / 2 if 0 < bid <= ask < 1 and ask - bid <= 0.10 + 1e-9 else None


# ---------------------------------------------------------------- Kalshi
def kalshi_qualify(client, event: str = KALSHI_S2) -> tuple[list[dict], Decimal]:
    """One Kalshi "reach the next stage" event: a binary market per team, plus the fee multiplier.

    The reach-Stage-3 event also lists the Stage 1 teams, settled when they went out, so callers
    keep only their stage's teams.
    """
    series = _json(client, "GET", f"{KALSHI}/series/{event.split('-')[0]}")["series"]
    if series["fee_type"] not in ("quadratic", "quadratic_with_maker_fees"):
        raise ValueError(f"Review Kalshi fee type {series['fee_type']}")
    markets = []
    for m in _json(client, "GET", f"{KALSHI}/events/{event}")["markets"]:
        markets.append({
            "venue": "kalshi", "family": "qualify", "team": canon(m["yes_sub_title"], strict=False),
            "market": m["ticker"], "status": m["status"], "rules": m.get("rules_primary", ""),
        })
    return markets, Decimal(str(series["fee_multiplier"]))


def kalshi_book(client, ticker: str) -> dict:
    return _json(client, "GET", f"{KALSHI}/markets/{ticker}/orderbook")["orderbook_fp"]


def kalshi_matches(client, fixtures) -> dict[str, dict]:
    """Return a fallback quote only for a unique Singapore fixture and listing."""
    by_pair = defaultdict(list)
    for f in fixtures:
        if f.a and f.b and f.status != "end":
            by_pair[frozenset((f.a, f.b))].append(f)
    candidates = defaultdict(dict)
    normalize = partial(canon, strict=False)
    cursor = None
    while True:
        params = {"series_ticker": "KXCS2GAME", "status": "open", "limit": 200, "with_nested_markets": "true"}
        if cursor:
            params["cursor"] = cursor
        page = _json(client, "GET", f"{KALSHI}/events", params=params)
        for e in page.get("events", []):
            ms = e.get("markets") or []
            ticker = e["event_ticker"]
            teams = [normalize(m.get("yes_sub_title")) for m in ms]
            possible = by_pair.get(frozenset(teams))
            if len(ms) != 2 or not possible:
                continue
            if any(
                m.get("status") != "active" or m.get("event_ticker") != ticker
                or m.get("market_type") != "binary"
                or not re.search(r"\bPGL (?:Major Singapore|Singapore Major)(?: 2026)?:",
                                 m.get("rules_primary") or "", re.IGNORECASE)
                for m in ms
            ):
                continue
            quotes = {
                team: (float(m.get("yes_bid_dollars") or 0), float(m.get("yes_ask_dollars") or 1))
                for team, m in zip(teams, ms)
            }
            listing = {"event": ticker, "quotes": quotes,
                       "tickers": {team: m["ticker"] for team, m in zip(teams, ms)}}
            for f in possible:
                fixture = {"teams": (f.a, f.b), "start": f.start}
                if all(belongs(m, fixture, canonicalize=normalize) for m in ms):
                    candidates[f.key][ticker] = listing
        cursor = page.get("cursor")
        if not cursor:
            break
    fixture_counts = Counter(ticker for listings in candidates.values() for ticker in listings)
    quotes = {}
    for key, listings in candidates.items():
        if len(listings) == 1:
            ticker, quote = next(iter(listings.items()))
            if fixture_counts[ticker] == 1:
                quotes[key] = quote
    return quotes


def kalshi_bo3_markets(client) -> dict[frozenset, list[dict]]:
    """Open Kalshi total-maps and map-spread markets, keyed by team pair.

    Each row is a binary contract on the series' map score: "over" (three maps played) or
    "sweep" by a named team (a 2-0 win). Rows carry their event ticker so the pricer can bind
    them to one fixture through the matching KXCS2GAME listing. A contract whose wording is not
    recognized is skipped, so it cannot be traded and cannot stop the rest of the pricer.
    """
    out: dict[frozenset, list[dict]] = {}
    for series, kind in (("KXCS2TOTALMAPS", "over"), ("KXCS2SPREAD", "sweep")):
        page = _json(client, "GET", f"{KALSHI}/events",
                     params={"series_ticker": series, "status": "open", "limit": 200, "with_nested_markets": "true"})
        for e in page.get("events", []):
            found = re.match(r"(.+?) vs\.? (.+?): ", e.get("title", ""))
            if not found:
                continue
            try:
                pair = frozenset((canon(found[1]), canon(found[2])))
            except KeyError:
                continue
            for m in e.get("markets") or []:
                label = m.get("yes_sub_title") or ""
                if m.get("market_type", "binary") != "binary":
                    continue
                if kind == "over":
                    if not re.fullmatch(r"Over 2\.5 maps", label.strip(), re.IGNORECASE):
                        continue
                    team = None
                else:
                    won = re.fullmatch(r"(.+?) wins by over 1\.5 maps?", label.strip(), re.IGNORECASE)
                    team = canon(won[1], strict=False) if won else None
                    if team not in pair:
                        continue
                out.setdefault(pair, []).append({"venue": "kalshi", "family": "maps", "kind": kind, "team": team,
                                                 "market": m["ticker"], "status": m["status"], "label": label,
                                                 "event": e["event_ticker"]})
    return out


def kalshi_series_multiplier(client, series: str) -> Decimal:
    info = _json(client, "GET", f"{KALSHI}/series/{series}")["series"]
    if info["fee_type"] not in ("quadratic", "quadratic_with_maker_fees"):
        raise ValueError(f"Review Kalshi fee type {info['fee_type']} for {series}")
    return Decimal(str(info["fee_multiplier"]))
