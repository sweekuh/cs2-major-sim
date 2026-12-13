"""Read published match schedules and Kalshi books; freeze one paper entry per match."""

import gzip
import hashlib
import json
import re
import sqlite3
from datetime import UTC, datetime, timedelta, timezone
from pathlib import Path
from time import time_ns

import httpx
import numpy as np

from .model import HERE, SIZE, D, ceiling, fit, forecast, name, walk

BASE = "https://api.elections.kalshi.com/trade-api/v2"
PGL = "https://news.pglesports.com/api/"
MATCHES = "https://api.bo3.gg/api/v1/matches"
SERIES = ("KXCS2GAME", "KXCS2GAMES", "KXCSGOGAME")
TOURNAMENTS = (6269, 6268, 4226)
LEDGER = HERE / "paper.sqlite3"
PLAYOFF_FEED_MAX_AGE = timedelta(seconds=75)


def now():
    return datetime.now(UTC)


def get(client, url, **params):
    r = client.get(url, params=params)
    r.raise_for_status()
    return r.json()


def pgl_stage(client, stage):
    if stage == 4:
        return get(client, PGL + "playoffsEndpoint")
    return get(client, PGL + "groupStageEndpoint", stage=stage)


def pgl_start(match):
    if match["timeZone"] != "SGT":
        raise ValueError("Review PGL fixture time zone")
    start = datetime.strptime(f"{match['date']} {match['time']}", "%d.%m.%Y %H:%M")
    return start.replace(tzinfo=timezone(timedelta(hours=8)))


def official_matches(client, rows):
    """Join within the same tournament stage and time window, including playoff rematches."""
    result = {}
    for stage, event in enumerate((*TOURNAMENTS, TOURNAMENTS[-1]), 1):
        candidates = [(mid, row) for mid, row in rows.items() if row["event"] == event]
        if not candidates:
            continue
        for match in pgl_stage(client, stage):
            if not match["leftTeam"] or not match["rightTeam"]:
                continue
            pair = {name(match["leftTeam"]), name(match["rightTeam"])}
            start = pgl_start(match)
            for mid, row in candidates:
                if pair != set(row["teams"]) or abs(
                    start - datetime.fromisoformat(row["start"])
                ) > timedelta(minutes=90):
                    continue
                if mid in result:
                    raise ValueError(f"Ambiguous PGL fixture for match {mid}")
                played = any(m["leftScore"] or m["rightScore"] for m in match["maps"])
                result[mid] = {
                    "start": start.isoformat(),
                    "status": match["status"],
                    "has_score": bool(match["leftScore"] or match["rightScore"] or played),
                }
                if stage == 4:
                    result[mid]["playoff_id"] = playoff_match_id(match)
    return result


def reconcile_stage2_openers(client, games):
    # Bo3 round 41871 is the Singapore Stage 2 opening round. PGL reordered its streams.
    opening = [g for g in games.values() if g["event"] == TOURNAMENTS[1] and g.get("round") == 41871]
    if len(opening) != 8:
        return
    official = {
        frozenset((name(m["leftTeam"]), name(m["rightTeam"]))): pgl_start(m).astimezone(UTC)
        for m in pgl_stage(client, 2)
        if m["round"].lower().startswith("opening round") and m["leftTeam"] and m["rightTeam"]
        and m["format"] == "BO1"
    }
    pairs = {frozenset(g["teams"]) for g in opening if g["bo"] == 1}
    if len(pairs) != 8 or pairs != official.keys():
        return
    for g in opening:
        kickoff = official[frozenset(g["teams"])]
        if datetime.fromisoformat(g["start"]) != kickoff:
            g["bo3_start"] = g["start"]
            g["start"] = kickoff.isoformat()


