"""Closing line value of the Singapore paper entries, from raw market prices.

For each entry in analysis/singapore_live/ledger/entries.jsonl this compares the price paid with
Polymarket's price for the same proposition at two moments:

* same minute: the last Polymarket price at or before the entry time;
* close: the last Polymarket price before the team's next match started (the first match that
  starts after the entry; for an entry made during a live match, that is the match after it).

Polymarket is the reference because the Kalshi qualification books were 30 to 90 cents wide (an
11-cent bid against a 99-cent ask on the Nemiga market), so a Kalshi mid carries no price signal.
Kalshi's last trade before the close is recorded for reference. Value is per contract, from the
side bought: YES is worth p, NO is worth 1 - p. Gross compares with the execution price; net adds
the fee. The interval resamples matches, so entries exposed to the same match move together.

Usage: PYTHONPATH=. uv run --frozen python -m analysis.singapore_edge.clv
"""

from __future__ import annotations

import json
import time
from datetime import datetime, timezone
from pathlib import Path

import httpx
import numpy as np

from analysis.singapore_live import markets as mk
from analysis.singapore_live.names import canon

ROOT = Path(__file__).resolve().parents[2]
LEDGER = ROOT / "analysis/singapore_live/ledger"
OUT = Path(__file__).resolve().parent / "clv.json"
QUALIFY_EVENT = {1: "pgl-major-singapore-2026-qualify-to-stage-2", 2: "pgl-major-singapore-2026-qualify-to-stage-3"}
LOOKBACK = 15 * 60  # a same-minute price must be at most this old
BUG_COST = 0.02  # map entries filled at about one cent came from the pricing bug fixed on Nov 25


def ts(iso: str) -> int:
    return int(datetime.fromisoformat(iso).timestamp())


def iso(t: int) -> str:
    return datetime.fromtimestamp(t, timezone.utc).strftime("%Y-%m-%d %H:%M")


def side_value(p: float | None, side: str) -> float | None:
    if p is None:
        return None
    return p if side == "yes" else 1 - p


def match_starts() -> dict[str, int]:
    """Effective start per fixture: the earlier of the schedule and the watcher's live detection."""
    feed = json.loads((LEDGER / "feed.json").read_text(encoding="utf-8"))["fixtures"]
    starts = {k: ts(f["start"]) for k, f in feed.items()}
    for line in (LEDGER / "events.jsonl").read_text(encoding="utf-8").splitlines():
        e = json.loads(line)
        if e.get("type") == "match_start" and e.get("key") in starts:
            starts[e["key"]] = min(starts[e["key"]], ts(e["detected_at"]))
    return starts


def next_match(fixtures: dict, starts: dict, stage: int, team: str, t: int):
    """The team's first match of the stage that starts after t, or None."""
    rows = [(starts[k], k, f) for k, f in fixtures.items()
            if f["stage"] == stage and team in (f["a"], f["b"]) and starts[k] > t]
    return min(rows, default=None, key=lambda r: r[0])


def current_match(fixtures: dict, starts: dict, stage: int, team: str, t: int):
    rows = [(starts[k], k, f) for k, f in fixtures.items()
            if f["stage"] == stage and team in (f["a"], f["b"]) and starts[k] <= t]
    return max(rows, default=None, key=lambda r: r[0])


def maps_cluster(entry: dict, fixtures: dict, starts: dict, stage: int, t: int) -> str:
    """Resolve the match cluster key for a Kalshi map-score entry.

    Prefer the entry's recorded ``match_key`` (present on every maps entry), then match on its
    recorded team pair ``{a, b}``, then fall back to the named team's current match.
    """
    match_key = entry.get("match_key")
    if match_key and match_key in fixtures:
        return match_key
    a, b = entry.get("a"), entry.get("b")
    if a and b:
        pair_rows = [(starts[k], k) for k, f in fixtures.items()
                     if f["stage"] == stage and {f["a"], f["b"]} == {a, b} and starts[k] <= t]
        if pair_rows:
            return max(pair_rows)[1]
    team = entry.get("team")
    cur = current_match(fixtures, starts, stage, team, t) if team else None
    if cur is None:
        live = [(starts[k], k) for k, f in fixtures.items() if f["stage"] == stage and starts[k] <= t]
        cur = max(live) if live else None
    return cur[1] if cur else entry["market"]


