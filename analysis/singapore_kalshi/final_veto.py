"""One short, pre-map pricing window for the Singapore BO5 final."""

import gzip
import json
import math
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from datetime import datetime
from functools import lru_cache

import httpx

from . import trade
from .discord_bets import enqueue
from .events import arena_name, normalize, open_journal
from .flyquest_veto import fresh
from .inplay import fitted_prior
from .model import ROOT, forecast, name
from .paper import PGL, now, roster_check

START = datetime.fromisoformat("2026-12-13T10:00:00+00:00")
TEAMS = list(trade.FINAL_TEAMS)
RISK = trade.FINAL_RISK
PREFIX = f"KXCS2MAP-{trade.FINAL_STEM}-"
MILESTONE = "8086b08d-81bb-4ff3-a94b-56486229853a"
STRIKES = {"FURIA": TEAMS[0], "NAVI": TEAMS[1]}
# Frozen before the veto. review.veto_replay.map_effects("singapore"), team 648
# minus 787, in log odds. No inference about pick ownership from map position.
EFFECT = {
    "Ancient": -0.8112989057037612, "Anubis": -0.11576807164613437,
    "Cache": 0.25856651345976, "Dust2": 0.6828455738049839,
    "Inferno": 0.24098778861177644, "Mirage": 0.2253952502954339,
    "Nuke": -0.20013377405425278,
}
ARENAS = {"de_" + k.lower(): k for k in EFFECT}


@lru_cache(maxsize=7)
def probabilities(arena):
    prior = forecast(*TEAMS, 1, fitted_prior())

    def shift(p, weight):
        return float(1 / (1 + ((1 - p) / p) * math.exp(-weight * EFFECT[arena])))

    stress = [shift(p, w) for p in prior.values() for w in (0, .5, 1)]
    return dict(fair=shift(prior["p"], .5), full=shift(prior["p"], 1),
                low=min(stress), high=max(stress))


def fixture(rows, published, observed):
    finals = [r for r in rows if r["round"].strip().upper() == "FINAL"]
    if len(rows) != 8 or len(finals) != 1 or not -2 <= observed - published <= 75:
        raise ValueError("Ambiguous or stale final")
    row = finals[0]
    match = normalize(4, row)
    if (not match or match["teams"] != TEAMS or match["bo"] != 5
            or datetime.fromisoformat(match["start"]) != START or len(row["maps"]) != 5):
        raise ValueError("Unreviewed final fixture")
    order = []
    for game in row["maps"]:
        if (sorted(name(game[k]) for k in ("leftTeam", "rightTeam")) != TEAMS
                or any(type(game[k]) is not int or game[k] < 0 for k in ("leftScore", "rightScore"))):
            raise ValueError("Malformed final map")
        arena = arena_name(game["map"])
        order.append(ARENAS[arena] if arena else None)
    selected = [a for a in order if a]
    if len(set(selected)) != len(selected):
        raise ValueError("Repeated map")
    clean = (match["consistent"] and match["status"] in ("live", "upcoming")
             and not any(match["score"]) and not match["next_rounds"]
             and all(g["leftScore"] == g["rightScore"] == 0 for g in row["maps"]))
    return dict(order=order, status=match["status"], clean=clean, published=published, observed=observed)


def observe(client):
    response = client.get(PGL + "playoffsEndpoint", params={"_": time.time_ns()},
                          headers={"Cache-Control": "no-cache"})
    response.raise_for_status()
    published = datetime.fromisoformat(response.headers["x-updated-at"]).timestamp()
    return fixture(response.json(), published, time.time())


def expires(window, number):
    end = min(window["published"], window["observed"]) + 90
    return min(end, START.timestamp() - 120) if number == 1 else end


def eligible(window, current, number, timestamp):
    return (number in (1, 2, 3) and current["clean"] and window["clean"] and window["timely"]
            and all(window["order"]) and current["order"] == window["order"]
            and current["published"] >= window["published"]
            and window["observed"] <= timestamp < expires(window, number)
            and (window["status"] != "live" or current["status"] == "live")
            and (number != 1 or current["status"] == window["status"] == "upcoming")
            and (current["status"] == "live" or timestamp < START.timestamp() - 120))


