"""Reprice full-series winners in an observed and independently confirmed map break."""

import re
import time
from datetime import datetime
from email.utils import parsedate_to_datetime
from functools import lru_cache

from .events import arena_name, break_open, stage_rows
from .live import EVENTS, remaining_series
from .model import fit, forecast, name
from .paper import BASE, MATCHES, TOURNAMENTS, belongs, catalog, get, now, playoff_match_id, roster_check

ADVANCEMENT = {1: "stage2", 2: "stage3", 3: "playoffs"}


def conditional_fair(event, fitted):
    prior = forecast(*event["teams"], 1, fitted)
    return {
        k: remaining_series(p, event["bo"], *event["score"]) for k, p in prior.items()
    }


def confirming_match(matches, event):
    candidates = []
    tournament = TOURNAMENTS[min(event["stage"], 3) - 1]
    for m in matches:
        if (
            m["tournament_id"] != tournament
            or m["status"] != "current"
            or not m["live_coverage"]
            or m["bo_type"] != event["bo"]
            or m.get("winner_team_id")
        ):
            continue
        names = [name(m[k]["name"]) for k in ("team1", "team2")]
        if (
            sorted(names) != event["teams"]
            or abs(
                (
                    datetime.fromisoformat(m["start_date"])
                    - datetime.fromisoformat(event["start"])
                ).total_seconds()
            )
            > 5400
        ):
            continue
        by_id = dict(zip((m["team1_id"], m["team2_id"]), names))
        score = dict(zip(names, (m["team1_score"], m["team2_score"])))
        if [score[t] for t in event["teams"]] != event["score"]:
            continue
        maps = sorted(m["games"], key=lambda g: g["number"])
        if [g["number"] for g in maps] != list(range(1, event["bo"] + 1)):
            continue
        done = event["maps"]
        if any(g.get("match_id") != m["id"] for g in maps):
            continue
        if any(
            g["status"] != "finished"
            or arena_name(g["map_name"]) != arena_name(official["map"])
            or by_id.get((g.get("winner_team_clan") or {}).get("team_id"))
            != official["winner"]
            or [g.get("loser_clan_score"), g.get("winner_clan_score")]
            != sorted(official["rounds"])
            for g, official in zip(maps, done)
        ):
            continue
        if any(
            g["status"] != "upcoming" or g.get("begin_at") or g.get("rounds_count")
            for g in maps[len(done) :]
        ):
            continue
        candidates.append(str(m["id"]))
    return candidates[0] if len(candidates) == 1 else None


def swiss_round(label):
    if re.fullmatch(r"opening round m[1-8]", label):
        return 1
    match = re.fullmatch(r"round ([2-5])(?: mid matches| match [1-3])?", label)
    return int(match[1]) if match else None


def swiss_record(rows, game):
    """Reconstruct both participants' common pre-series record from completed rounds."""
    if game["stage"] not in ADVANCEMENT or game["bo"] != 3:
        return None
    current = swiss_round(game["round"])
    if current not in (3, 4, 5):
        return None
    expected = set(range(1, current))
    teams = game["teams"]
    histories = {team: {} for team in teams}
    for row in rows:
        involved = set(row["teams"]).intersection(teams)
        if not involved or row["fixture"] == game["fixture"]:
            continue
        number = swiss_round(row["round"])
        if number not in expected or row["status"] != "end" or not row["consistent"]:
            return None
        winner = row["teams"][row["score"].index(max(row["score"]))]
        for team in involved:
            if number in histories[team]:
                return None
            histories[team][number] = team == winner
    if any(h.keys() != expected for h in histories.values()):
        return None
    wins = sum(histories[teams[0]].values())
    losses = len(expected) - wins
    if wins != sum(histories[teams[1]].values()) or max(wins, losses) != 2:
        return None
    return wins, losses


def confirm_break(client, event):
    stage = event["stage"]
    rows, published = stage_rows(client, stage)
    game = next((r for r in rows if r["fixture"] == event["fixture"]), None)
    if not game or not break_open(event, game, published):
        return None
    response = client.get(
        MATCHES,
        params={
            "filter[matches.tournament_id][eq]": TOURNAMENTS[min(stage, 3) - 1],
            "filter[matches.status][eq]": "current",
            "with": "teams,games",
            "page[limit]": 100,
            "_": time.time_ns(),
        },
        headers={"Cache-Control": "no-cache"},
    )
    response.raise_for_status()
    if (
        abs((now() - parsedate_to_datetime(response.headers["date"])).total_seconds())
        > 10
    ):
        return None
    data = response.json()
    if len(data["results"]) != data["total"]["count"]:
        return None
    fixture = confirming_match(data["results"], event)
    return (fixture, swiss_record(rows, game)) if fixture else None


@lru_cache(maxsize=1)
def fitted_prior():
    return fit()


def candidates(client, event):
    if (
        event["kind"] != "map_end"
        or event["status"] != "live"
        or not event["consistent"]
    ):
        return [], {}
    context = confirm_break(client, event)
    if not context or roster_check(client)[1]:
        return [], {}
    mid, record = context
    risk = "fixture-" + (playoff_match_id(event) if event["stage"] == 4 else mid)
    fair = conditional_fair(event, fitted_prior())
    sides = event["teams"]
    _, _, markets = catalog(client)
    routes = []
    for series, m in markets:
        if series != "KXCS2GAME" or m["status"] != "active" or not belongs(m, event):
            continue
        for side in ("yes", "no"):
            team = name(m["yes_sub_title"])
            if side == "no":
                team = next(t for t in sides if t != team)
            routes.append((m, side, team, team, "match"))
    if record:
        outcome = ADVANCEMENT[event["stage"]]
        listing = get(client, BASE + "/events/" + EVENTS[outcome])
        for m in listing["markets"]:
            team = name(m["yes_sub_title"])
            if m["status"] != "active" or m["event_ticker"] != EVENTS[outcome] or team not in sides:
                continue
            opponent = next(t for t in sides if t != team)
            if record[0] == 2:  # Winning this series guarantees advancement.
                routes.append((m, "yes", team, team, outcome))
            if record[1] == 2:  # Losing this series guarantees elimination.
                routes.append((m, "no", team, opponent, outcome))
    found = []
    for market, side, team, winner, outcome in routes:
        p, floor = ((fair["p"], fair["low"]) if winner == sides[0]
                    else (1 - fair["p"], 1 - fair["high"]))
        ask = market.get(side + "_ask_dollars")
        if ask is None or floor <= float(ask):
            continue
        found.append(dict(
            ticker=market["ticker"], side=side, team=team, teams=sides, outcome=outcome,
            risk=risk, fair=p, floor=floor, rank=floor-float(ask),
            fair_kind="lower_bound" if outcome != "match" and record != (2, 2) else "point",
            series_winner=winner, stage_record=record, map_score=event["score"],
            decider=ADVANCEMENT[event["stage"]] if record == (2, 2) else None,
            start=event["start"], bo=event["bo"], event_id=event["id"], fixture=mid,
        ))
    return sorted(found, key=lambda c: -c["rank"]), context
