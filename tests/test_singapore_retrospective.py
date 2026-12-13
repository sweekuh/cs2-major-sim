import csv
import gzip
import json
import sqlite3
from contextlib import closing
from datetime import timedelta

import numpy as np
import pytest

from analysis.singapore_kalshi.review import singapore_audit as audit


def snapshot(path=audit.SNAPSHOT):
    with path.open(encoding="utf8", newline="") as f:
        return list(csv.DictReader(f))


def test_singapore_coverage_and_scores():
    rows = snapshot()
    early = [r for r in rows if audit.eligible(r)]
    paired = [r for r in early if r["midpoint"]]
    assert (
        len(rows),
        sum(bool(r["forecast_at"]) for r in rows),
        len(early),
        len(paired),
    ) == (107, 100, 98, 50)
    assert not audit.eligible(dict(rows[0], forecast_at=rows[0]["start"]))
    assert sum(int(r["checked"]) for r in rows) == 83
    assert sum(r["maps"].count("|") for r in rows) == 101
    assert sum(bool(q) for r in rows for q in r["break_quality"].split("|")) == 84
    assert sum("score" in r["break_quality"] for r in rows) == 8
    assert audit.score(early)[0].mean() == pytest.approx(0.24459, abs=0.000005)
    delta = audit.score(paired)[0] - audit.score(paired, "midpoint")[0]
    assert audit.interval(paired, delta) == (13, [-0.01775, 0.03029])
    paired[0]["close_at"] = paired[0]["start"]
    with pytest.raises(ValueError, match="closing mark"):
        audit.report(rows)


def test_played_maps_are_scored_once_for_correct_team():
    rows = snapshot()
    maps = snapshot(audit.SNAPSHOT.with_name("singapore_playoff_maps.csv"))
    assert len(maps) == 20
    per_map, per_series = audit.playoff_scores(rows, maps)
    np.testing.assert_allclose(per_map, [0.227755, 0.227713, 0.232806], atol=1e-6)
    np.testing.assert_allclose(per_series, [0.227142, 0.229214, 0.236057], atol=1e-6)
    with pytest.raises(ValueError, match="Missing"):
        audit.playoff_scores(rows, maps[:-1])
    maps[4]["won"] = str(1 - int(maps[4]["won"]))
    with pytest.raises(ValueError, match="orientation"):
        audit.playoff_scores(rows, maps)


def test_dust_alias_is_distinct_from_a_score_correction():
    m = {"winner": "A", "map": "de_dust2", "rounds": [13, 11]}
    assert audit.prefix_quality([dict(m, map="de_dust ii")], [m], 1) == "alias"
    assert audit.prefix_quality([dict(m, rounds=[13, 0])], [m], 1) == "score"
    assert audit.prefix_quality([dict(m, winner="B")], [m], 1) == "conflict"


def test_midpoint_requires_both_sides_before_start_and_correct_opponent():
    at = "2026-12-11T08:45:00+00:00"
    start = audit.utc(at) + timedelta(minutes=15)
    with closing(sqlite3.connect(":memory:")) as db:
        db.executescript("""
            CREATE TABLE scans(at,payload);
            CREATE TABLE closes(match,side,at,ticker,mid);
            CREATE TABLE excluded_close_scans(at);
        """)
        row = {
            "teams": ["B", "A"],
            "status": "upcoming",
            "score": [0, 0],
            "fair": {"A": {"p": 0.6}},
            "options": [
                {"team": t, "side": "yes", "ticker": t, "liquid_mid_c": m}
                for t, m in [("A", 55), ("B", 43)]
            ],
        }
        blob = gzip.compress(json.dumps({"rows": {"x": row}}).encode())
        db.execute("INSERT INTO scans VALUES (?,?)", (at, blob))

        def mark(opponent="B", kickoff=start):
            return audit.paired_mid(db, "x", "A", opponent, kickoff, at, 0.6)

        db.execute("INSERT INTO closes VALUES ('x','yes',?,'A',55)", (at,))
        assert mark() == ("", "")
        db.execute("INSERT INTO closes VALUES ('x','yes',?,'B',43)", (at,))
        assert mark() == (at, 0.56)
        with pytest.raises(ValueError, match="participants"):
            mark("C")
        assert mark(kickoff=audit.utc(at)) == ("", "")
        db.execute("INSERT INTO excluded_close_scans VALUES (?)", (at,))
        assert mark() == ("", "")
