import gzip
import json
import sqlite3
from datetime import UTC, datetime, timedelta

import httpx
import pytest

from analysis.singapore_kalshi import paper
from analysis.singapore_kalshi.model import D, ceiling, fit, forecast, walk


def test_stage2_reschedule_requires_matching_full_opening_round(monkeypatch):
    starts = "2026-11-28T07:00:00+00:00"
    games = {i: {"teams": [f"A{i}", f"B{i}"], "start": starts, "event": 6268, "round": 41871, "bo": 1}
             for i in range(8)}
    official = [{"leftTeam": f"B{i}", "rightTeam": f"A{i}", "round": f"opening round m{i+1}",
                 "format": "BO1", "date": "28.11.2026", "time": "12:00", "timeZone": "SGT"}
                for i in range(8)]
    rematch = {**games[0], "round": 999}
    games[9] = rematch
    monkeypatch.setattr(paper, "pgl_stage", lambda c, stage: official[:-1])
    paper.reconcile_stage2_openers(None, games)
    assert games[0]["start"] == starts
    monkeypatch.setattr(paper, "pgl_stage", lambda c, stage: official)
    paper.reconcile_stage2_openers(None, games)
    assert games[0]["start"] == "2026-11-28T04:00:00+00:00"
    assert games[0]["bo3_start"] == starts
    assert rematch["start"] == starts and "bo3_start" not in rematch


def test_walk_price_and_fee_after_crossing_levels():
    result = walk([["0.60", "4"], ["0.58", "10"]], D(1))
    assert result["ask_c"] == pytest.approx(41.2)
    assert result["debit_usd"] == 4.29
    assert walk([["0.60", "9.99"]], D(1)) is None
    assert ceiling(0.41, D(1)) == 39


def test_future_spread_uses_prior_events_and_orients_all_formats():
    model = fit()
    assert model["fitted"] == 1410
    assert (
        model["walk"]["Cologne 2026"]["fit"]["brier"]
        < model["walk"]["Cologne 2026"]["repo600"]["brier"]
    )
    for bo in (1, 3, 5):
        a = forecast("Liquid", "BC.Game", bo, model)
        b = forecast("BC.Game", "Liquid", bo, model)
        assert a["low"] < a["p"] < a["high"]
        assert a["p"] + b["p"] == pytest.approx(1)
        assert a["low"] + b["high"] == pytest.approx(1)


