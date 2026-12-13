"""Archive public score and Kalshi observations on one clock for selected BO3s."""

import argparse
import gzip
import json
import sqlite3
import time
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from datetime import datetime, timedelta

import httpx

from ..events import normalize
from ..live import EVENTS
from ..model import HERE, name
from ..paper import BASE, PGL, belongs, catalog, get, pgl_stage
from .break_books import STATE, readonly


FROZEN = "2026-11-26T16:10:05.786699+00:00"
# Over 2.5 Maps contracts verified against PGL's three scheduled BO3s.
TOTAL_MAPS = {
    "134396": "KXCS2TOTALMAPS-26NOV270100HEROLVG-3",
    "134397": "KXCS2TOTALMAPS-26NOV270330WCIMP-3",
    "134398": "KXCS2TOTALMAPS-26NOV270600100TM80-3",
}
END = datetime.fromisoformat("2026-11-27T18:00:00+00:00").timestamp()
FILE = STATE / "round5-timing.sqlite3"
STAGE2_FROZEN = "2026-11-29T21:48:20.592075+00:00"
STAGE2_TOTAL_MAPS = {
    "134423": "KXCS2TOTALMAPS-26NOV300100MIBRTL-3",
    "134424": "KXCS2TOTALMAPS-26NOV300100NEMIONE-3",
    "134425": "KXCS2TOTALMAPS-26NOV300330EFFLY-3",
}
STAGE2_END = datetime.fromisoformat("2026-11-30T13:00:00+00:00").timestamp()
STAGE2_ROUND5_FROZEN = "2026-11-30T15:55:15.672877+00:00"
STAGE2_ROUND5_TOTAL_MAPS = {
    "134429": "KXCS2TOTALMAPS-26DEC010100MIBRNEMI-3",
    "134430": "KXCS2TOTALMAPS-26DEC010600NAVIMGLZ-3",
    "134431": "KXCS2TOTALMAPS-26DEC010330FLY100T-3",
}
STAGE2_ROUND5_END = datetime.fromisoformat("2026-12-01T18:00:00+00:00").timestamp()
STAGE3_OPENING_FROZEN = "2026-12-01T23:10:41.197956+00:00"
STAGE3_OPENING_TOTAL_MAPS = {
    "134439": "KXCS2TOTALMAPS-26DEC020400NAVILGC-3",
    "134435": "KXCS2TOTALMAPS-26DEC020630NIPFURIA-3",
    "134434": "KXCS2TOTALMAPS-26DEC0206301WINAUR-3",
}
STAGE3_FIRST_SLOT_FUTURES = {
    "134437": ("BB", "NEMI"),
    "134438": ("FAL", "100T"),
}
STAGE3_OPENING_END = datetime.fromisoformat("2026-12-02T16:00:00+00:00").timestamp()
STAGE3_ROUND2_FROZEN = "2026-12-02T15:42:07.514790+00:00"
STAGE3_ROUND2_END = datetime.fromisoformat("2026-12-03T18:00:00+00:00").timestamp()
STAGE3_ROUND3_FROZEN = "2026-12-03T17:27:16.650531+00:00"
STAGE3_ROUND3_END = datetime.fromisoformat("2026-12-04T20:00:00+00:00").timestamp()
STAGE3_ROUND3_TOTAL_MAPS = {
    "134450": "KXCS2TOTALMAPS-26DEC040130VITNAVI-3",
    "134453": "KXCS2TOTALMAPS-26DEC040130NIPFAL-3",
    "134454": "KXCS2TOTALMAPS-26DEC040630100TAUR-3",
}
# Two promotion matches and two elimination matches in the official Round 3 draw.
STAGE3_ROUND3_QUALIFIERS = {
    "134448": ("FURIA", "ONE"),
    "134449": ("FUT", "TS"),
    "134454": ("100T", "AUR"),
    "134455": ("AST", "BB"),
}
STAGE3_ROUND4_FROZEN = "2026-12-04T16:30:08.181332+00:00"
STAGE3_ROUND4_END = datetime.fromisoformat("2026-12-05T20:00:00+00:00").timestamp()
STAGE3_ROUND4_QUALIFIERS = {
    "134456": ("BB", "NAVI"),
    "134457": ("G2", "TS"),
    "134458": ("LGC", "NEMI"),
    "134459": ("NIP", "VIT"),
    "134460": ("ONE", "MOUZ"),
    "134461": ("AUR", "FAL"),
}
STAGE3_ROUND5_END = datetime.fromisoformat("2026-12-06T18:00:00+00:00").timestamp()
STAGE3_ROUND5_SYMBOLS = {
    "Ninjas in Pyjamas": "NIP", "Legacy": "LGC", "Natus Vincere": "NAVI",
    "Aurora": "AUR", "MOUZ": "MOUZ", "Spirit": "TS",
}
STAGE3_ROUND5_TOTAL_MAPS = {
    "3/Legacy/Ninjas in Pyjamas": "KXCS2TOTALMAPS-26DEC060100LGCNIP-3",
    "3/Aurora/Natus Vincere": "KXCS2TOTALMAPS-26DEC060330AURNAVI-3",
    "3/MOUZ/Spirit": "KXCS2TOTALMAPS-26DEC060600TSMOUZ-3",
}
QUARTERFINALS_END = datetime.fromisoformat("2026-12-11T20:00:00+00:00").timestamp()


