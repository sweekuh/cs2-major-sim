import json
import sqlite3
from datetime import datetime, timedelta

import pytest

from analysis.singapore_kalshi import trade
from analysis.singapore_kalshi.live import Game
from analysis.singapore_kalshi.paper import pack


def setup(db):
    trade.initialize(db)
    candidate = dict(ticker="KXCS2QUALIFIERS-26PGLSGS2-FLY", side="no",
                     risk="fly-stage2", teams=["FlyQuest"], floor=.14)
    plan = dict(max_c=48, count=5, limit_c=9)
    return candidate, plan


def test_full_size_depth_fee_and_reversed_book():
    book = {"yes_dollars": [["0.91", "100"]], "no_dollars": [["0.08", "5"]]}
    candidate = dict(side="no", floor=.14)
    plan = trade.choose_plan(book, candidate, 250)
    assert (plan["count"], plan["limit_c"], plan["max_c"]) == (5, 9, 48)
    assert trade.choose_plan({**book, "yes_dollars": []}, candidate, 250) is None
    thin = {**book, "yes_dollars": [[".91", "2"]]}
    assert trade.choose_plan(thin, candidate, 250)["count"] == 2
    assert trade.choose_plan({**book, "no_dollars": [[".03", "5"]]}, candidate, 250) is None
    assert trade.choose_plan(book, {**candidate, "floor": .094}, 250) is None
    assert trade.choose_plan(book, candidate, 9) is None


def test_venue_kickoff_must_also_match_the_official_fixture(monkeypatch):
    team, opponent = "Astralis", "BETBOOM"
    official = Game(3, team, opponent, None, 3, 0, 0, "2026-12-04T09:00:00+00:00")
    stages = [[], [], [official], []]
    state = dict(stages=json.loads(json.dumps(stages)), roster="reviewed")
    candidate = dict(outcome="match", teams=[team, opponent], bo=3, start="2026-12-04T10:00:00+00:00")
    market = dict(
        event_ticker="KXCS2GAME-26DEC040630BBAST",
        yes_sub_title=team,
        rules_primary="If Astralis wins the PGL Major Singapore 2026: BB Team vs. Astralis CS2 match",
    )
    monkeypatch.setattr(trade, "fixtures", lambda _client: (stages, set()))
    monkeypatch.setattr(trade, "roster_check", lambda _client: ("reviewed", False))
    monkeypatch.setattr(trade, "now", lambda: datetime.fromisoformat("2026-12-04T08:55:00+00:00"))
    assert trade.belongs(market, candidate)
    assert not trade.current_fixture(None, candidate, state, market)
    market["event_ticker"] = "KXCS2GAME-26DEC040400BBAST"
    assert trade.current_fixture(None, candidate, state, market)


def test_pgl_playoff_order_requires_unchanged_unstarted_official_fixture(monkeypatch):
    start = "2026-12-11T09:00:00+00:00"
    official = Game("quarter final match 3", "Vitality", "1win", None, 3, 0, 0, start)
    stages = [[], [], [], [official]]
    state = dict(stages=json.loads(json.dumps(stages)), roster="reviewed")
    mid = "pgl-playoff-quarter-final-match-3"
    candidate = dict(outcome="match", teams=["1win", "Vitality"], bo=3, start=start,
                     pgl_playoff=True, risk="fixture-" + mid)
    row = dict(candidate, status="upcoming", score=[0, 0])
    market = dict(
        event_ticker="KXCS2GAME-26DEC110400VITONE", yes_sub_title="1WIN",
        rules_primary=("If 1WIN wins the PGL Major Singapore 2026: Vitality vs. 1WIN CS2 match "
                       "originally scheduled for Dec 11, 2026 at 4:00 AM EST, then the market resolves to Yes."),
    )
    monkeypatch.setattr(trade, "fixtures", lambda _client: (stages, set()))
    monkeypatch.setattr(trade, "roster_check", lambda _client: ("reviewed", False))
    monkeypatch.setattr(trade, "now", lambda: datetime.fromisoformat(start) - timedelta(minutes=5))
    monkeypatch.setattr(trade, "playoff_schedule", lambda _client: {mid: row})
    assert trade.current_fixture(None, candidate, state, market)
    row["status"] = "live"
    assert not trade.current_fixture(None, candidate, state, market)
    row.update(status="upcoming", start="2026-12-11T09:15:00+00:00")
    assert not trade.current_fixture(None, candidate, state, market)


