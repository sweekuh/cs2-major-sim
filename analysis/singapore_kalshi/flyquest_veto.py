"""Observe the Singapore Stage 2 FlyQuest rematch and reprice its confirmed veto."""

import hashlib
import json
import math
import subprocess
import sys
import time
from datetime import datetime, timedelta
from email.utils import parsedate_to_datetime
from functools import lru_cache

import httpx

from engine.probs import p_map

from . import trade
from .events import normalize, open_journal
from .inplay import fitted_prior
from .model import HERE, ROOT, D, forecast, name, order_cost
from .paper import BASE, MATCHES, PGL, belongs, now
from .veto_order import veto

MID = 134425
RISK = f"fixture-{MID}"
TEAMS = ["FlyQuest", "Eternal Fire"]
EVENT = "KXCS2GAME-26NOV300330EFFLY"


@lru_cache(maxsize=1)
def model_card():
    card = json.loads((HERE / "review/flyquest_round4_maps.json").read_text())
    if card["match_id"] != MID or card["teams"] != TEAMS or len(card["maps"]) != 7:
        raise ValueError("Unexpected FlyQuest model card")
    return card


def fresh(client, url, **params):
    response = client.get(
        url,
        params={**params, "_": time.time_ns()},
        headers={"Cache-Control": "no-cache"},
    )
    response.raise_for_status()
    stamp = parsedate_to_datetime(response.headers["date"])
    if abs((now() - stamp).total_seconds()) > 10:
        raise ValueError("Stale fixture or quote")
    return response.json(), stamp


def fixture(client):
    rows, _ = fresh(client, PGL + "groupStageEndpoint", stage=2)
    official = [
        r
        for r in rows
        if {name(r[k]) for k in ("leftTeam", "rightTeam")} == set(TEAMS)
        and r["round"].strip().lower() == "round 4"
    ]
    data, _ = fresh(
        client,
        MATCHES,
        **{"filter[matches.id][eq]": MID, "with": "teams,games,match_maps"},
    )
    if len(official) != 1 or data["total"]["count"] != 1 or len(data["results"]) != 1:
        raise ValueError("FlyQuest rematch cannot be uniquely identified")
    return fixture_state(official[0], data["results"][0])