def observe(client, url, params, extract):
    start = time.time()
    try:
        r = client.get(url, params=params, headers={"Cache-Control": "no-cache"})
        received = time.time()
        r.raise_for_status()
        return {"sent": start, "received": received, "date": r.headers.get("date"),
                "updated": r.headers.get("x-updated-at"), "age": r.headers.get("age"),
                "data": extract(r.json())}
    except httpx.HTTPStatusError as exc:
        return {"sent": start, "received": received, "error": str(exc), "http_status": r.status_code}
    except (httpx.HTTPError, KeyError, TypeError, ValueError) as exc:
        return {"sent": start, "received": time.time(), "error": str(exc)}


def game_fields(games, mid):
    rows = games["results"]
    if len(rows) != 3 or {g["number"] for g in rows} != {1, 2, 3} or any(
        str(g["match_id"]) != mid for g in rows
    ):
        raise ValueError("Unexpected Bo3 game IDs or map slots")
    fields = ("id", "number", "status", "map_name", "winner_clan_name", "loser_clan_name",
              "winner_clan_score", "loser_clan_score", "begin_at", "updated_at")
    return [{k: g[k] for k in fields} for g in sorted(rows, key=lambda g: g["number"])]


def confirmed_finish(stage, row, games):
    """Keep recording an apparent final until both feeds agree on the completed maps."""
    try:
        result = normalize(stage, row)
    except ValueError:
        return False
    if not result or not result["consistent"] or result["status"] != "end":
        return False
    finished = [game for game in games if game["status"] == "finished"]
    if len(finished) != len(result["maps"]):
        return False
    dust_aliases = {"de_dust 2": "de_dust2", "de_dust ii": "de_dust2"}
    clan_aliases = {"-vita-": "Vitality", "1w": "1win"}
    for official, game in zip(result["maps"], finished):
        arena = official["map"]
        clan = game["winner_clan_name"] or ""
        if (
            official["number"] != game["number"]
            or dust_aliases.get(arena, arena) != game["map_name"]
            or name(clan_aliases.get(clan.casefold(), clan)) != official["winner"]
            or sorted(official["rounds"]) != [game["loser_clan_score"], game["winner_clan_score"]]
        ):
            return False
    return True


def stage3_decider_fixtures():
    path = STATE / "stage3-round5-official-opening-20261205.json"
    rows = json.loads(path.read_text(encoding="utf-8"))["official"]
    fixtures = {}
    for row in rows:
        teams = sorted(row["teams"])
        fixture = f"3/{'/'.join(teams)}"
        fixtures[fixture] = {"teams": teams, "start": row["kickoff"], "bo": 3}
    if len(rows) != 3 or len(fixtures) != 3 or sorted(
        t for fixture in fixtures.values() for t in fixture["teams"]
    ) != sorted(STAGE3_ROUND5_SYMBOLS):
        raise ValueError("Round 5 research freeze does not cover the official six teams")
    return fixtures


def quarterfinal_fixtures(client):
    fixtures = {}
    for row in pgl_stage(client, 4):
        slot = row["round"].strip().casefold()
        if not slot.startswith("quarter final match "):
            continue
        fixture = normalize(4, row)
        if not fixture or fixture["bo"] != 3 or slot in fixtures:
            raise ValueError("Invalid PGL quarterfinal fixture")
        fixtures[slot] = fixture
    if set(fixtures) != {f"quarter final match {i}" for i in range(1, 5)} or len({
        team for fixture in fixtures.values() for team in fixture["teams"]
    }) != 8:
        raise ValueError("Expected four PGL quarterfinals with eight unique teams")
    return fixtures


