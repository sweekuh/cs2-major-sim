"""Compare timestamped public scoreboard observations. This module is read-only."""

import argparse
import gzip
import json
import sqlite3
from contextlib import closing
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime

from ..events import normalize
from ..model import name
from .semifinal_timing import FILE, FINAL_DAY_FILE


def timestamp(value):
    return datetime.fromisoformat(value).timestamp() if value else None


def as_utc(value):
    return datetime.fromtimestamp(value, timezone.utc).isoformat() if value is not None else None


def map_name(value):
    return value.casefold().removeprefix("de_").replace(" ", "").replace("dustii", "dust2")


def venue_maps(sample, slot, config):
    info = sample.get(slot, {})
    record = info.get("data", {})
    milestone = config["milestone"]
    if record.get("milestone_id") != milestone["id"]:
        return {}
    details = record.get("details", {})
    if details.get("live_data_delayed") is True:
        return {}
    home, away = [name(team) for team in milestone["title"].split(" vs ")]
    teams = config["fixture"]["teams"]
    if set(teams) != {home, away}:
        return {}
    maps = {}
    for item in details.get("home_stats") or []:
        period = item["period"]
        number = int(period.removeprefix("period_"))
        stats = item["stats"]
        if stats.get("map_forfeit"):
            continue
        scores = {
            home: details.get("home_periods", {}).get(period),
            away: details.get("away_periods", {}).get(period),
        }
        ended = timestamp(stats.get("map_end_at"))
        board_updated = details.get("last_updated_ts")
        maps[number] = {
            "name": map_name(stats.get("map_name") or ""),
            "start": timestamp(stats.get("map_begin_at")),
            "rounds": [scores[team] for team in teams],
            "ended": ended,
            "receipt": info["received"],
            "board_age": info["received"] - board_updated
            if isinstance(board_updated, (int, float)) else None,
            "http_age": info["received"] - parsedate_to_datetime(info["date"]).timestamp()
            if info.get("date") else None,
        }
    return maps


def grade(samples):
    runs = {}
    for sample in samples:
        pgl = sample.get("pgl", {})
        configs = sample.get("fixtures", {})
        for raw in pgl.get("data", []):
            slot = raw["round"].strip().casefold()
            if slot not in configs:
                continue
            config = configs[slot]
            run = runs.setdefault(slot, {"teams": config["fixture"]["teams"], "maps": {}, "venue": {}})
            official = normalize(4, raw)
            if official and official["consistent"] and official["teams"] == run["teams"]:
                run["status"] = official["status"]
                run["latest_maps"] = official["maps"]
                for game_map in official["maps"]:
                    key = (game_map["number"], map_name(game_map["map"]), tuple(game_map["rounds"]))
                    run["maps"].setdefault(key, (pgl.get("updated"), pgl["received"]))
            for num, item in venue_maps(sample, slot, config).items():
                run["venue"].setdefault(num, []).append(item)

    output = []
    for slot, run in runs.items():
        official_maps = run.get("latest_maps", [])
        status = run.get("status")
        breaks = []
        for game_map in official_maps[:-1] if status == "end" else official_maps:
            number = game_map["number"]
            arena = map_name(game_map["map"])
            published, received = run["maps"][number, arena, tuple(game_map["rounds"])]
            matching = [
                quote for quote in run["venue"].get(number, [])
                if quote["name"] == arena and quote["rounds"] == game_map["rounds"]
                and quote["ended"] and quote["ended"] <= quote["receipt"] + 2
            ]
            later = next((quote for quote in matching if quote["receipt"] >= received), None)
            start_observations = [
                quote for quote in run["venue"].get(number + 1, [])
                if quote["start"] and quote["start"] <= quote["receipt"] + 2
            ]
            next_start = start_observations[-1]["start"] if start_observations else None
            source_at = matching[0]["receipt"] if matching else None
            confirmation = later["receipt"] if later else None
            lag = confirmation - timestamp(published) if confirmation and published else None
            breaks.append({
                "map_number": number,
                "map": game_map["map"],
                "rounds": game_map["rounds"],
                "pgl_publication": published,
                "pgl_receipt": as_utc(received),
                "first_venue_score": as_utc(source_at),
                "first_venue_score_after_pgl": as_utc(confirmation),
                "venue_board_age_seconds": later["board_age"] if later else None,
                "venue_http_age_seconds": later["http_age"] if later else None,
                "seconds_after_pgl_publication": lag,
                "within_90_seconds": -2 <= lag <= 90 if lag is not None else None,
                "retrospective_next_map_start": as_utc(next_start),
                "observed_before_next_map": confirmation < next_start if confirmation and next_start else None,
            })
        output.append({"slot": slot, "teams": run["teams"], "pgl_status": status, "breaks": breaks})
    return output


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--final-day", action="store_true", help="Grade the third-place match and BO5 final.")
    archive = FINAL_DAY_FILE if parser.parse_args().final_day else FILE
    with closing(sqlite3.connect(archive.as_uri() + "?mode=ro", uri=True)) as connection:
        rows = connection.execute("SELECT payload FROM samples WHERE probe=0 ORDER BY at")
        print(json.dumps(grade(json.loads(gzip.decompress(payload)) for payload, in rows), indent=2))
