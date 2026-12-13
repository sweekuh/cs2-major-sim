import hashlib
import json
import sqlite3
import sys
import time
from email.utils import formatdate
from types import SimpleNamespace

import httpx
import pytest

from analysis.singapore_kalshi import discord_bets, events, final_veto as v, trade


ORDER = ["Ancient", "Inferno", "Mirage", "Cache", "Nuke"]


def raw():
    row = dict(leftTeam="NAVI", rightTeam="FURIA", leftScore=0, rightScore=0)
    return [dict(round="other")] * 7 + [dict(
        row, status="upcoming", format="BO5", date="13.12.2026", time="18:00",
        timeZone="SGT", round="FINAL", maps=[dict(row, map="de_" + m.lower()) for m in ORDER],
    )]


def window(status="upcoming"):
    return dict(order=ORDER, status=status, observed=time.time()-1, published=time.time()-3,
                clean=True, timely=True)


def board():
    return dict(milestone_id=v.MILESTONE, type="esports_match", details=dict(
        game="CS2", period_unit="map", score_format="series", status="unplayed", widget_status="created",
    ))


def test_official_order_and_kickoff():
    rows = raw()
    assert v.fixture(rows, 990, 1000)["order"] == ORDER
    with pytest.raises(ValueError):
        v.fixture(rows, 900, 1000)
    rows[-1]["maps"][1]["map"] = "de_dust 2"
    assert v.fixture(rows, 990, 1000)["order"][1] == "Dust2"
    rows[-1]["maps"][1]["map"] = "de_ancient"
    with pytest.raises(ValueError):
        v.fixture(rows, 990, 1000)
    rows[-1]["maps"][1]["map"] = ""
    assert v.fixture(rows, 990, 1000)["order"][1] is None
    rows[-1]["maps"][0]["rightScore"] = 1
    assert not v.fixture(rows, 990, 1000)["clean"]
    rows[-1]["time"] = "18:15"
    with pytest.raises(ValueError):
        v.fixture(rows, 990, 1000)


def test_frozen_estimates_and_fee_limits():
    ancient = v.probabilities("Ancient")
    assert 1 - ancient["fair"] == pytest.approx(.53074459)
    assert 1 - ancient["full"] == pytest.approx(.62919926)
    assert v.probabilities("Inferno")["fair"] == pytest.approx(.59941055)
    floor = 1 - ancient["high"]
    assert floor == pytest.approx(.21036973)
    for cents, allowed in ((45, False), (20, False), (19, True)):
        book = dict(yes_dollars=[[(cents-1)/100, 10]], no_dollars=[[str((100-cents)/100), 10]])
        plan = trade.choose_plan(book, dict(side="yes", floor=floor), 63, max_count=1)
        assert bool(plan) == allowed
        if allowed:
            assert plan == dict(limit_c=19, count=1, max_c=21)