class Prices:
    def __init__(self, client: httpx.Client):
        self.c = client
        self.poly_cache: dict = {}
        self.trades: dict = {}

    def poly_history(self, token: str, start: int, end: int) -> list[tuple[int, float]]:
        key = (token, start, end)
        if key not in self.poly_cache:
            d = mk._json(self.c, "GET", f"{mk.CLOB}/prices-history",
                         params={"market": token, "startTs": start, "endTs": end, "fidelity": 1})
            self.poly_cache[key] = [(int(p["t"]), float(p["p"])) for p in d.get("history", [])]
            time.sleep(0.4)
        return self.poly_cache[key]

    def poly_at(self, token: str, t: int) -> float | None:
        hist = [pt for pt in self.poly_history(token, t - 3 * 3600, t + 60) if pt[0] <= t]
        if not hist or t - hist[-1][0] > LOOKBACK:
            return None
        return hist[-1][1]

    def kalshi_trades(self, ticker: str) -> list[tuple[int, float]]:
        if ticker not in self.trades:
            out, cursor = [], None
            while True:
                params = {"ticker": ticker, "limit": 1000}
                if cursor:
                    params["cursor"] = cursor
                d = mk._json(self.c, "GET", f"{mk.KALSHI}/markets/trades", params=params)
                out += [(ts(x["created_time"].replace("Z", "+00:00")), float(x["yes_price_dollars"]))
                        for x in d.get("trades", [])]
                cursor = d.get("cursor")
                time.sleep(0.6)
                if not cursor:
                    break
            self.trades[ticker] = sorted(out)
        return self.trades[ticker]

    def kalshi_last_trade(self, ticker: str, t: int) -> float | None:
        before = [p for at, p in self.kalshi_trades(ticker) if at <= t]
        return before[-1] if before else None


def poly_tokens(client) -> dict[tuple[int, str], str]:
    """(stage, team) -> YES token of Polymarket's reach-the-next-stage market."""
    out = {}
    for stage, slug in QUALIFY_EVENT.items():
        ev = mk._json(client, "GET", f"{mk.GAMMA}/events", params={"slug": slug})[0]
        for m in ev["markets"]:
            out[(stage, canon(m["groupItemTitle"], strict=False))] = json.loads(m["clobTokenIds"])[0]
    return out


def cluster_ci(values: list[float], clusters: list[str], n: int = 20000, seed: int = 7) -> tuple[float, float, float]:
    """Mean and a 95% interval that resamples whole clusters."""
    rng = np.random.default_rng(seed)
    keys = sorted(set(clusters))
    groups = [np.array([v for v, c in zip(values, clusters) if c == k]) for k in keys]
    means = []
    for _ in range(n):
        pick = rng.integers(0, len(groups), len(groups))
        vals = np.concatenate([groups[i] for i in pick])
        means.append(vals.mean())
    return float(np.mean(values)), float(np.percentile(means, 2.5)), float(np.percentile(means, 97.5))


