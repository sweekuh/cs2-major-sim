"""Grade the frozen Singapore Stage 2 Round 4 decider forecasts against both feeds."""

import argparse
import json
import math
from datetime import datetime, timedelta
from statistics import mean

import httpx

from ..events import stage_rows
from ..model import name
from ..paper import now
from ..trade import STATE
from .veto_replay import matches

INPUT = STATE / "stage2-r4-map-split-correlation-paper-20261129.json"
MODELS = ("independent", "adjusted", "direct")


def outcome(pgl, bo3):
    if pgl["status"] != "end" or not pgl["consistent"] or bo3["status"] != "finished":
        return None
    ids = {
        bo3[f"team{i}_id"]: name(bo3[f"team{i}"]["name"]) for i in (1, 2)
    }
    games = sorted(
        (g for g in bo3["games"] if g["status"] == "finished"),
        key=lambda g: g["number"],
    )
    if (
        bo3["bo_type"] != 3
        or sorted(ids.values()) != pgl["teams"]
        or len(games) != len(pgl["maps"])
        or len(games) not in (2, 3)
        or abs(datetime.fromisoformat(bo3["start_date"]) - datetime.fromisoformat(pgl["start"]))
        > timedelta(minutes=90)
    ):
        return None
    for official, recorded in zip(pgl["maps"], games, strict=True):
        winner = (recorded.get("winner_team_clan") or {}).get("team_id")
        if (
            recorded["match_id"] != bo3["id"]
            or recorded["number"] != official["number"]
            or recorded["map_name"] != official["map"]
            or ids.get(winner) != official["winner"]
            or [recorded["loser_clan_score"], recorded["winner_clan_score"]]
            != sorted(official["rounds"])
        ):
            return None
    return int(len(games) == 3)


def grade(client, frozen):
    pgl, published = stage_rows(client, 2)
    official = {
        frozenset(row["teams"]): row
        for row in pgl
        if row["round"].casefold() == "round 4"
    }
    archive = {str(row["id"]): row for row in matches(client, 6268)}
    scored, pending, unverified = [], [], []
    for row in frozen["forecasts"]:
        match_id = row["fixture"]
        bo3 = archive[match_id]
        teams = frozenset(name(bo3[k]["name"]) for k in ("team1", "team2"))
        fixture = official.get(teams)
        if not fixture or row["team"] not in teams:
            unverified.append(match_id)
            continue
        if fixture["status"] != "end":
            pending.append(match_id)
            continue
        actual = outcome(fixture, bo3)
        if actual is None:
            unverified.append(match_id)
            continue
        scored.append({**row, "decider_played": actual, "teams": sorted(teams)})
    scores = {
        key: {
            "brier": mean((r[key] - r["decider_played"]) ** 2 for r in scored),
            "log_loss": -mean(
                math.log(r[key] if r["decider_played"] else 1 - r[key]) for r in scored
            ),
        }
        for key in MODELS
    } if scored else {}
    return {
        "at": now().isoformat(),
        "pgl_published": published,
        "n": len(scored),
        "scored": scored,
        "pending": pending,
        "unverified": unverified,
        "scores": scores,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--save", action="store_true", help="Archive the verified observations.")
    args = parser.parse_args()
    frozen = json.loads(INPUT.read_text(encoding="utf8"))
    if len({r["fixture"] for r in frozen["forecasts"]}) != 6 or len(frozen["forecasts"]) != 6:
        raise ValueError("Expected six frozen Round 4 fixtures")
    with httpx.Client(timeout=20) as client:
        result = grade(client, frozen)
    text = json.dumps(result, indent=2)
    if args.save and result["scored"]:
        stamp = datetime.fromisoformat(result["at"]).strftime("%Y%m%dT%H%M%S%fZ")
        (STATE / f"stage2-r4-decider-grades-{stamp}.json").write_text(text, encoding="utf8")
    print(text)


if __name__ == "__main__":
    main()