def test_final_target_is_shared_and_only_applies_to_the_reviewed_final(tmp_path, monkeypatch):
    monkeypatch.setattr(trade, "STATE", tmp_path)
    with sqlite3.connect(":memory:") as db:
        trade.initialize(db)
        db.execute("INSERT INTO orders VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                   ("prior", "", "KXCS2-PGLSG26-NAVI", "no", "title", json.dumps([v.TEAMS[1]]),
                    2, 94, 187, "confirmed", 187, "{}", None, None))
        db.commit()
        c = dict(risk=v.RISK, teams=v.TEAMS, ticker=f"KXCS2GAME-{trade.FINAL_STEM}-FURIA",
                 main_allowed=True, fair=.6298386164, floor=.33292924, side="yes")
        assert trade.final_exposure(db) == 187 and trade.final_target_left(db) == 2000
        assert trade.allowance(db, v.RISK, v.TEAMS, c["ticker"]) == 4813
        assert trade.allowance(db, "other", v.TEAMS, c["ticker"]) == 63
        assert trade.allowance(db, "third", ["1win", "G2"]) == 250
        book = dict(yes_dollars=[[".60","100"]], no_dollars=[[".39","500"]])
        plan = trade.final_entry(db, book, c, 4813)
        assert plan == dict(count=31, limit_c=61, max_c=1943, pricing_rule="main")
        assert not trade.final_entry(db, book, dict(c, main_allowed=False), 4813)
        assert not trade.final_entry(db, dict(book, no_dollars=[[".38","500"]]), c, 4813)
        assert not trade.reserve(db, c, dict(count=32, limit_c=61, max_c=2006))
        assert not trade.reserve(db, c, dict(plan, max_c=1942))
        assert trade.reserve(db, c, plan)
        other = dict(c, ticker=v.PREFIX+"2-NAVI", fair=.53, floor=.21)
        assert trade.final_exposure(db) == 2130
        assert trade.allowance(db, v.RISK, v.TEAMS, other["ticker"]) == 0
        db.execute("update orders set state='confirmed',debit_c=1943 where state='pending'")
        db.commit()
        assert trade.final_target_left(db) == 57
        assert trade.allowance(db, v.RISK, v.TEAMS, c["ticker"].replace("-FURIA","-NAVI")) == 0
        assert trade.allowance(db, v.RISK, v.TEAMS, other["ticker"]) == 2870
        map_book = dict(yes_dollars=[[".44","100"]], no_dollars=[[".55","100"]])
        assert trade.final_entry(db, map_book, other, 2870)["count"] == 1
        assert not trade.reserve(db, other, dict(count=2, limit_c=45, max_c=94))
        strong = dict(other, floor=.50)
        robust = trade.final_entry(db, map_book, strong, 2870)
        assert robust["pricing_rule"] == "stress" and robust["count"] == 42
        assert trade.reserve(db, strong, robust)
        assert trade.final_exposure(db) <= 5000


def test_late_veto_expiry_correction_and_disputed_states():
    t = v.START.timestamp() - 200
    w = dict(window(), observed=t-6, published=t-8)
    assert v.eligible(w, w, 1, t)
    assert not v.eligible(w, w, 1, t+80)
    assert not v.eligible(w, w, 4, t)
    assert not v.eligible(dict(w, timely=False), w, 2, t)
    live = dict(w, status="live")
    assert not v.eligible(w, live, 1, t)
    assert v.eligible(w, live, 2, t)
    assert not v.eligible(live, w, 3, t)
    assert not v.eligible(w, live, 3, t+83)
    assert not v.eligible(w, dict(w, order=ORDER[::-1]), 2, t)
    assert not v.eligible(w, dict(w, clean=False), 2, t)
    assert not v.eligible(w, dict(w, published=t-10), 3, t)
    assert not v.eligible(w, dict(w, order=[None]*5), 2, t)


def test_venue_contradictions_always_prevent_entry():
    b = board()
    assert v.corroborates(b, ORDER, 1)
    assert not v.corroborates(dict(b, milestone_id="other"), ORDER, 1)
    for bad in (dict(status="closed"), dict(is_live=True), dict(live_data_delayed=True),
                dict(home_score=1), dict(away_periods={"period_1": 2})):
        assert not v.corroborates(dict(b, details={**b["details"], **bad}), ORDER, 2)
    for bad in (dict(map_name="Inferno"), dict(map_end_at="ended"), dict(map_forfeit=1)):
        b["details"]["home_stats"] = [dict(period="period_1", stats=bad)]
        assert not v.corroborates(b, ORDER, 2)
    b["details"]["home_stats"] = [dict(period="period_2", stats=dict(map_begin_at="started"))]
    assert not v.corroborates(b, ORDER, 2)