def fixture_state(raw, bo3):
    g = normalize(2, raw)
    names = [name(bo3[k]["name"]) for k in ("team1", "team2")]
    start = datetime.fromisoformat(g["start"])
    other_start = datetime.fromisoformat(bo3["start_date"])
    if (
        bo3["id"] != MID
        or bo3["tournament_id"] != 6268
        or set(names) != set(TEAMS)
        or bo3["bo_type"] != 3
        or g["bo"] != 3
        or abs(start - other_start) > timedelta(minutes=90)
    ):
        raise ValueError("FlyQuest fixture identity differs between feeds")
    official = [m.get("map") or None for m in raw["maps"]]
    games = sorted(bo3["games"], key=lambda m: m["number"])
    if (
        len(official) != 3
        or [m["number"] for m in games] != [1, 2, 3]
        or any(m["match_id"] != MID for m in games)
    ):
        raise ValueError("Unexpected best-of-three map slots")
    secondary = [m.get("map_name") for m in games]
    by_id = dict(zip((bo3["team1_id"], bo3["team2_id"]), names))
    valid = set(model_card()["maps"])
    actions = []
    chosen = [None] * 3
    invalid = False
    seen = set()
    expected = [2, 2, 1, 1, 2, 2, 3]
    for i, row in enumerate(
        sorted(bo3.get("match_maps") or [], key=lambda r: r["order"])
    ):
        arena = (row.get("maps") or {}).get("map_name")
        if not arena:
            break
        owner = by_id.get(row.get("team_id"))
        if (
            i >= 7
            or row["order"] != i + 1
            or row.get("match_id") != MID
            or row.get("choice_type") != expected[i]
            or arena not in valid
            or arena in seen
            or (i < 6 and owner is None)
            or (i == 6 and row.get("team_id") is not None)
        ):
            invalid = True
            break
        seen.add(arena)
        action = {1: "pick", 2: "ban", 3: "decider"}[expected[i]]
        actions.append([action, arena, owner])
        if i in (2, 3, 6):
            chosen[{2: 0, 3: 1, 6: 2}[i]] = arena
    picks = veto(bo3) if len(actions) == 7 and not invalid else None
    if len(actions) == 7 and not picks:
        invalid = True
    banned = {m for action, m, _ in actions if action == "ban"}
    conflict = (
        invalid
        or bool(banned.intersection(official + secondary))
        or any(
            len({x for x in group if x}) > 1
            for group in zip(official, secondary, chosen)
        )
    )
    observed = [a or b or c for a, b, c in zip(official, secondary, chosen)]
    confirmed = (
        not conflict
        and len(set(official)) == 3
        and all(a in valid for a in official)
        and all(a in (b, c) for a, b, c in zip(official, secondary, chosen))
    )
    owners = [by_id.get(p) for _, p in picks] if picks and confirmed else []
    official_score = [g["score"][g["teams"].index(t)] for t in TEAMS]
    other_score = [bo3[f"team{names.index(t) + 1}_score"] for t in TEAMS]
    pregame = (
        g["status"] == bo3["status"] == "upcoming"
        and official_score == other_score == [0, 0]
        and g["consistent"]
        and not g["next_rounds"]
        and all(
            m["status"] == "upcoming"
            and not m.get("begin_at")
            and not m.get("rounds_count")
            for m in games
        )
    )
    played = sum(official_score)
    between = (
        g["status"] == "live"
        and bo3["status"] == "current"
        and 0 < played < 3
        and max(official_score) < 2
        and not g["next_rounds"]
        and bo3.get("live_coverage")
        and all(m["status"] == "finished" for m in games[:played])
        and all(
            m["status"] == "upcoming"
            and not m.get("begin_at")
            and not m.get("rounds_count")
            for m in games[played:]
        )
    )
    finished = (
        g["status"] == "end"
        and g["consistent"]
        and bo3["status"] == "finished"
        and official_score == other_score
        and max(official_score) == 2
        and by_id.get(bo3.get("winner_team_id")) == TEAMS[official_score.index(2)]
    )
    return {
        "order": observed,
        "pgl_order": official,
        "bo3_order": secondary,
        "bo3_picks": chosen,
        "actions": actions,
        "confirmed": confirmed,
        "conflict": conflict,
        "owners": owners,
        "score": official_score,
        "consistent": g["consistent"] and official_score == other_score,
        "status": g["status"],
        "pregame": pregame,
        "between": bool(between),
        "finished": finished,
        "starts": [start.isoformat(), other_start.isoformat()],
    }


def series(maps, score):
    """First to two maps, using a separate probability for each unplayed map."""
    a, b = score
    if a == 2 or b == 2:
        return float(a == 2)
    p = maps[a + b]
    return p * series(maps, (a + 1, b)) + (1 - p) * series(maps, (a, b + 1))


def values(state):
    if (
        not state["confirmed"]
        or not state["consistent"]
        or not (state["pregame"] or state["between"] or state["finished"])
    ):
        return None
    card = model_card()
    order, score = state["order"], state["score"]
    base = p_map(*card["points"], card["spread"])
    prior = forecast(*TEAMS, 1, fitted_prior())

    def logit(p):
        return math.log(p / (1 - p))

    offsets = [logit(card["maps"][m]["full"]) - logit(base) for m in order]
    values = [
        series([1 / (1 + math.exp(-logit(p) - w * o)) for o in offsets], score)
        for p in (prior["low"], base, prior["high"])
        for w in (0, 0.5, 1)
    ]
    central = series([card["maps"][m]["half"] for m in order], score)
    return central, min(values), max(values)


def guard(client, candidate, event):
    state = fixture(client)
    probs = values(state)
    if not probs or state["conflict"]:
        return None
    if event is None:
        if not state["pregame"] or min(
            map(datetime.fromisoformat, state["starts"])
        ) <= now() + timedelta(minutes=2):
            return None
    else:
        score = [event["score"][event["teams"].index(t)] for t in TEAMS]
        if (
            not state["between"]
            or state["score"] != score
            or [m["map"] for m in event["maps"]] != state["order"][: sum(score)]
        ):
            return None
    winner = candidate.get("series_winner", candidate["team"])
    floor = probs[1] if winner == TEAMS[0] else 1 - probs[2]
    return {
        "state": state,
        "flyquest_fair": probs,
        "floor": min(candidate["floor"], floor),
    }