def schedule(client):
    games = {}
    for event in TOURNAMENTS:
        offset = 0
        while True:
            params = {
                "filter[matches.tournament_id][eq]": event,
                "with": "teams",
                "sort": "start_date",
                "page[limit]": 100,
                "page[offset]": offset,
            }
            try:
                d = get(client, MATCHES, **params)
            except httpx.ReadTimeout:
                d = get(client, MATCHES, **params, _=time_ns())
            for m in d["results"]:
                if m["tournament_id"] != event:
                    raise ValueError("Unexpected tournament in fixture feed")
                if not (m.get("team1") and m.get("team2")):
                    continue
                sides = [name(m[k]["name"]) for k in ("team1", "team2")]
                winner = next(
                    (
                        s
                        for s, k in zip(sides, ("team1_id", "team2_id"))
                        if m.get("winner_team_id") == m[k]
                    ),
                    None,
                )
                games[str(m["id"])] = {
                    "teams": sides,
                    "bo": m["bo_type"],
                    "start": m["start_date"],
                    "status": m["status"],
                    "score": [m["team1_score"], m["team2_score"]],
                    "winner": winner,
                    "event": event,
                    "round": m["round_id"],
                    "url": "https://bo3.gg/matches/" + m["slug"],
                }
            offset += len(d["results"])
            if offset >= d["total"]["count"]:
                break
            if not d["results"]:
                raise ValueError("Incomplete schedule page")
    return games


def playoff_match_id(match):
    return "pgl-playoff-" + "-".join(match["round"].casefold().split())


def official_game(match):
    status, score = match["status"], match["score"]
    if not match["consistent"]:
        raise ValueError(f"Review inconsistent PGL result for {match['round']}")
    if status == "end":
        status = "finished"
    elif match["next_rounds"]:
        status = "live"
    return {
        "teams": match["teams"],
        "start": match["start"],
        "bo": match["bo"],
        "status": status,
        "score": score,
        "winner": match["teams"][score.index(max(score))] if status == "finished" else None,
        "round": match["round"],
    }


def playoff_schedule(client):
    from .events import stage_rows

    matches, published = stage_rows(client, 4)
    age = now() - datetime.fromisoformat(published) if published else None
    if age is None or not timedelta(seconds=-2) <= age <= PLAYOFF_FEED_MAX_AGE:
        raise ValueError("PGL playoff schedule is stale")
    games = {}
    for match in matches:
        mid = playoff_match_id(match)
        if mid in games:
            raise ValueError(f"Ambiguous PGL playoff slot {match['round']}")
        games[mid] = dict(official_game(match), pgl_playoff=True, pgl_published=published)
    return games


def completed_swiss(client, previous):
    from .events import stage_rows

    games = {}
    for stage, event in enumerate(TOURNAMENTS, 1):
        official, _ = stage_rows(client, stage)
        if len(official) != 33 or any(match["status"] != "end" for match in official):
            raise ValueError("PGL-only scheduling requires all Swiss matches to be final")
        archived = {}
        for mid, game in previous.items():
            if game.get("event") != event:
                continue
            date = datetime.fromisoformat(game["start"]).astimezone(UTC).date()
            key = (frozenset(game["teams"]), game["bo"], date)
            if key in archived:
                raise ValueError("Ambiguous archived Swiss match")
            archived[key] = mid, game
        for match in official:
            row = official_game(match)
            date = datetime.fromisoformat(row["start"]).astimezone(UTC).date()
            key = (frozenset(row["teams"]), row["bo"], date)
            old = archived.get(key)
            if old is None:
                mid = f"pgl-stage-{stage}/{'/'.join(row['teams'])}"
                row["event"] = event
            else:
                mid, original = old
                scores = dict(zip(row["teams"], row["score"]))
                row = {
                    **original,
                    "status": row["status"],
                    "winner": row["winner"],
                    "score": [scores[team] for team in original["teams"]],
                }
            games[mid] = row
    return games


def schedule_for_scan(db, client):
    archived = db.execute("SELECT payload FROM scans ORDER BY at DESC LIMIT 1").fetchone()
    previous = json.loads(gzip.decompress(archived[0])) if archived else {}
    if previous.get("schedule_source") != "pgl_playoffs":
        try:
            return schedule(client), None
        except httpx.HTTPStatusError as exc:
            if exc.response.status_code != 403 or exc.request.url.host != "api.bo3.gg":
                raise
    swiss = completed_swiss(client, previous.get("games", {}))
    return {**swiss, **playoff_schedule(client)}, swiss


def catalog(client):
    listings, series_info, candidates = {}, {}, []
    for series in SERIES:
        info = get(client, BASE + "/series/" + series)["series"]
        series_info[series] = {
            k: info[k]
            for k in ("fee_type", "fee_multiplier", "contract_terms_url", "settlement_sources")
        }
        cursor = None
        listings[series] = []
        while True:
            params = {"series_ticker": series, "status": "open", "limit": 1000}
            if cursor:
                params["cursor"] = cursor
            page = get(client, BASE + "/markets", **params)
            for m in page["markets"]:
                listings[series].append(m["ticker"])
                if (
                    "singapore"
                    in (
                        m["rules_primary"]
                        + " "
                        + m["title"]
                        + " "
                        + (m.get("rules_secondary") or "")
                    ).casefold()
                ):
                    candidates.append((series, m))
            cursor = page.get("cursor")
            if not cursor:
                break
    return listings, series_info, candidates


