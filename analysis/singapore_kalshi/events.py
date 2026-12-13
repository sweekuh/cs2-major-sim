"""Observe PGL's public scoreboard and journal actual tournament transitions."""

import json
import sqlite3
from datetime import datetime
from hashlib import sha256

from .model import POINTS, name
from .paper import PGL, now, pgl_start


def arena_name(arena):
    return {"de_dust 2": "de_dust2", "de_dust ii": "de_dust2"}.get(arena, arena)


def comparable_maps(maps):
    return [{**game, "map": arena_name(game["map"])} for game in maps]


def final_round_score(x, y):
    hi, lo = max(x, y), min(x, y)
    return (hi == 13 and 0 <= lo <= 11) or (
        hi >= 16 and (hi - 16) % 3 == 0 and 2 <= hi - lo <= 4
    )


def normalize(stage, m):
    if not m["leftTeam"] or not m["rightTeam"]:
        if m["status"] != "upcoming":
            raise ValueError("Missing team in a started PGL fixture")
        return None
    sides = [name(m[k]) for k in ("leftTeam", "rightTeam")]
    teams = sorted(sides)
    if len(set(teams)) != 2 or set(teams) - POINTS.keys():
        raise ValueError("Unrecognized PGL participants")
    status = m["status"]
    if status not in ("upcoming", "live", "end"):
        raise ValueError("Unrecognized PGL game status")
    bo = {"BO1": 1, "BO3": 3, "BO5": 5}[m["format"]]
    score = [m["leftScore"], m["rightScore"]]
    if sides != teams:
        score.reverse()
    maps, next_rounds = [], False
    for i, game in enumerate(m["maps"], 1):
        rounds = [game["leftScore"], game["rightScore"]]
        if not any(rounds):
            continue
        order = [name(game[k]) for k in ("leftTeam", "rightTeam")]
        if set(order) != set(teams) or any(type(v) is not int or v < 0 for v in rounds):
            raise ValueError("Unrecognized PGL map scoreboard")
        if order != teams:
            rounds.reverse()
        if not game["map"] or not final_round_score(*rounds) or i != len(maps) + 1 or i > sum(score):
            next_rounds = True
            continue
        maps.append(
            {
                "number": i,
                "map": arena_name(game["map"]),
                "rounds": rounds,
                "winner": teams[rounds.index(max(rounds))],
            }
        )
    tally = [sum(g["winner"] == t for g in maps) for t in teams]
    valid = (
        tally == score
        and (status != "upcoming" or not any(score))
        and max(score) <= bo // 2 + 1
        and (status == "end") == (max(score) == bo // 2 + 1)
        and min(score) < bo // 2 + 1
    )
    return {
        "fixture": f"{stage}/{'/'.join(teams)}",
        "stage": stage,
        "teams": teams,
        "bo": bo,
        "start": pgl_start(m).isoformat(),
        "status": status,
        "score": score,
        "maps": maps,
        "consistent": valid,
        "next_rounds": next_rounds,
        "round": m["round"].strip(),
    }


def stage_rows(client, stage):
    route = "playoffsEndpoint" if stage == 4 else "groupStageEndpoint"
    response = client.get(
        PGL + route,
        params={} if stage == 4 else {"stage": stage},
        headers={"Cache-Control": "no-cache"},
    )
    response.raise_for_status()
    rows = response.json()
    if len(rows) != (8 if stage == 4 else 33):
        raise ValueError("PGL stage format changed")
    matches = [g for r in rows if (g := normalize(stage, r))]
    if len({g["fixture"] for g in matches}) != len(matches):
        raise ValueError("Ambiguous PGL fixture in stage")
    return matches, response.headers.get("x-updated-at")


def open_journal(path):
    db = sqlite3.connect(path, timeout=15)
    db.row_factory = sqlite3.Row
    return db


def init_journal(db):
    db.executescript("""
        PRAGMA journal_mode=WAL;
        CREATE TABLE IF NOT EXISTS fixtures(key TEXT PRIMARY KEY, payload TEXT, seen REAL, disputed INTEGER);
        CREATE TABLE IF NOT EXISTS events(id TEXT PRIMARY KEY, kind TEXT, payload TEXT, received INTEGER DEFAULT 0,
            discord TEXT, decision TEXT, simulation INTEGER DEFAULT 0);
        CREATE TABLE IF NOT EXISTS health(key TEXT PRIMARY KEY,value TEXT);
        CREATE TABLE IF NOT EXISTS attempts(id TEXT PRIMARY KEY, retry_at REAL, n INTEGER);
        CREATE TABLE IF NOT EXISTS discord_attempts(id TEXT PRIMARY KEY, started REAL, receipt TEXT);
        CREATE TABLE IF NOT EXISTS map_quotes(event_id TEXT, at TEXT, ticker TEXT, side TEXT, evidence TEXT);
    """)


def record(db, rows, published, observed):
    """Advance the scoreboard and its outbox atomically, without replaying startup history."""
    inserted = []
    with db:
        db.execute("BEGIN IMMEDIATE")
        baseline = (
            db.execute("SELECT 1 FROM health WHERE key='poll'").fetchone() is None
        )
        for current in rows:
            key = current["fixture"]
            prev = db.execute("SELECT * FROM fixtures WHERE key=?", (key,)).fetchone()
            old = json.loads(prev["payload"]) if prev else None
            old_maps = old["maps"] if old else []
            same_prefix = comparable_maps(current["maps"][: len(old_maps)]) == comparable_maps(old_maps)
            disputed = bool(
                prev
                and (
                    prev["disputed"]
                    or not same_prefix
                    or any(a > b for a, b in zip(old["score"], current["score"]))
                    or (old["status"] == "end" and current["status"] != "end")
                )
            )
            timely = bool(
                prev
                and 0 <= observed - prev["seen"] <= 35
                and same_prefix
                and not disputed
            )
            changes = []
            if not baseline:
                if current["consistent"] and current["status"] in ("live", "end") and (
                    not old or old["status"] == "upcoming"
                ):
                    changes.append(("game_start", 0))
                if current["consistent"]:
                    changes.extend(
                        ("map_end", g["number"]) for g in current["maps"][len(old_maps) :]
                    )
                    if current["status"] == "end" and (
                        not old or old["status"] != "end" or not old["consistent"]
                        or old["score"] != current["score"]
                    ):
                        changes.append(("game_finish", 0))
                    elif current["status"] == "live" and old and old["status"] == "end":
                        changes.append(("result_correction", 0))
                    elif current["status"] == "end" and not same_prefix:
                        changes.append(("result_correction", 0))
            for kind, number in changes:
                eid = sha256(f"pgl-sg26/{key}/{kind}/{number}".encode()).hexdigest()
                if kind in ("game_start", "map_end"):
                    prior = db.execute("SELECT payload FROM events WHERE id=?", (eid,)).fetchone()
                    if prior:
                        earlier = json.loads(prior["payload"])
                        if (
                            not earlier["consistent"]
                            or earlier["status"] == "upcoming"
                            or any(not game["map"] for game in earlier["maps"])
                        ):
                            eid = sha256(f"{eid}/verified".encode()).hexdigest()
                if kind in ("game_finish", "result_correction"):
                    prior = db.execute(
                        """SELECT id,payload FROM events
                           WHERE kind IN ('game_finish','result_correction')
                           AND json_extract(payload,'$.fixture')=? ORDER BY rowid DESC LIMIT 1""",
                        (key,),
                    ).fetchone()
                    if kind == "result_correction" and not prior:
                        continue  # The inconsistent finish was never announced.
                    if prior:
                        announced = json.loads(prior["payload"])
                        if (
                            announced["consistent"]
                            and announced["status"] == current["status"]
                            and announced["score"] == current["score"]
                            and comparable_maps(announced["maps"]) == comparable_maps(current["maps"])
                        ):
                            continue
                        eid = sha256(f"{eid}/{prior['id']}/{current['score']}".encode()).hexdigest()
                payload = dict(
                    **current,
                    id=eid,
                    kind=kind,
                    number=number,
                    observed=observed,
                    published=published[current["stage"]],
                    disputed=disputed,
                    timely=timely
                    and len(current["maps"]) - len(old_maps) <= 1
                    and (kind != "game_start" or current["status"] == "live"),
                )
                if db.execute(
                    "INSERT OR IGNORE INTO events(id,kind,payload) VALUES(?,?,?)",
                    (eid, kind, json.dumps(payload)),
                ).rowcount:
                    inserted.append(eid)
            db.execute(
                "INSERT OR REPLACE INTO fixtures VALUES(?,?,?,?)",
                (key, json.dumps(current), observed, disputed),
            )
        db.execute("INSERT OR REPLACE INTO health VALUES('poll',?)", (str(observed),))
    return inserted


def break_open(event, current, published):
    """Fresh, observed map break on the unchanged official scoreboard."""
    at = now().timestamp()
    if not published or not event.get("published"):
        return False
    stamp = datetime.fromisoformat(event["published"]).timestamp()
    return (
        event["kind"] == "map_end"
        and event["timely"]
        and not event["disputed"]
        and event["bo"] in (3, 5)
        and current["consistent"]
        and current["status"] == "live"
        and 0 <= at - event["observed"] <= 90
        and -2 <= at - stamp <= 90
        and stamp <= datetime.fromisoformat(published).timestamp() <= at + 2
        and current["fixture"] == event["fixture"]
        and current["bo"] == event["bo"]
        and current["start"] == event["start"]
        and current["score"] == event["score"]
        and comparable_maps(current["maps"]) == comparable_maps(event["maps"])
        and not current["next_rounds"]
        and event["number"] == len(current["maps"])
        and max(current["score"]) < current["bo"] // 2 + 1
    )