def audit() -> dict:
    entries = [json.loads(x) for x in (LEDGER / "entries.jsonl").read_text(encoding="utf-8").splitlines()]
    graded = {(g["at"], g["market"], g["side"]): g for g in json.loads((LEDGER / "graded.json").read_text())["rows"]}
    fixtures = json.loads((LEDGER / "feed.json").read_text(encoding="utf-8"))["fixtures"]
    starts = match_starts()
    rows = []
    with httpx.Client(timeout=30, follow_redirects=True) as client:
        px = Prices(client)
        tokens = poly_tokens(client)
        for e in entries:
            t, stage, side = ts(e["at"]), e.get("stage") or 1, e["side"]
            team = e.get("team")
            row = {"at": e["at"], "venue": e["venue"], "family": e["family"], "team": team, "side": side,
                   "market": e["market"], "paid": e["avg"], "unit_cost": e["unit_cost"],
                   "in_play": bool(e.get("in_play")), "pnl_per_contract": None}
            g = graded.get((e["at"], e["market"], side))
            if g:
                row["pnl_per_contract"] = round(g["pnl"] / g["shares"], 4)
            if e["venue"] == "polymarket":
                token, as_side = e["token"], "yes"  # the entry's token is the side bought
            elif e["family"] == "qualify":
                token, as_side = tokens.get((stage, team)), side
            else:
                token, as_side = None, side  # Kalshi map-score markets: no Polymarket twin
            if e["family"] == "maps":
                row["cluster"] = maps_cluster(e, fixtures, starts, stage, t)
                row["bug"] = e["unit_cost"] < BUG_COST or e["unit_cost"] > 1 - BUG_COST
            else:
                nxt = next_match(fixtures, starts, stage, team, t) if team else None
                row["close_at"] = iso(nxt[0]) if nxt else None
                row["close_match"] = nxt[1] if nxt else None
                row["cluster"] = nxt[1] if nxt else f"settled-{e['market']}"
                if token:
                    same = side_value(px.poly_at(token, t), as_side)
                    row["poly_same_minute"] = same
                    if nxt:
                        close = side_value(px.poly_at(token, nxt[0] - 60), as_side)
                        row["poly_close"] = close
                if e["venue"] == "kalshi" and nxt:
                    row["kalshi_last_trade_before_close"] = side_value(px.kalshi_last_trade(e["market"], nxt[0] - 60), side)
            for k, ref in (("clv_same_minute", "poly_same_minute"), ("clv_close", "poly_close")):
                if row.get(ref) is not None:
                    row[k] = round(row[ref] - row["paid"], 4)
                    row[k + "_net"] = round(row[ref] - row["unit_cost"], 4)
            rows.append(row)

    def summary(sel, key):
        vals = [(r[key], r["cluster"]) for r in rows if sel(r) and r.get(key) is not None]
        if len(vals) < 2:
            return {"n": len(vals)}
        m, lo, hi = cluster_ci([v for v, _ in vals], [c for _, c in vals])
        return {"n": len(vals), "clusters": len({c for _, c in vals}), "mean_cents": round(100 * m, 1),
                "ci95_cents": [round(100 * lo, 1), round(100 * hi, 1)]}

    kq = lambda r: r["venue"] == "kalshi" and r["family"] == "qualify"
    groups = {
        "kalshi_qualify_all": kq,
        "kalshi_qualify_in_play": lambda r: kq(r) and r["in_play"],
        "kalshi_qualify_control": lambda r: kq(r) and not r["in_play"],
        "polymarket_reference": lambda r: r["venue"] == "polymarket",
    }
    out = {"generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
           "reference": "Polymarket price history (CLOB /prices-history, 1-minute fidelity)",
           "rows": rows, "summary": {}}
    for name, sel in groups.items():
        out["summary"][name] = {k: summary(sel, k) for k in
                                ("clv_same_minute", "clv_same_minute_net", "clv_close", "clv_close_net", "pnl_per_contract")}
    OUT.write_text(json.dumps(out, indent=1) + "\n", encoding="utf-8")
    return out


if __name__ == "__main__":
    res = audit()
    for r in res["rows"]:
        print(f"{r['at'][:16]} {r['family'][:7]:7} {str(r['team'])[:12]:12} {r['side']:3} paid {r['paid']:.3f} "
              f"same {r.get('poly_same_minute')} close {r.get('poly_close')} ({r.get('close_at')}) "
              f"kalshi_last {r.get('kalshi_last_trade_before_close')} pnl {r['pnl_per_contract']} in_play {r['in_play']}"
              f"{' BUG' if r.get('bug') else ''}")
    print(json.dumps(res["summary"], indent=1))