def scheduled_time(m):
    # GAME tickers encode originally scheduled US Eastern kickoff. November–December is EST.
    part = m["event_ticker"].split("-")[-1]
    stamp = re.match(r"(\d\d[A-Z]{3}\d{6})", part)
    if stamp:
        return datetime.strptime(stamp[1], "%y%b%d%H%M").replace(
            tzinfo=timezone(timedelta(hours=-5))
        )
    return None


def belongs(m, g):
    teams = g["teams"]
    yes = name(m.get("yes_sub_title") or "")
    subject = re.match(r"If (.+?) wins the ", m["rules_primary"], re.IGNORECASE)
    if yes not in teams or not subject or name(subject[1]) != yes:
        return False
    time = scheduled_time(m)
    if time is None or abs(time - datetime.fromisoformat(g["start"])) > timedelta(minutes=90):
        return False
    if g.get("pgl_playoff"):
        kickoff = re.search(
            r" originally scheduled for ([A-Z][a-z]{2} \d{1,2}, \d{4} at \d{1,2}:\d{2} [AP]M) EST,",
            m["rules_primary"],
        )
        if not kickoff or time != datetime.fromisoformat(g["start"]):
            return False
        try:
            original = datetime.strptime(kickoff[1], "%b %d, %Y at %I:%M %p")
        except ValueError:
            return False
        if original.replace(tzinfo=time.tzinfo) != time:
            return False
    # The two contract competitors must be independently identifiable in the event wording.
    match = re.search(r":\s*(.+?)\s+vs\.?\s+(.+?)\s+CS2 match", m["rules_primary"], re.IGNORECASE)
    if not match:
        return False
    return {name(match[1]), name(match[2])} == set(teams)


def inspect_book(m, series_info, data, fair, teams):
    result = []
    if (
        m["status"] != "active"
        or m["market_type"] != "binary"
        or D(m["notional_value_dollars"]) != 1
    ):
        return result
    if series_info["fee_type"] not in ("quadratic", "quadratic_with_maker_fees"):
        return result
    mult = D(str(series_info["fee_multiplier"]))
    if not (m.get("rules_primary") and m.get("rules_secondary")):
        return result
    yes = name(m["yes_sub_title"])
    sides = [yes, next(n for n in teams if n != yes)]
    book = data["orderbook_fp"]
    for side, team, opposite, same in (
        ("yes", sides[0], "no_dollars", "yes_dollars"),
        ("no", sides[1], "yes_dollars", "no_dollars"),
    ):
        asks = book.get(opposite) or []
        bids = book.get(same) or []
        execution = walk(asks, mult)
        opposite_execution = walk(bids, mult)
        available = sum(D(q) for _, q in asks)
        margin = None
        if asks and bids:
            margin = 100 * (1 - max(float(p) for p, _ in asks) - max(float(p) for p, _ in bids))
        entry = {
            "ticker": m["ticker"],
            "side": side,
            "team": team,
            "available": float(available),
            "spread_c": margin,
            "fee_multiplier": float(mult),
            "execution": execution,
            "liquid_mid_c": None,
        }
        if execution:
            all_in = execution["debit_usd"] * 100 / SIZE
            entry.update(
                net_c=fair[team]["p"] * 100 - all_in,
                conservative_net_c=fair[team]["low"] * 100 - all_in,
            )
        if execution and opposite_execution and margin is not None and -1e-8 <= margin <= 5.000001:
            bid10 = 100 - opposite_execution["ask_c"]
            if execution["ask_c"] - bid10 <= 5.000001:
                entry["liquid_mid_c"] = (execution["ask_c"] + bid10) / 2
        result.append(entry)
    return result