def test_paper_entry_dedup_close_and_settlement(monkeypatch):
    at = datetime(2026, 11, 24, 3, 45, tzinfo=UTC)
    clock = [at]
    monkeypatch.setattr(paper, "now", lambda: clock[0])
    g = {
        "event": paper.TOURNAMENTS[0],
        "teams": ["HEROIC", "Imperial"],
        "start": (at + timedelta(minutes=15)).isoformat(),
        "bo": 1,
        "status": "upcoming",
        "score": [0, 0],
        "winner": None,
    }
    m = {
        "ticker": "KXCS2GAME-26NOV232300HERIMP-HER",
        "event_ticker": "KXCS2GAME-26NOV232300HERIMP",
        "status": "active",
        "market_type": "binary",
        "notional_value_dollars": "1",
        "yes_sub_title": "HEROIC",
        "rules_primary": "If HEROIC wins the PGL Singapore Major: HEROIC vs. Imperial CS2 match, then the market resolves to Yes.",
        "rules_secondary": "Full match",
    }
    assert paper.belongs(m, g)
    assert not paper.belongs(dict(m, yes_sub_title="Imperial"), g)
    assert not paper.belongs(m, dict(g, start=(at + timedelta(days=1)).isoformat()))
    books = {"orderbook_fp": {"yes_dollars": [["0.32", "20"]], "no_dollars": [["0.66", "20"]]}}
    meta = {"KXCS2GAME": {"fee_type": "quadratic", "fee_multiplier": 1}}
    monkeypatch.setattr(paper, "schedule", lambda client: {"1": g})
    monkeypatch.setattr(
        paper, "catalog", lambda client: ({"KXCS2GAME": [m["ticker"]]}, meta, [("KXCS2GAME", m)])
    )
    monkeypatch.setattr(
        paper, "fit", lambda: {"fitted": 1410, "spread90": [980, 2040], "residual80": 0.56}
    )
    monkeypatch.setattr(paper, "roster_check", lambda client: ("frozen", False))
    official = {
        "leftTeam": "HEROIC", "rightTeam": "Imperial", "status": "live",
        "leftScore": 0, "rightScore": 0, "maps": [],
        "date": "24.11.2026", "time": "12:00", "timeZone": "SGT",
    }

    def api(client, url, **kwargs):
        if url.endswith("/exchange/status"):
            return {"exchange_active": True, "trading_active": next(exchange, True)}
        if url.endswith("/series/KXCS2GAME"):
            return {"series": meta["KXCS2GAME"]}
        if url.endswith("groupStageEndpoint"):
            assert kwargs["stage"] == 1
            return [official]
        if "articles" in url:
            return {"content": "registered"}
        if url.endswith("orderbook"):
            return books
        return {"market": dict(m, status="finalized", settlement_value_dollars="1", result="yes")}

    exchange = iter(())
    monkeypatch.setattr(paper, "get", api)
    with sqlite3.connect(":memory:") as db:
        paper.initialize(db)
        # The secondary feed and exchange can still list a cheap pregame order after play starts.
        assert not paper.scan(db, None)["rows"]
        assert db.execute("SELECT count(*) FROM entries").fetchone()[0] == 0
        clock[0] += timedelta(seconds=1)
        official["status"] = "upcoming"
        official["maps"] = [{"leftScore": 2, "rightScore": 0}]
        assert not paper.scan(db, None)["rows"]
        clock[0] += timedelta(seconds=1)
        official["maps"] = []
        official["time"] = "11:40"
        assert not paper.scan(db, None)["rows"]
        clock[0] += timedelta(seconds=1)
        official["time"] = "12:00"
        for availability in ([False], [True, False]):
            exchange = iter(availability)
            closed = paper.scan(db, None)
            assert not closed["exchange_open"]
            assert closed["rows"]["1"]["reason"] == "Kalshi trading is closed"
            assert not closed["rows"]["1"]["usable_close"]
            assert db.execute("SELECT count(*) FROM entries").fetchone()[0] == 0
            assert db.execute("SELECT count(*) FROM closes").fetchone()[0] == 0
            clock[0] += timedelta(seconds=1)
        first = paper.scan(db, None)
        assert first["rows"]["1"]["decision"] == "TAKE"
        clock[0] += timedelta(minutes=1)
        assert paper.scan(db, None)["rows"]["1"]["decision"] == "HOLD"
        clock[0] += timedelta(hours=2)
        g.update(winner="HEROIC", status="finished", score=[1, 0])
        final = paper.scan(db, None)
        paper.grade(db, None)
        paper.grade(db, None)
        summary = paper.report(db, final)
        assert (
            summary["ever_taken"]
            == summary["settled_entries"]
            == summary["n_scored"]
            == summary["clv_n"]
            == 1
        )
        assert summary["realized_net_usd"] == pytest.approx(6.44)
        assert summary["avg_clv_net_c"] == pytest.approx(-2.6)
        db.execute("INSERT INTO excluded_close_scans SELECT DISTINCT at,'exchange closed' FROM closes")
        assert paper.report(db, final)["clv_n"] == 0
        assert db.execute("SELECT count(*) FROM closes").fetchone()[0] > 0