@pytest.mark.parametrize("paper_age", [None, 6, 1])
def test_stale_match_scan_does_not_block_fresh_futures(tmp_path, monkeypatch, paper_age):
    stamped = datetime.fromisoformat("2026-12-06T15:18:00+00:00")
    monkeypatch.setattr(trade, "HERE", tmp_path)
    monkeypatch.setattr(trade, "now", lambda: stamped)
    snapshot = dict(roster_reviewed=True, books=[
        dict(ticker="future", team="FURIA", outcome="champion", fair=[.32, .24, .42],
             sides=[dict(side="yes", candidate=True, low_net_c=2)]),
    ])
    with sqlite3.connect(tmp_path / "live.sqlite3") as db:
        db.executescript("""
            CREATE TABLE forecasts(id TEXT, state TEXT);
            CREATE TABLE markets(at TEXT, forecast TEXT, snapshot BLOB);
        """)
        db.execute("INSERT INTO forecasts VALUES ('f', ?)", (json.dumps(dict(roster="reviewed")),))
        db.execute("INSERT INTO markets VALUES (?, 'f', ?)", (stamped.isoformat(), pack(snapshot)))
    if paper_age is not None:
        match = dict(
            usable_close=True, teams=["FURIA", "Spirit"], bo=3, start="2026-12-11T12:00:00+00:00",
            fair={"FURIA": dict(p=.65, low=.55)},
            options=[dict(ticker="match", side="yes", team="FURIA", liquid_mid_c=50, conservative_net_c=3)],
        )
        paper = dict(roster_hash="reviewed", roster_changed=False, rows={"new": match})
        with sqlite3.connect(tmp_path / "paper.sqlite3") as db:
            db.execute("CREATE TABLE scans(at TEXT, payload BLOB)")
            db.execute("INSERT INTO scans VALUES (?, ?)", (
                (stamped - timedelta(minutes=paper_age)).isoformat(), pack(paper),
            ))
    signals, _ = trade.signals()
    assert [s["ticker"] for s in signals] == (["match", "future"] if paper_age == 1 else ["future"])


def test_unknown_and_partial_fills_never_double_debit(tmp_path, monkeypatch):
    monkeypatch.setattr(trade, "STATE", tmp_path)
    with sqlite3.connect(tmp_path / "orders") as db, sqlite3.connect(tmp_path / "orders") as second:
        c, p = setup(db)
        trade.initialize(second)
        cid = trade.reserve(db, c, p)
        assert cid and trade.reserve(second, c, p) is None
        row = db.execute("select * from orders").fetchone()
        order = dict(client_order_id=cid, ticker=c["ticker"], outcome_side="no", initial_count_fp="5",
                     no_price_dollars=".09", status="canceled", remaining_count_fp="0", order_id="o",
                     fill_count_fp="2", last_update_time="2026-11-24T19:00:00Z")
        monkeypatch.setattr(trade, "paged", lambda *a, **kw: [])
        with pytest.raises(RuntimeError, match="reconciliation"):
            trade.confirm(db, None, row, order)
        assert trade.allowance(second, "another", ["Another"]) == 0
        monkeypatch.setattr(trade, "paged", lambda *a, **kw: [
            dict(no_price_dollars=".08", count_fp="2", fee_cost=".02", order_id="o",
                 ticker=c["ticker"], outcome_side="no", fill_id="f")
        ])
        receipt = trade.confirm(db, None, row, order)
        assert receipt["debit_c"] == 18 and trade.allowance(second, c["risk"], c["teams"]) == 0
        assert trade.allowance(db, "next", c["teams"]) == 232
        assert trade.allowance(db, "next", ["Other"]) == 250


def test_tournament_bankroll_and_pause(tmp_path, monkeypatch):
    monkeypatch.setattr(trade, "STATE", tmp_path)
    with sqlite3.connect(":memory:") as db:
        c, p = setup(db)
        assert trade.reserve(db, c, p, deadline=0) is None
        for i in range(20):
            x = str(i)
            cid = trade.reserve(db, {**c, "risk": x, "ticker": "market-" + x, "teams": [x]}, {**p, "max_c": 249})
            db.execute("UPDATE orders SET state='confirmed',debit_c=249 WHERE cid=?", (cid,))
            db.commit()
        assert trade.budget(db)["base_c"] == 5000
        assert trade.allowance(db, "new", ["new"]) == 20
        assert trade.reserve(db, c, p) is None
        (tmp_path / "PAUSED").touch()
        assert trade.reserve(db, c, {**p, "max_c": 10}) is None