def decide(g, fit_data, matched, infos, books, watch_multiplier):
    a, b = g["teams"]
    pa = forecast(a, b, g["bo"], fit_data)
    fair = {a: pa, b: {"p": 1 - pa["p"], "low": 1 - pa["high"], "high": 1 - pa["low"]}}
    limits = {n: ceiling(f["low"], watch_multiplier) for n, f in fair.items()}
    options = []
    for series, m in matched:
        options.extend(inspect_book(m, infos[series], books[m["ticker"]]["book"], fair, g["teams"]))
    qualified = [
        x for x in options if x["liquid_mid_c"] is not None and x["conservative_net_c"] > 1e-8
    ]
    executable = [x for x in options if x["execution"]]
    best = max(qualified or executable, key=lambda x: x["conservative_net_c"], default=None)
    reason = (
        "positive under stressed fair value"
        if qualified
        else "unlisted"
        if not matched
        else "insufficient depth or unverified contract"
        if not executable
        else "book too wide or lacks two-sided depth"
        if best["liquid_mid_c"] is None
        else "price exceeds conservative ceiling"
    )
    return dict(
        **g,
        fair=fair,
        limits_c=limits,
        options=options,
        best=best,
        decision="TAKE" if qualified else "PASS",
        reason=reason,
    )


def initialize(db):
    db.executescript("""
        CREATE TABLE IF NOT EXISTS scans(at TEXT PRIMARY KEY, payload BLOB NOT NULL);
        CREATE TABLE IF NOT EXISTS first_forecasts(match TEXT PRIMARY KEY, at TEXT, row TEXT);
        CREATE TABLE IF NOT EXISTS entries(match TEXT PRIMARY KEY, at TEXT, row TEXT);
        CREATE TABLE IF NOT EXISTS closes(match TEXT, ticker TEXT, side TEXT, at TEXT, mid REAL,
                                          PRIMARY KEY(match,ticker,side));
        CREATE TABLE IF NOT EXISTS excluded_close_scans(at TEXT PRIMARY KEY, reason TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS grades(match TEXT PRIMARY KEY, at TEXT, raw TEXT);
    """)


def pack(obj):
    return gzip.compress(
        json.dumps(obj, ensure_ascii=False, separators=(",", ":")).encode(), mtime=0
    )


def roster_check(client):
    roster_file = json.loads((HERE / "rosters.json").read_text(encoding="utf8"))
    # A changed organizer sheet needs a lineup review before the next paper entry.
    roster_hash = hashlib.sha256(get(client, roster_file["source"])["content"].encode()).hexdigest()
    return roster_hash, roster_hash != roster_file["content_hash"]


def trading_open(client):
    try:
        status = get(client, BASE + "/exchange/status", t=int(now().timestamp()))
    except httpx.TransportError:
        return None
    except httpx.HTTPStatusError as exc:
        if exc.response.status_code < 500 and exc.response.status_code != 429:
            raise
        return None
    return status["exchange_active"] is True and status["trading_active"] is True