def test_playoff_scan_uses_fresh_pgl_when_bo3_denies_access(monkeypatch):
    from analysis.singapore_kalshi import events

    at = datetime(2026, 12, 11, 8, 45, tzinfo=UTC)
    clock = [at]
    monkeypatch.setattr(paper, "now", lambda: clock[0])
    blocked = httpx.Response(403, request=httpx.Request("GET", paper.MATCHES))
    bo3_calls = []

    def schedule(client):
        bo3_calls.append(client)
        blocked.raise_for_status()

    game = dict(
        round="Quarter Final Match 3", teams=["1win", "Vitality"], start="2026-12-11T09:00:00+00:00",
        bo=3, status="upcoming", score=[0, 0], consistent=True, next_rounds=False,
    )
    market = dict(
        ticker="KXCS2GAME-26DEC110400VITONE-ONE", event_ticker="KXCS2GAME-26DEC110400VITONE",
        status="active", market_type="binary", notional_value_dollars="1", yes_sub_title="1WIN",
        rules_primary=("If 1WIN wins the PGL Major Singapore 2026: Vitality vs. 1WIN CS2 match "
                       "originally scheduled for Dec 11, 2026 at 4:00 AM EST, then the market resolves to Yes."),
        rules_secondary="Full match",
    )
    bad_time = dict(market, rules_primary=market["rules_primary"].replace("4:00 AM", "7:00 AM"))
    info = {"KXCS2GAME": {"fee_type": "quadratic", "fee_multiplier": 1}}
    book = {"orderbook_fp": {"yes_dollars": [["0.01", "20"]], "no_dollars": [["0.98", "20"]]}}
    snapshots = iter(([game], [dict(game, next_rounds=True)], [game], [game], [game], [game]))

    def stage_rows(client, stage):
        assert stage == 4
        return next(snapshots), clock[0].isoformat()

    monkeypatch.setattr(paper, "schedule", schedule)
    monkeypatch.setattr(paper, "completed_swiss", lambda client, previous: {})
    monkeypatch.setattr(events, "stage_rows", stage_rows)
    monkeypatch.setattr(paper, "catalog", lambda _: ({}, info, [("KXCS2GAME", market)]))
    monkeypatch.setattr(paper, "trading_open", lambda _: True)
    monkeypatch.setattr(paper, "roster_check", lambda _: ("reviewed", False))
    monkeypatch.setattr(paper, "get", lambda *args: book)
    assert not paper.belongs(bad_time, dict(game, pgl_playoff=True))

    with sqlite3.connect(":memory:") as db:
        paper.initialize(db)
        assert not paper.scan(db, None)["rows"]
        clock[0] += timedelta(seconds=1)
        snap = paper.scan(db, None)
        assert snap["schedule_source"] == "pgl_playoffs"
        mid = paper.playoff_match_id(game)
        assert snap["rows"][mid]["decision"] == "TAKE"
        clock[0] += timedelta(seconds=1)
        assert paper.scan(db, None)["rows"][mid]["decision"] == "HOLD"
        assert len(bo3_calls) == 1
        monkeypatch.setattr(events, "stage_rows", lambda *_: ([game], at.isoformat()))
        clock[0] += timedelta(seconds=76)
        with pytest.raises(ValueError, match="schedule is stale"):
            paper.scan(db, None)


def test_published_decisions_reproduce_from_frozen_observation():
    publication = paper.HERE / "published"
    scan = json.loads(gzip.decompress((publication / "scan.json.gz").read_bytes()))
    stats = json.loads((publication / "performance.json").read_text(encoding="utf-8"))
    assert paper.sheet(scan, stats) == (publication / "decisions.md").read_text(encoding="utf-8")
    model = fit()
    for row in scan["rows"].values():
        a, b = row["teams"]
        fair = forecast(a, b, row["bo"], model)
        assert fair == pytest.approx(row["fair"][a])
        multiplier = D(str(scan["series"]["KXCS2GAME"]["fee_multiplier"]))
        assert row["limits_c"] == {
            a: ceiling(fair["low"], multiplier),
            b: ceiling(1 - fair["high"], multiplier),
        }