def books(client, state):
    data, _ = fresh(client, BASE + "/events/" + EVENT)
    info, _ = fresh(client, BASE + "/series/KXCS2GAME")
    if (
        info["series"]["fee_type"] not in ("quadratic", "quadratic_with_maker_fees")
        or D(str(info["series"]["fee_multiplier"])) != 1
    ):
        raise ValueError("Unreviewed match fee schedule")
    results = []
    started = {"teams": TEAMS, "start": state["starts"][0]}
    for m in data["markets"]:
        if (
            m["status"] != "active"
            or m["event_ticker"] != EVENT
            or not belongs(m, started)
        ):
            continue
        book, at = fresh(client, BASE + "/markets/" + m["ticker"] + "/orderbook")
        for side, other, same in (
            ("yes", "no_dollars", "yes_dollars"),
            ("no", "yes_dollars", "no_dollars"),
        ):
            bid = max(
                (D(p) for p, q in book["orderbook_fp"].get(same) or [] if D(q) >= 1),
                default=None,
            )
            levels = [
                (D(p), D(q))
                for p, q in book["orderbook_fp"].get(other) or []
                if D(q) >= 1
            ]
            if not levels or bid is None:
                continue
            price, qty = max(levels)
            ask = 1 - price
            if not 0 <= ask - bid <= D(".05"):
                continue
            team = name(m["yes_sub_title"])
            if side == "no":
                team = next(t for t in TEAMS if t != team)
            # Production IOC limits are rounded up to a whole cent.
            limit = D(trade.money_c(ask)) / 100
            cost = order_cost([(limit, D(1))], D(1))[1]
            results.append(
                {
                    "ticker": m["ticker"],
                    "side": side,
                    "team": team,
                    "ask": float(ask),
                    "qty": float(qty),
                    "cost": float(cost),
                    "at": at.isoformat(),
                }
            )
    return results


def step(db, client):
    db.execute(
        "CREATE TABLE IF NOT EXISTS flyquest_veto(at TEXT NOT NULL,state TEXT,quotes TEXT,fair TEXT)"
    )
    db.execute(
        "CREATE TABLE IF NOT EXISTS bet_notices(id TEXT PRIMARY KEY, body TEXT NOT NULL)"
    )
    last = db.execute(
        "SELECT state FROM flyquest_veto ORDER BY rowid DESC LIMIT 1"
    ).fetchone()
    prev = json.loads(last[0]) if last else {}
    if prev.get("finished"):
        return 3600
    state = fixture(client)
    minutes = (
        min(map(datetime.fromisoformat, state["starts"])) - now()
    ).total_seconds() / 60
    final = state["finished"]
    probs = values(state)
    try:
        offers = books(client, state) if not final else []
        book_error = ""
    except (httpx.HTTPError, ValueError, KeyError) as exc:
        offers = []
        book_error = type(exc).__name__
    with db:
        db.execute(
            "INSERT OR REPLACE INTO health VALUES('flyquest_book_error',?)",
            (book_error,),
        )
    if (
        (any(state["order"]) or state["actions"])
        and not final
        and offers
        and fixture(client) != state
    ):
        return 1
    at = now().isoformat()
    changed = any(
        state.get(k) != prev.get(k)
        for k in (
            "order",
            "owners",
            "actions",
            "confirmed",
            "conflict",
            "score",
            "finished",
        )
    ) or (state["between"] and not prev.get("between"))
    notice = None
    if changed and (
        any(state["order"])
        or state["actions"]
        or state["conflict"]
        or final
        or prev.get("confirmed")
    ):
        label = "Confirmed veto" if state["confirmed"] else "Provisional map order"
        if state["conflict"]:
            label = "Veto feeds disagree"
        if prev.get("confirmed") and not state["confirmed"] and not state["conflict"]:
            label = "Previously confirmed veto withdrawn"
        if final:
            label = "Final score"
        elif state["between"] and state["confirmed"]:
            label = "Confirmed map break"
        names = [m.removeprefix("de_") if m else "pending" for m in state["order"]]
        for i, owner in enumerate(state["owners"]):
            if owner:
                names[i] += " (" + owner + " pick)"
        msg = f"{label} · FlyQuest vs Eternal Fire · {at[11:19]} UTC.\n" + " / ".join(
            names
        )
        msg += f" · series {state['score'][0]}–{state['score'][1]}."
        if state["actions"] and state["actions"] != prev.get("actions"):
            msg += "\n" + " · ".join(
                f"{owner or 'Remaining map'} {action} {arena.removeprefix('de_')}"
                for action, arena, owner in state["actions"]
            )
        if probs and not final:
            msg += f" FlyQuest model {probs[0]:.1%} (stress {probs[1]:.1%}–{probs[2]:.1%})."
        for t in TEAMS:
            q = min(
                (q for q in offers if q["team"] == t),
                key=lambda q: q["cost"],
                default=None,
            )
            if q:
                msg += f"\n{t} {q['side'].upper()} on {q['ticker']}: {100 * q['cost']:.0f}¢ for one including fees."
        notice = "**WATCH · PGL Singapore Major**\n" + msg
    with db:
        snapshot = db.execute(
            "INSERT INTO flyquest_veto VALUES(?,?,?,?)",
            (at, json.dumps(state), json.dumps(offers), json.dumps(probs)),
        )
        db.execute(
            "INSERT OR REPLACE INTO health VALUES('flyquest_last_poll',?)", (at,)
        )
        if notice:
            # The state transition and notification must commit together for restart recovery.
            key = hashlib.sha256(
                f"singapore-bets/WATCH/flyquest-r4-veto/{at}/{snapshot.lastrowid}".encode()
            ).hexdigest()
            db.execute("INSERT INTO bet_notices VALUES(?,?)", (key, notice))
    return 6 if minutes <= 60 or any(state["order"]) or state["actions"] else 90