def scan(db, client):
    games, swiss = schedule_for_scan(db, client)
    if swiss is None:
        reconcile_stage2_openers(client, games)
    exchange_open = trading_open(client)
    if exchange_open:
        listings, infos, markets = catalog(client)
    else:
        series = SERIES[0]
        infos = {series: get(client, BASE + "/series/" + series)["series"]}
        listings, markets = {}, []
    model = fit()
    books = {}
    rows = {}
    linked = set()
    for mid, g in games.items():
        if (
            g["status"] != "upcoming"
            or any(g["score"])
            or now() >= min(datetime.fromisoformat(g[k]) for k in ("start", "bo3_start") if k in g)
        ):
            continue
        matched = [(series, m) for series, m in markets if belongs(m, g)]
        for _, m in matched:
            linked.add(m["ticker"])
            tick = m["ticker"]
            books[tick] = {
                "book": get(client, BASE + "/markets/" + tick + "/orderbook"),
                "at": now().isoformat(),
            }
        mult = D(str(infos[SERIES[0]]["fee_multiplier"]))
        tradable = [(series, m) for series, m in matched if now() < scheduled_time(m)]
        rows[mid] = decide(g, model, tradable, infos, books, mult)
        if matched and not tradable:
            rows[mid].update(decision="PASS", reason="original Kalshi kickoff passed")
    roster_hash, roster_changed = roster_check(client)
    # Refuse to record an entry from a long scan, a late book or a game that has begun.
    recent = games
    if books:
        if swiss is None:
            recent = schedule(client)
            reconcile_stage2_openers(client, recent)
        else:
            recent = {**swiss, **playoff_schedule(client)}
        for mid, row in list(rows.items()):
            g = recent.get(mid)
            if (
                not g
                or g["status"] != "upcoming"
                or any(g["score"])
                or g["start"] != row["start"]
                or g.get("bo3_start") != row.get("bo3_start")
                or g["teams"] != row["teams"]
                or g["bo"] != row["bo"]
            ):
                del rows[mid]
    if swiss is None:
        official = official_matches(client, rows)
    else:
        official = {
            mid: {"start": recent[mid]["start"], "status": recent[mid]["status"], "has_score": any(recent[mid]["score"])}
            for mid in rows
        }
    if books:
        exchange_open = trading_open(client)
    at = now()
    rows = {
        mid: row
        for mid, row in rows.items()
        if mid in official
        and official[mid]["status"] == "upcoming"
        and not official[mid]["has_score"]
        and at < datetime.fromisoformat(row["start"])
        and at < datetime.fromisoformat(row.get("bo3_start", row["start"]))
        and at < datetime.fromisoformat(official[mid]["start"])
    }
    cutoffs = {m["ticker"]: scheduled_time(m) for _, m in markets}
    for mid, row in rows.items():
        if row.get("pgl_playoff") or "playoff_id" in official[mid]:
            row["playoff_id"] = official[mid].get("playoff_id", mid)
        stale = any(
            (at - datetime.fromisoformat(books[o["ticker"]]["at"])).total_seconds() > 30
            for o in row["options"]
        )
        if stale:
            row.update(decision="PASS", reason="book snapshot older than 30 seconds")
        if any(at >= cutoffs[o["ticker"]] for o in row["options"]):
            row.update(decision="PASS", reason="original Kalshi kickoff passed")
        if roster_changed:
            row.update(decision="PASS", reason="updated PGL roster sheet requires review")
        if not exchange_open:
            reason = "Kalshi trading is closed" if exchange_open is False else "Kalshi trading status unavailable"
            row.update(decision="PASS", reason=reason, best=None)
        row["usable_close"] = exchange_open is True and not stale and all(
            at < cutoffs[o["ticker"]] for o in row["options"]
        )
    timestamp = at.isoformat()
    unmatched = [m["ticker"] for _, m in markets if m["ticker"] not in linked]
    payload = {
        "at": timestamp,
        "exchange_open": exchange_open,
        "model": model,
        "listed": listings,
        "series": infos,
        "contracts": [m for _, m in markets],
        "books": books,
        "games": games if swiss is None else recent,
        "rows": rows,
        "pgl_matches": official,
        "unmatched": unmatched,
        "roster_changed": roster_changed,
        "roster_hash": roster_hash,
    }
    if swiss is not None:
        payload["schedule_source"] = "pgl_playoffs"
    with db:
        db.execute("BEGIN IMMEDIATE")
        for mid, row in rows.items():
            blob = json.dumps(row)
            db.execute(
                "INSERT OR IGNORE INTO first_forecasts VALUES(?,?,?)", (mid, timestamp, blob)
            )
            previous = db.execute("SELECT at,row FROM entries WHERE match=?", (mid,)).fetchone()
            if previous:
                row["decision"] = "HOLD"
                row["reason"] = "entry previously frozen at " + previous[0]
                row["frozen_entry"] = json.loads(previous[1])["best"]
            elif row["decision"] == "TAKE":
                db.execute("INSERT INTO entries VALUES(?,?,?)", (mid, timestamp, blob))
            soon = (datetime.fromisoformat(row["start"]) - at).total_seconds() <= 1800
            if soon and row["usable_close"]:
                for opt in row["options"]:
                    if opt["liquid_mid_c"] is not None:
                        db.execute(
                            "INSERT OR REPLACE INTO closes VALUES(?,?,?,?,?)",
                            (mid, opt["ticker"], opt["side"], timestamp, opt["liquid_mid_c"]),
                        )
        db.execute("INSERT INTO scans VALUES(?,?)", (timestamp, pack(payload)))
    return payload


def grade(db, client):
    for mid, raw in db.execute(
        "SELECT match,row FROM entries WHERE match NOT IN (SELECT match FROM grades)"
    ).fetchall():
        opt = json.loads(raw)["best"]
        m = get(client, BASE + "/markets/" + opt["ticker"])["market"]
        if m["status"] not in ("finalized", "settled"):
            continue
        payout = m.get("settlement_value_dollars")
        if payout is None:
            payout = {"yes": "1", "no": "0"}.get(m.get("result"))
        if payout is None:
            continue
        v = D(str(payout))
        if not 0 <= v <= 1:
            raise ValueError("Invalid exchange settlement")
        if opt["side"] == "no":
            v = 1 - v
        pnl = float(v * SIZE - D(str(opt["execution"]["debit_usd"])))
        with db:
            db.execute(
                "INSERT OR IGNORE INTO grades VALUES(?,?,?)",
                (mid, now().isoformat(), json.dumps({"market": m, "pnl": pnl})),
            )