def test_restarts_preserve_window_and_never_replay(monkeypatch, tmp_path):
    pending = dict(window(), order=[None]*5, observed=time.time()-18)
    original = dict(window(), observed=time.time()-14)
    states = iter([pending, original, original, dict(original, observed=time.time()-5),
                   original, dict(original, observed=time.time(), order=ORDER[::-1])])
    monkeypatch.setattr(v, "observe", lambda _: dict(next(states)))
    monkeypatch.setattr(v, "books", lambda *args: ({}, []))
    monkeypatch.setattr(v, "run_module", lambda module: None)
    path = tmp_path / "events"
    with events.open_journal(path) as db:
        events.init_journal(db)
        for _ in range(2):
            v.step(db, None, False)
    with events.open_journal(path) as db:
        v.step(db, None, False)
        last = json.loads(db.execute("SELECT state FROM final_veto ORDER BY at DESC LIMIT 1").fetchone()[0])
        assert last["window"]["observed"] == original["observed"]
        assert db.execute("select count(*) from bet_notices").fetchone()[0] == 1
        v.step(db, None, False)
        assert v.step(db, None, False) == 3600
        assert db.execute("select count(*) from bet_notices").fetchone()[0] == 2


def test_worker_closes_ledger_and_keeps_both_teams_linked(monkeypatch, tmp_path):
    path = tmp_path / "orders.sqlite3"
    monkeypatch.setattr(trade, "STATE", tmp_path)
    db = sqlite3.connect(path)
    trade.initialize(db)
    db.execute("INSERT INTO orders VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
               ("old", "", "title", "no", "title", json.dumps([v.TEAMS[1]]),
                2, 94, 187, "confirmed", 187, "{}", None, None))
    db.commit()
    db.close()
    modules, handles = [], []
    w = window("live")
    option = dict(number=2, team="FURIA", side="yes", ticker=v.PREFIX+"2-FURIA", floor=.409,
                  rank=.1994, fair=.5994, screening_plan=dict(count=1, limit_c=38, max_c=40))
    monkeypatch.setattr(v, "run_module", modules.append)
    raw_book = {"yes_dollars": [[".37","5"]], "no_dollars": [[".62","5"]]}
    monkeypatch.setattr(v, "books", lambda *args: ({option["ticker"]: raw_book}, [option]))
    monkeypatch.setattr(trade, "shared_client", lambda: None)

    def simulated(orders, client, venue, execute, veto_window):
        assert execute and veto_window["timely"]
        assert trade.allowance(orders, v.RISK, v.TEAMS) == 4813
        handles.append(orders)
        return {"debit_c": 40}

    monkeypatch.setattr(trade, "trade", simulated)
    with events.open_journal(tmp_path / "events") as journal:
        events.init_journal(journal)
        monkeypatch.setattr(v, "observe", lambda _: dict(w, observed=w["observed"]-6, order=[None]*5))
        v.step(journal, None, True)
        monkeypatch.setattr(v, "observe", lambda _: dict(w))
        v.step(journal, None, True)
    assert modules == ["live", "paper", "discord_bets"]
    assert len(handles) == 1
    with pytest.raises(sqlite3.ProgrammingError, match="closed"):
        handles[0].execute("SELECT 1")


@pytest.mark.parametrize("fault", ["none", "new_veto", "stale_book", "fee", "roster", "terms",
                                   "started", "paused", "exposure", "lost_depth", "stale_scan"])