def corroborates(data, order, number):
    """A venue indication of play, delay, conflicting names or forfeiture vetoes an entry."""
    if data["milestone_id"] != MILESTONE or data["type"] != "esports_match":
        return False
    d = data["details"]
    if (d["game"] != "CS2" or d["period_unit"] != "map" or d["score_format"] != "series"
            or d.get("live_data_delayed") or d.get("home_score") or d.get("away_score")):
        return False
    if d["status"] == "unplayed":
        if d.get("is_live") or d.get("widget_status") != "created":
            return False
    elif (number == 1 or d["status"] not in ("live", "in_progress")
          or d.get("is_live") is not True or not -2 <= time.time() - d.get("last_updated_ts", 0) <= 30):
        return False
    for side in ("home", "away"):
        if any((d.get(side + "_periods") or {}).values()):
            return False
        for item in d.get(side + "_stats") or []:
            pos = int(item["period"].removeprefix("period_"))
            stats = item["stats"]
            if (not 1 <= pos <= 5 or stats.get("map_forfeit") or stats.get("map_end_at")
                    or stats.get("winner") or (pos >= number and stats.get("map_begin_at"))):
                return False
            if stats.get("map_name"):
                key = stats["map_name"].lower().removeprefix("de_").replace(" ", "").replace("dustii", "dust2")
                if key != order[pos - 1].lower():
                    return False
    return True


def quote(client, window, number, strike):
    tick = f"{PREFIX}{number}-{strike}"
    result, stamp = fresh(client, trade.BASE + f"/markets/{tick}/orderbook")
    book = result["orderbook_fp"]
    offers = []
    if stamp.timestamp() >= window["published"]:
        arena = window["order"][number - 1]
        p = probabilities(arena)
        for side in ("yes", "no"):
            backing_furia = (side == "yes") == (strike == "FURIA")
            fair, floor = ((p["fair"], p["low"]) if backing_furia else (1-p["fair"], 1-p["high"]))
            plan = (trade.final_plan(book, side, fair, trade.FINAL_TARGET)
                    or trade.final_plan(book, side, 1.0, trade.FINAL_TARGET))
            if not plan:
                continue
            offers.append(dict(ticker=tick, side=side, number=number, arena=arena, teams=TEAMS,
                               team=TEAMS[0 if backing_furia else 1], risk=RISK, outcome="map",
                               fair=fair, floor=floor, main_allowed=True,
                               rank=fair - plan["max_c"]/(100*plan["count"]),
                               veto=window, quote_at=stamp.isoformat(), screening_plan=plan))
    return tick, book, offers


def books(client, window):
    raw, options = {}, []
    with ThreadPoolExecutor(max_workers=6) as pool:
        jobs = [pool.submit(quote, client, window, i, s) for i in (1, 2, 3) for s in STRIKES]
        for job in jobs:
            try:
                tick, book, offers = job.result()
            except (httpx.HTTPError, ValueError, KeyError):
                continue
            raw[tick] = book
            options.extend(offers)
    return raw, sorted(options, key=lambda c: -c["rank"])


def aligned(c, market, window):
    strike = c["ticker"].rsplit("-", 1)[-1]
    if strike not in STRIKES or c["side"] not in ("yes", "no") or c["number"] not in (1, 2, 3):
        return False
    team = STRIKES[strike]
    return (market["yes_sub_title"] == team and c["ticker"] == f"{PREFIX}{c['number']}-{strike}"
            and c["team"] in TEAMS and (team == c["team"]) == (c["side"] == "yes")
            and c["arena"] == window["order"][c["number"] - 1]
            and c["teams"] == TEAMS and c["risk"] == RISK and c["outcome"] == "map")


def candidates(client, window):
    _, state = trade.signals(final_maps=True)
    if state is None:
        return [], None
    current = observe(client)
    offers = books(client, window)[1]
    return [c for c in offers if c["rank"] > 0
            and eligible(window, current, c["number"], time.time())], state


def recheck(client, c, window, state):
    stages, live = trade.fixtures(client)
    if (json.loads(json.dumps(stages)) != state["stages"]
            or roster_check(client) != (state["roster"], False)):
        return False
    data, _ = fresh(client, trade.BASE + "/live_data/milestone/" + MILESTONE)
    current = observe(client)
    if current["status"] == "upcoming" and (live.intersection(TEAMS) or not state["final_pregame"]):
        return False
    if current["status"] == "live" and not set(TEAMS).issubset(live):
        return False
    return (corroborates(data["live_data"], window["order"], c["number"])
            and eligible(window, current, c["number"], time.time()))