def rows_from(db, table):
    return {i: json.loads(row) for i, row in db.execute(f"SELECT match,row FROM {table}")}


def report(db, snap):
    first = rows_from(db, "first_forecasts")
    entries = rows_from(db, "entries")
    grades = {i: json.loads(raw) for i, raw in db.execute("SELECT match,raw FROM grades")}
    brier = []
    losses = []
    labels = []
    pnl = []
    clv = []
    for mid, row in first.items():
        g = snap["games"].get(mid)
        side = row["teams"][0]
        if (
            not g
            or g["status"] != "finished"
            or g["winner"] not in row["teams"]
            or set(g["teams"]) != set(row["teams"])
        ):
            continue
        p = row["fair"][side]["p"]
        y = int(side == g["winner"])
        if any(x == 0 for x in g["score"]) and max(g["score"]) == 0:
            continue
        brier.append((y - p) ** 2)
        losses.append(-np.log(p if y else 1 - p))
        labels.append((p, y))
    tickets = []
    settled_days = {}
    for mid, row in entries.items():
        opt = row["best"]
        close = db.execute(
            """SELECT at,mid FROM closes WHERE match=? AND ticker=? AND side=?
               AND at NOT IN (SELECT at FROM excluded_close_scans)""",
            (mid, opt["ticker"], opt["side"]),
        ).fetchone()
        # A pre-start mark is final only once that match has begun.
        current = snap["games"].get(mid)
        if current is None or current["status"] == "upcoming":
            close = None
        if close:
            cutoff = datetime.fromisoformat(current["start"])
            if not cutoff - timedelta(minutes=30) <= datetime.fromisoformat(close[0]) < cutoff:
                close = None
        edge = close[1] - opt["execution"]["debit_usd"] * 100 / SIZE if close else None
        if edge is not None:
            clv.append(edge)
        profit = grades.get(mid, {}).get("pnl")
        if profit is not None:
            pnl.append(profit)
            day = row["start"][:10]
            settled_days.setdefault(day, []).append(profit)
        tickets.append(
            {
                "match": mid,
                "team": opt["team"],
                "ticker": opt["ticker"],
                "side": opt["side"],
                "entry": opt["execution"],
                "close_at": close[0] if close else None,
                "closing_mid_c": close[1] if close else None,
                "clv_net_c": edge,
                "settled_pnl": profit,
            }
        )
    bins = []
    for lower in range(0, 100, 10):
        vals = [(p, y) for p, y in labels if lower <= p * 100 < lower + 10]
        if vals:
            bins.append(
                {
                    "from_pct": lower,
                    "n": len(vals),
                    "mean_forecast": float(np.mean([p for p, _ in vals])),
                    "observed": float(np.mean([y for _, y in vals])),
                }
            )
    # A match-day block preserves dependence among same-day picks. Small samples stay unscored.
    profit_interval = None
    if len(settled_days) >= 5:
        days = list(settled_days.values())
        day_counts = np.array([len(values) for values in days])
        day_pnl = np.array([sum(values) for values in days])
        weights = np.random.default_rng(20261120).multinomial(
            len(days), np.ones(len(days)) / len(days), size=5000
        )
        profit_interval = list(
            np.quantile((weights @ day_pnl) / (weights @ day_counts), [0.025, 0.975])
        )
    missed = [
        mid for mid, g in snap["games"].items() if g["status"] == "finished" and mid not in first
    ]
    return {
        "unique_matches": len(first),
        "ever_taken": len(entries),
        "never_taken": len(first) - len(entries),
        "finished_without_pregame": missed,
        "settled_match_days": len(settled_days),
        "mean_pnl_per_entry_day_bootstrap95": profit_interval,
        "settled_entries": len(pnl),
        "realized_net_usd": round(sum(pnl), 4),
        "n_scored": len(losses),
        "brier": float(np.mean(brier)) if brier else None,
        "log_loss": float(np.mean(losses)) if losses else None,
        "calibration": bins,
        "clv_n": len(clv),
        "avg_clv_net_c": float(np.mean(clv)) if clv else None,
        "entries": tickets,
    }