def test_reinvest_only_matched_cash_settlements_once(tmp_path, monkeypatch):
    monkeypatch.setattr(trade, "STATE", tmp_path)
    monkeypatch.setattr(trade, "CAP", 250)
    with sqlite3.connect(tmp_path / "orders") as db, sqlite3.connect(tmp_path / "orders") as other:
        c, plan = setup(db)
        trade.initialize(other)
        signed = []
        monkeypatch.setattr(trade, "paged", lambda *args, **kwargs: signed)
        for i, result in enumerate(("no", "yes")):
            ticker = c["ticker"] + str(i)
            cid = trade.reserve(db, {**c, "ticker": ticker, "risk": ticker}, plan)
            with db:
                db.execute("UPDATE orders SET state='confirmed',debit_c=?,receipt=? WHERE cid=?",
                           (48, json.dumps({"count": "5.00"}), cid))
            signed.append(dict(ticker=ticker, market_result=result, value=100 if i else 0,
                               revenue=0 if i else 500, yes_count_fp="0", no_count_fp="5"))
        signed.append({"ticker": "unrelated-account-position", "revenue": 9000})
        trade.reconcile_settlements(db, None)
        trade.reconcile_settlements(other, None)
        assert trade.budget(db) == dict(base_c=250, spent_c=96, reserved_c=0, payouts_c=500, available_c=654)
        assert trade.allowance(other, "new", c["teams"]) == 154
        assert trade.reserve(db, {**c, "risk": "next"}, plan)
        assert trade.budget(other)["available_c"] == 606
        assert trade.allowance(other, "new", ["Other"]) == 0
        signed[0]["no_count_fp"] = "6"
        with pytest.raises(RuntimeError, match="Review Kalshi settlement"):
            trade.reconcile_settlements(db, None)
        signed.pop(0)
        with pytest.raises(RuntimeError, match="missing from Kalshi"):
            trade.reconcile_settlements(db, None)
        assert trade.budget(other)["payouts_c"] == 500


def test_venue_order_missing_from_ledger_stops_new_bets(monkeypatch):
    with sqlite3.connect(":memory:") as db:
        setup(db)
        monkeypatch.setattr(trade, "paged", lambda *a, **kw: [dict(client_order_id="sg26-lost")])
        with pytest.raises(RuntimeError, match="missing from the local ledger"):
            trade.reconcile(db, None)


def test_equivalent_qualification_contract_blocks_decider_and_same_ticker(tmp_path, monkeypatch):
    monkeypatch.setattr(trade, "STATE", tmp_path)
    with sqlite3.connect(":memory:") as db:
        c, plan = setup(db)
        cid = trade.reserve(db, {**c, "team": "FlyQuest"}, plan)
        with db:
            db.execute("UPDATE orders SET state='confirmed',debit_c=48 WHERE cid=?", (cid,))
        match = {**c, "risk": "fixture-42", "teams": ["FlyQuest", "Imperial"]}
        assert trade.reserve(db, match, plan) is None
        assert trade.reserve(db, {**match, "ticker": "match-winner", "decider": "stage2"}, plan) is None
        assert trade.reserve(db, {**match, "ticker": "match-winner", "decider": "stage3"}, plan)


def test_exchange_read_lag_after_creation_and_amendment(monkeypatch):
    import httpx

    response = httpx.Response(404, request=httpx.Request("GET", "https://example.org"))
    states = iter([response, {"status": "resting", "expiry": 55}, {"status": "resting", "expiry": 40}])

    class Venue:
        def _request(self, method, path, *, signed):
            assert method == "GET" and signed
            item = next(states)
            if isinstance(item, httpx.Response):
                item.raise_for_status()
            return {"order": item}

    monkeypatch.setattr(trade.time, "sleep", lambda _: None)
    assert trade.wait_order(Venue(), "o", lambda o: o["expiry"] == 40)["expiry"] == 40