def react(db, client, execute):
    # Keep network calls for order checks and Discord off the veto polling thread.
    if not db.execute(
        "SELECT 1 FROM sqlite_master WHERE name='flyquest_veto'"
    ).fetchone():
        return 2
    row = db.execute(
        "SELECT at,state,quotes,fair FROM flyquest_veto ORDER BY rowid DESC LIMIT 1"
    ).fetchone()
    if not row:
        return 2
    state, offers, probs = (json.loads(v) for v in row[1:])
    if db.execute(
        "SELECT 1 FROM bet_notices b LEFT JOIN discord_attempts d ON b.id=d.id "
        "WHERE d.receipt IS NULL LIMIT 1"
    ).fetchone():
        subprocess.run(
            [sys.executable, "-m", "analysis.singapore_kalshi.discord_bets"],
            cwd=ROOT,
            capture_output=True,
            timeout=30,
            check=False,
        )
    if state["finished"]:
        return 90
    minutes = (
        min(map(datetime.fromisoformat, state["starts"])) - now()
    ).total_seconds() / 60
    age = (now() - datetime.fromisoformat(row[0])).total_seconds()
    if age > 15 or not probs:
        return 5
    if (
        execute
        and probs
        and state["pregame"]
        and minutes > 2
        and not (trade.STATE / "PAUSED").exists()
    ):
        with open_journal(trade.STATE / "orders.sqlite3") as orders:
            allowance = trade.allowance(orders, RISK, TEAMS)
            if any(
                trade.money_c(D(str(q["cost"]))) <= allowance
                and q["cost"] < (probs[1] if q["team"] == TEAMS[0] else 1 - probs[2])
                for q in offers
            ):
                for module in ("live", "paper"):
                    subprocess.run(
                        [sys.executable, "-m", "analysis.singapore_kalshi." + module],
                        cwd=ROOT,
                        capture_output=True,
                        check=True,
                        timeout=600,
                    )
                receipt = trade.trade(
                    orders, client, trade.shared_client(), True, only_risk=RISK
                )
                if receipt and receipt["debit_c"]:
                    subprocess.run(
                        [
                            sys.executable,
                            "-m",
                            "analysis.singapore_kalshi.discord_bets",
                        ],
                        cwd=ROOT,
                        capture_output=True,
                        timeout=30,
                        check=False,
                    )
    return 6