def official_finish(stage, row, fixture):
    try:
        result = normalize(stage, row)
    except ValueError:
        return False
    return bool(
        result and result["consistent"] and result["status"] == "end"
        and result["bo"] == fixture["bo"]
        and abs(datetime.fromisoformat(result["start"]) - datetime.fromisoformat(fixture["start"]))
        <= timedelta(minutes=90)
    )


def run(probe=False, stage2_round4=False, stage2_round5=False, stage3_opening=False,
        stage3_round2=False, stage3_round3=False, stage3_round4=False, stage3_round5_pgl=False,
        playoff_quarterfinals=False):
    qualifier_symbols = {}
    pgl_only = stage3_round5_pgl or playoff_quarterfinals
    if playoff_quarterfinals:
        totals, end = {}, QUARTERFINALS_END
        path = STATE / "playoff-quarterfinals-pgl-timing.sqlite3"
        stage, round_prefix = 4, "quarter final match "
        with httpx.Client(timeout=8) as client:
            fixtures = quarterfinal_fixtures(client)
    elif stage3_round5_pgl:
        totals, end = STAGE3_ROUND5_TOTAL_MAPS, STAGE3_ROUND5_END
        path = STATE / "stage3-round5-pgl-timing.sqlite3"
        stage, round_prefix = 3, "round 5"
        fixtures = stage3_decider_fixtures()
        qualifier_symbols = {
            mid: tuple(STAGE3_ROUND5_SYMBOLS[t] for t in fixture["teams"])
            for mid, fixture in fixtures.items()
        }
    elif stage3_round4:
        frozen, totals, end = STAGE3_ROUND4_FROZEN, {}, STAGE3_ROUND4_END
        path = STATE / "stage3-round4-timing.sqlite3"
        stage, round_prefix = 3, "round 4"
        qualifier_symbols = STAGE3_ROUND4_QUALIFIERS
    elif stage3_round3:
        frozen, totals, end = STAGE3_ROUND3_FROZEN, STAGE3_ROUND3_TOTAL_MAPS, STAGE3_ROUND3_END
        path = STATE / "stage3-round3-timing.sqlite3"
        stage, round_prefix = 3, "round 3"
        qualifier_symbols = STAGE3_ROUND3_QUALIFIERS
    elif stage3_round2:
        frozen, totals, end = STAGE3_ROUND2_FROZEN, {}, STAGE3_ROUND2_END
        path = STATE / "stage3-round2-timing.sqlite3"
        stage, round_prefix = 3, "round 2"
    elif stage3_opening:
        frozen, totals, end = STAGE3_OPENING_FROZEN, STAGE3_OPENING_TOTAL_MAPS, STAGE3_OPENING_END
        path = STATE / "stage3-opening-timing.sqlite3"
        stage, round_prefix = 3, "opening round"
    elif stage2_round5:
        frozen, totals, end = STAGE2_ROUND5_FROZEN, STAGE2_ROUND5_TOTAL_MAPS, STAGE2_ROUND5_END
        path = STATE / "stage2-round5-timing.sqlite3"
        stage, round_prefix = 2, "round 5"
    elif stage2_round4:
        frozen, totals, end = STAGE2_FROZEN, STAGE2_TOTAL_MAPS, STAGE2_END
        path = STATE / "stage2-round4-timing.sqlite3"
        stage, round_prefix = 2, "round 4"
    else:
        frozen, totals, end = FROZEN, TOTAL_MAPS, END
        path = FILE
        stage, round_prefix = 1, "round 5"
    if not pgl_only:
        with closing(readonly(HERE / "paper.sqlite3")) as archive:
            raw, = archive.execute("SELECT payload FROM scans WHERE at=?", (frozen,)).fetchone()
        fixtures = json.loads(gzip.decompress(raw))["rows"]
    if totals.keys() - fixtures.keys() or (stage in (1, 2) and
            not stage2_round4 and fixtures.keys() != totals.keys()):
        raise ValueError("Frozen fixture IDs changed")
    if stage == 3:
        expected = {"round 4": 6, "round 5": 3}.get(round_prefix, 8)
        if len(fixtures) != expected or any(row["bo"] != 3 for row in fixtures.values()):
            raise ValueError(f"Expected {expected} Stage 3 best-of-threes")
        if stage3_round4 and fixtures.keys() != qualifier_symbols.keys():
            raise ValueError("Round 4 playoff symbols do not cover the frozen fixtures")
    elif stage in (1, 2):
        fixtures = {mid: fixtures[mid] for mid in totals}
    starts = {mid: datetime.fromisoformat(f["start"]).timestamp() for mid, f in fixtures.items()}
    lead_seconds = 5400 if playoff_quarterfinals else 3600
    pgl_url = PGL + ("playoffsEndpoint" if stage == 4 else "groupStageEndpoint")
    pgl_params = {} if stage == 4 else {"stage": stage}
    with closing(sqlite3.connect(path, timeout=10)) as db, httpx.Client(timeout=5) as client, \
            ThreadPoolExecutor(max_workers=17) as pool:
        db.execute("CREATE TABLE IF NOT EXISTS samples(at REAL PRIMARY KEY, probe INTEGER, payload BLOB)")
        db.execute("CREATE TABLE IF NOT EXISTS finished(mid TEXT PRIMARY KEY)")
        done = {m for m, in db.execute("SELECT mid FROM finished")}
        books, last_catalog, catalog_error = {}, 0.0, None
        title_tickers, title_error = {}, None
        bo3_retry_at = 0.0
        while probe or (time.time() < end and len(done) < len(fixtures)):
            at = time.time()
            active = [mid for mid in fixtures
                      if probe or (mid not in done and at >= starts[mid] - lead_seconds)]
            if not active:
                time.sleep(30)
                continue
            if at - last_catalog >= 120:
                try:
                    _, _, markets = catalog(client)
                    books = {}
                    for mid in fixtures:
                        matching = [m for _, m in markets if belongs(m, fixtures[mid])]
                        quoted_teams = {name(m["yes_sub_title"]) for m in matching}
                        if (len(matching) == 2 and quoted_teams == set(fixtures[mid]["teams"])
                                and len({m["event_ticker"] for m in matching}) == 1):
                            books[mid] = sorted(m["ticker"] for m in matching)
                    catalog_error = None
                except (httpx.HTTPError, KeyError, TypeError, ValueError) as exc:
                    books, catalog_error = {}, str(exc)
                title_error = None
                if playoff_quarterfinals:
                    try:
                        event = EVENTS["champion"]
                        title_tickers = {}
                        for market in get(client, BASE + "/events/" + event)["markets"]:
                            if market["event_ticker"] == event and market["status"] == "active":
                                team = name(market["yes_sub_title"])
                                if team in title_tickers:
                                    raise ValueError(f"Multiple active champion contracts for {team}")
                                title_tickers[team] = market["ticker"]
                    except (httpx.HTTPError, KeyError, TypeError, ValueError) as exc:
                        title_tickers, title_error = {}, str(exc)
                last_catalog = time.time()
            jobs = {"pgl": pool.submit(observe, client, pgl_url, pgl_params,
                                       lambda rows: [r for r in rows if r["round"].strip().casefold().startswith(round_prefix)])}
            jobs["exchange"] = pool.submit(observe, client, BASE + "/exchange/status", {},
                                           lambda r: r["trading_active"])
            futures_tickers = {}
            for mid in active:
                if not pgl_only and at >= bo3_retry_at:
                    jobs[mid] = pool.submit(observe, client, "https://api.bo3.gg/api/v1/games",
                                            {"filter[games.match_id][eq]": mid},
                                            lambda response, m=mid: game_fields(response, m))
                total = totals.get(mid)
                tickers = list(books.get(mid, []))
                if total:
                    jobs[total + "/terms"] = pool.submit(observe, client, BASE + "/markets/" + total,
                                                         {}, lambda r: r["market"])
                    tickers.append(total)
                if stage3_opening and mid in STAGE3_FIRST_SLOT_FUTURES:
                    futures_tickers[mid] = [
                        f"{event}-{sym}"
                        for event in ("KXCS2QUALIFIERS-26PGLSGPO", "KXCS2-PGLSG26")
                        for sym in STAGE3_FIRST_SLOT_FUTURES[mid]
                    ]
                    tickers.extend(futures_tickers[mid])
                if mid in qualifier_symbols:
                    futures_tickers[mid] = [
                        f"KXCS2QUALIFIERS-26PGLSGPO-{symbol}"
                        for symbol in qualifier_symbols[mid]
                    ]
                    if stage3_round5_pgl and "MOUZ" in fixtures[mid]["teams"]:
                        title = "KXCS2-PGLSG26-MOUZ"
                        futures_tickers[mid].append(title)
                        jobs[title + "/terms"] = pool.submit(
                            observe, client, BASE + "/markets/" + title, {}, lambda r: r["market"]
                        )
                    tickers.extend(futures_tickers[mid])
                if playoff_quarterfinals:
                    futures_tickers[mid] = [title_tickers[t] for t in fixtures[mid]["teams"]
                                            if t in title_tickers]
                    for ticker in futures_tickers[mid]:
                        jobs[ticker + "/terms"] = pool.submit(
                            observe, client, BASE + "/markets/" + ticker, {}, lambda r: r["market"]
                        )
                    tickers.extend(futures_tickers[mid])
                for tick in tickers:
                    jobs[tick] = pool.submit(observe, client, BASE + "/markets/" + tick + "/orderbook",
                                             {}, lambda r: r["orderbook_fp"])
            sample = {k: future.result() for k, future in jobs.items()}
            if any(sample.get(mid, {}).get("http_status") == 403 for mid in active):
                bo3_retry_at = time.time() + 60
            for mid in active:
                if pgl_only:
                    sample[mid] = {"error": "No independent map timing in PGL-only research mode"}
                elif mid not in sample:
                    sample[mid] = {"error": "Bo3.gg backoff after HTTP 403", "retry_at": bo3_retry_at}
            sample["tickers"] = {mid: books.get(mid, []) for mid in active}
            sample["total_tickers"] = {mid: totals[mid] for mid in active if mid in totals}
            if futures_tickers:
                sample["futures_tickers"] = futures_tickers
            sample["catalog_error"] = catalog_error
            if playoff_quarterfinals:
                sample["title_catalog_error"] = title_error
            with db:
                db.execute("INSERT INTO samples VALUES(?,?,?)",
                           (at, int(probe), gzip.compress(json.dumps(sample).encode())))
                for row in sample["pgl"].get("data", []):
                    pair = {name(row["leftTeam"]), name(row["rightTeam"])}
                    if row["status"] == "end" and not probe:
                        for mid in active:
                            if set(fixtures[mid]["teams"]) != pair:
                                continue
                            if (stage3_round3 or stage3_round4) and not confirmed_finish(
                                stage, row, sample[mid].get("data", [])
                            ):
                                continue
                            if playoff_quarterfinals and row["round"].strip().casefold() != mid:
                                continue
                            if pgl_only and not official_finish(stage, row, fixtures[mid]):
                                continue
                            db.execute("INSERT OR IGNORE INTO finished VALUES(?)", (mid,))
                            done.add(mid)
            if probe:
                return
            time.sleep(max(0.25, at + 6 - time.time()))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--probe", action="store_true", help="Record one labeled pregame snapshot.")
    stage = parser.add_mutually_exclusive_group()
    stage.add_argument("--stage2-round4", action="store_true", help="Observe the selected Stage 2 Round 4 series.")
    stage.add_argument("--stage2-round5", action="store_true", help="Observe the Stage 2 qualification deciders.")
    stage.add_argument("--stage3-opening", action="store_true", help="Observe the eight Stage 3 opening series.")
    stage.add_argument("--stage3-round2", action="store_true", help="Observe the eight Stage 3 Round 2 series.")
    stage.add_argument("--stage3-round3", action="store_true", help="Observe the eight Stage 3 Round 3 series.")
    stage.add_argument("--stage3-round4", action="store_true", help="Observe the six Stage 3 Round 4 series.")
    stage.add_argument("--stage3-round5-pgl", action="store_true",
                       help="Archive PGL and Kalshi observations for the three Stage 3 deciders.")
    stage.add_argument("--playoff-quarterfinals-pgl", action="store_true",
                       help="Archive PGL and Kalshi observations for the four quarterfinals.")
    args = parser.parse_args()
    run(args.probe, args.stage2_round4, args.stage2_round5, args.stage3_opening,
        args.stage3_round2, args.stage3_round3, args.stage3_round4, args.stage3_round5_pgl,
        args.playoff_quarterfinals_pgl)