def test_one_map_ioc_through_shared_ledger(monkeypatch, tmp_path, fault):
    w = window("live")
    tick = v.PREFIX + "2-FURIA"
    posted = []
    monkeypatch.setattr(trade, "STATE", tmp_path)
    monkeypatch.setattr(trade, "reconcile", lambda *args: [])
    monkeypatch.setattr(trade, "fixtures", lambda _: ([], set(v.TEAMS)))
    monkeypatch.setattr(v, "roster_check", lambda _: ("reviewed", fault == "roster"))
    monkeypatch.setattr(trade, "signals", lambda **kwargs: ([], None if fault == "stale_scan"
                        else dict(roster="reviewed", stages=[], final_pregame=False)))
    observations = iter([w, dict(w, order=ORDER[::-1] if fault == "new_veto" else ORDER)])
    monkeypatch.setattr(v, "observe", lambda _: next(observations))
    monkeypatch.setitem(sys.modules, "odds.kalshi_trade", SimpleNamespace(
        SettlementRefused=ValueError,
        singapore_settlement=lambda ticker, market, final_map: final_map and ticker == tick,
    ))
    monkeypatch.setitem(trade.PDF, "KXCS2MAP", ("ESPORTSWIN", hashlib.sha256(b"terms").hexdigest()))
    if fault == "paused":
        (tmp_path / "PAUSED").touch()
    reads = []

    def public(req):
        assert req.method == "GET"
        path = req.url.path
        headers = {"Date": formatdate(time.time(), usegmt=True)}
        if path.endswith("/orderbook"):
            if tick not in path:
                return httpx.Response(404)
            reads.append(path)
            if fault == "stale_book" and len(reads) > 1:
                headers["Date"] = formatdate(time.time()-6, usegmt=True)
            qty = "0" if fault == "lost_depth" and len(reads) > 1 else "22"
            ask, bid = (".41", ".58") if fault == "fee" else (".62", ".37")
            payload = dict(orderbook_fp=dict(no_dollars=[[ask, qty]], yes_dollars=[[bid, "30"]]))
        elif "/live_data/" in path:
            venue = board()
            if fault == "started":
                venue["details"]["home_score"] = 1
            payload = dict(live_data=venue)
        elif "/series/" in path:
            payload = dict(series=dict(
                contract_terms_url="https://assets.kalshi.com/contract_terms/ESPORTSWIN.pdf",
                product_metadata={"scope": "Map Winner"}, fee_type="quadratic", fee_multiplier=1))
        elif path.endswith(".pdf"):
            return httpx.Response(200, content=b"changed" if fault == "terms" else b"terms")
        elif path.endswith("/exchange/status"):
            payload = dict(trading_active=True, exchange_active=True)
        else:
            pytest.fail(path)
        return httpx.Response(200, headers=headers, json=payload)

    def submit(**kwargs):
        posted.append(kwargs)
        assert kwargs["count"] == 22 and kwargs["ticker"] == tick and kwargs["side"] == "yes"
        assert kwargs["final_max_c"] == 873
        assert kwargs["limit_price_cents"] == 38 and kwargs["final_map"] and kwargs["singapore_major"]
        assert kwargs["submit_before"] > time.monotonic() and not kwargs["dry_run"]
        return dict(order_id="simulated")

    venue = SimpleNamespace(get_market=lambda _: {"yes_sub_title": "FURIA", "event_ticker": v.PREFIX + "2"},
                            get_balance=lambda: 51, place_order=submit)
    monkeypatch.setattr(trade, "wait_order", lambda *args: dict(
        order_id="simulated", client_order_id=posted[0]["client_order_id"], ticker=tick,
        outcome_side="yes", initial_count_fp="22", yes_price_dollars=".38", status="canceled",
        remaining_count_fp="0", fill_count_fp="1", last_update_time="2026-12-13T10:00:00Z"))
    monkeypatch.setattr(trade, "paged", lambda *args, **kwargs: [dict(
        order_id="simulated", ticker=tick, outcome_side="yes", fill_id="fake",
        yes_price_dollars=".38", count_fp="1.00", fee_cost=".02")])
    with sqlite3.connect(":memory:") as orders, httpx.Client(transport=httpx.MockTransport(public)) as client:
        trade.initialize(orders)
        if fault == "exposure":
            orders.execute("INSERT INTO orders VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                           ("earlier", "", "KXCS2-PGLSG26-NAVI", "no", "title", json.dumps([v.TEAMS[1]]),
                            54, 95, 4970, "confirmed", 4970, "{}", None, None))
        if fault == "terms":
            with pytest.raises(ValueError, match="changed series"):
                trade.trade(orders, client, venue, True, veto_window=w)
        else:
            trade.trade(orders, client, venue, True, veto_window=w)
        assert len(posted) == int(fault == "none")
        if posted:
            assert trade.budget(orders)["spent_c"] == 40
            assert trade.allowance(orders, v.RISK, v.TEAMS) == 0
            notice, = discord_bets.fill_notices(orders)
            assert "Map 2 (Inferno)" in notice[1] and "REAL FILL" in notice[1]