def report(window, options):
    lines = [f"**WATCH · Singapore final · FURIA vs NAVI · {now():%H:%M:%S} UTC**",
             "PGL map order. Estimated FURIA win probability if played. Quotes are snapshots."]
    for number, arena in enumerate(window["order"], 1):
        p = probabilities(arena)
        text = f"{number}. {arena} · {p['fair']:.1%} (stress {p['low']:.1%}–{p['high']:.1%})"
        best = next((c for c in options if c["number"] == number), None)
        if best:
            plan = best["screening_plan"]
            cost, limit, qty = plan["max_c"], plan["limit_c"], plan["count"]
            text += (f" · {best['team']} {best['side'].upper()} on {best['ticker']} "
                     f"{qty} × {limit}¢ limit + {cost-qty*limit}¢ fee cap. "
                     f"Model EV {qty*best['fair']-cost/100:+.2f} USD, "
                     f"stress EV {qty*best['floor']-cost/100:+.2f} USD.")
        lines.append(text)
    lines.append("Only a separate REAL FILL confirms a purchase.")
    return "\n".join(lines)


def run_module(module):
    subprocess.run([sys.executable, "-m", "analysis.singapore_kalshi." + module],
                   cwd=ROOT, capture_output=True, check=True, timeout=60)


def step(db, client, execute):
    db.execute("CREATE TABLE IF NOT EXISTS final_veto(at REAL PRIMARY KEY, state TEXT, snapshot BLOB)")
    last = db.execute("SELECT state FROM final_veto ORDER BY at DESC LIMIT 1").fetchone()
    prev = json.loads(last[0]) if last else {}
    if prev.get("closed") or time.time() > START.timestamp() + 4*3600:
        return 3600
    current = observe(client)
    disputed = db.execute("SELECT disputed FROM fixtures WHERE key=?", ("4/" + "/".join(TEAMS),)).fetchone()
    if disputed and disputed[0]:
        current["clean"] = False
    seconds = START.timestamp() - current["observed"]
    prior = prev.get("window")
    complete = all(current["order"])
    if complete and not prior:
        prior = dict(current, timely=bool(prev and 0 < current["observed"] - prev["observed"] <= 35
                                         and prev["clean"]))
    changed = prior and current["order"] != prior["order"]
    closed = bool(changed or not current["clean"] or (prior and time.time() >= expires(prior, 3)))
    current.update(window=prior, closed=closed)
    with db:
        db.execute("INSERT INTO final_veto VALUES(?,?,NULL)", (current["observed"], json.dumps(current)))
        db.execute("INSERT OR REPLACE INTO health VALUES('final_veto_last_poll',?)", (now().isoformat(),))
        db.execute("INSERT OR REPLACE INTO health VALUES('final_veto_status',?)",
                   ("closed" if closed else ("pricing" if complete else "waiting"),))
        if changed:
            enqueue(db, "WATCH/singapore-final-veto-change",
                    "**WATCH · Singapore final · FURIA vs NAVI**\n"
                    f"PGL changed the published order at {now():%H:%M:%S} UTC. "
                    "Previous map estimates withdrawn. Further map orders blocked.")
    if changed:
        run_module("discord_bets")
    if not complete or changed:
        return 6 if seconds <= 3600 else 90
    options, raw = [], {}
    if not closed:
        raw, options = books(client, prior)
        current_check = observe(client)
        if current_check["order"] != current["order"]:
            return 1
    snapshot = dict(books=raw, quotes=options, estimates=[probabilities(m) for m in current["order"]])
    with db:
        db.execute("UPDATE final_veto SET snapshot=? WHERE at=?",
                   (gzip.compress(json.dumps(snapshot).encode()), current["observed"]))
        db.execute("CREATE TABLE IF NOT EXISTS bet_notices(id TEXT PRIMARY KEY, body TEXT NOT NULL)")
        enqueue(db, "WATCH/singapore-final-veto", report(current, options))
    submitted = False
    if execute and not closed and not (trade.STATE / "PAUSED").exists():
        with closing(open_journal(trade.STATE / "orders.sqlite3")) as orders:
            attempted = orders.execute("SELECT 1 FROM orders WHERE risk=? AND ticker LIKE 'KXCS2MAP-%'",
                                       (RISK,)).fetchone()
            def actionable(c):
                available = trade.allowance(orders, RISK, TEAMS, c["ticker"])
                return (available and c["rank"] > 0
                        and eligible(prior, current_check, c["number"], time.time())
                        and trade.final_entry(orders, raw[c["ticker"]], c, available))
            if not attempted and any(actionable(c) for c in options):
                for module in ("live", "paper"):
                    run_module(module)
                if time.time() < expires(prior, 3):
                    receipt = trade.trade(orders, client, trade.shared_client(), True, veto_window=prior)
                    submitted = receipt is not None
    if submitted or not prev.get("window"):
        run_module("discord_bets")
    return 6