def display(n):
    return {
        "Ninjas in Pyjamas": "NIP",
        "PARIVISION": "PVISION",
        "BC.Game": "GOSH",
        "BETBOOM": "BB TEAM",
        "1win": "The One",
    }.get(n, n)


def sheet(snap, stats):
    lines = [
        "# Singapore Major · Kalshi paper decisions",
        "",
        f"Observed {snap['at']}. Ten contracts per match.",
        "",
        "| Match | Fair win probability and stress range, first team | Whole-cent buy ceilings, first / second | Paper decision |",
        "|---|---:|---:|---|",
    ]
    if snap.get("schedule_source") == "pgl_playoffs":
        lines[4:4] = ["Fixtures are verified against PGL’s playoff feed.", ""]
    for row in sorted(snap["rows"].values(), key=lambda r: (r["start"], r["teams"][0])):
        a, b = row["teams"]
        f = row["fair"][a]
        lim = row["limits_c"]
        opt = row.get("frozen_entry") if row["decision"] == "HOLD" else row["best"]
        action = f"{row['decision']} · {row['reason']}"
        if opt:
            cost = opt["execution"]
            action += (
                f" · {display(opt['team'])} to win ({opt['side'].upper()} on {opt['ticker']})"
                f" at {cost['ask_c']:.2f}¢ × {cost['qty']}, fee ${cost['fee_usd']:.3f},"
                f" net EV {opt['net_c']:+.2f}¢/contract"
            )
        elif row["options"] and snap.get("exchange_open", True):
            depth = max(o["available"] for o in row["options"])
            action += f" · up to {depth:g} contracts displayed on one side"
        lines.append(
            f"| {display(a)} vs {display(b)} | {f['p']:.1%} ({f['low']:.1%}–{f['high']:.1%}) | {lim[a]}¢ / {lim[b]}¢ | {action} |"
        )
    lines += [
        "",
        (
            f"{stats['unique_matches']} unique matches logged. {stats['ever_taken']} paper entries. "
            f"{stats['settled_entries']} settled. Realized paper P&L ${stats['realized_net_usd']:.2f}."
        ),
        "",
        f"{stats['n_scored']} matches scored for calibration. {stats['clv_n']} entries have a liquid closing comparison.",
    ]
    if stats["finished_without_pregame"]:
        lines.append(
            f"{len(stats['finished_without_pregame'])} completed fixtures had no observed pre-match decision."
        )
    if stats["n_scored"]:
        lines.append(f"Brier {stats['brier']:.4f}. Log loss {stats['log_loss']:.4f}.")
    if stats["clv_n"]:
        lines.append(
            f"Mean closing midpoint advantage over all-in entry {stats['avg_clv_net_c']:+.2f}¢ per contract."
        )
    if snap.get("roster_changed"):
        lines += ["", "PGL’s roster publication changed. Review it before taking a paper position."]
    if snap["unmatched"]:
        lines += [
            "",
            "Unmatched Singapore contracts require fixture/terms review: "
            + ", ".join(snap["unmatched"]),
        ]
    return "\n".join(lines) + "\n"


def publish(path, text):
    from tempfile import NamedTemporaryFile

    with NamedTemporaryFile(dir=path.parent, delete=False, mode="w", encoding="utf8") as f:
        f.write(text)
    Path(f.name).replace(path)


def main():
    with (
        sqlite3.connect(LEDGER, timeout=45) as db,
        httpx.Client(timeout=20, follow_redirects=True) as client,
    ):
        initialize(db)
        snap = scan(db, client)
        grade(db, client)
        stats = report(db, snap)
        text = sheet(snap, stats)
        publish(HERE / "latest.md", text)
        publish(HERE / "performance.json", json.dumps(stats, indent=2) + "\n")
        # Preserve the first publication separately for reproduction and post-event auditing.
        first = db.execute("SELECT payload FROM scans ORDER BY at LIMIT 1").fetchone()[0]
        frozen = HERE / "opening-snapshot.json.gz"
        if not frozen.exists():
            with frozen.open("xb") as f:
                f.write(first)
        print(text)
        print("Catalog counts:", {k: len(v) for k, v in snap["listed"].items()})


if __name__ == "__main__":
    main()
