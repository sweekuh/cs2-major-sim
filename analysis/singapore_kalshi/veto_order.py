"""Read and validate a published best-of-three veto from Bo3.gg."""


def veto(match):
    rows = sorted(match.get("match_maps") or [], key=lambda a: a["order"])
    if len(rows) != 7 or [r["order"] for r in rows] != list(range(1, 8)):
        return None
    if [r["choice_type"] for r in rows] != [2, 2, 1, 1, 2, 2, 3]:
        return None
    maps = [r["maps"]["map_name"] for r in rows]
    teams = {match["team1_id"], match["team2_id"]}
    if (
        not all(maps)
        or len(set(maps)) != 7
        or any(r["match_id"] != match["id"] for r in rows)
        or any(r["team_id"] not in teams for r in rows[:6])
        or {rows[2]["team_id"], rows[3]["team_id"]} != teams
        or rows[6]["team_id"] is not None
    ):
        return None
    return [(maps[i], rows[i]["team_id"]) for i in (2, 3, 6)]
