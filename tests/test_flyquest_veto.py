import json
import sqlite3
from datetime import timedelta

import httpx
import pytest

from analysis.singapore_kalshi import flyquest_veto as focus
from analysis.singapore_kalshi.events import init_journal


def feeds():
    teams = {"leftTeam": "FlyQuest", "rightTeam": "Eternal Fire"}
    order = ["de_nuke", "de_anubis", "de_dust2"]
    pgl = dict(
        **teams,
        date="30.11.2026",
        time="16:30",
        timeZone="SGT",
        round="round 4",
        status="upcoming",
        format="BO3",
        leftScore=0,
        rightScore=0,
        maps=[dict(**teams, map=m, leftScore=0, rightScore=0) for m in order],
    )
    bo3 = {
        "id": focus.MID,
        "tournament_id": 6268,
        "status": "upcoming",
        "bo_type": 3,
        "team1": {"name": "Eternal Fire"},
        "team2": {"name": "FlyQuest"},
        "team1_id": 2,
        "team2_id": 1,
        "start_date": "2026-11-30T08:30:00+00:00",
        "team1_score": 0,
        "team2_score": 0,
        "live_coverage": True,
        "games": [
            {
                "match_id": focus.MID,
                "number": i + 1,
                "status": "upcoming",
                "map_name": m,
            }
            for i, m in enumerate(order)
        ],
    }
    return pgl, bo3


def test_veto_withdrawal_disagreement_and_rematch():
    pgl, bo3 = feeds()
    assert focus.fixture_state(pgl, bo3)["confirmed"]
    bo3["games"][1]["map_name"] = None
    pending = focus.fixture_state(pgl, bo3)
    assert pending["order"][1] == "de_anubis" and focus.values(pending) is None
    bo3["games"][1]["map_name"] = "de_cache"
    assert focus.fixture_state(pgl, bo3)["conflict"]
    with pytest.raises(ValueError):
        focus.fixture_state(pgl, {**bo3, "tournament_id": 6269})


def test_map_break_score_orientation_and_live_map():
    pgl, bo3 = feeds()
    pgl.update(leftScore=1, status="live")
    pgl["maps"][0].update(leftScore=13, rightScore=8)
    bo3.update(team2_score=1, status="current")
    bo3["games"][0]["status"] = "finished"
    state = focus.fixture_state(pgl, bo3)
    assert state["score"] == [1, 0] and state["between"]
    assert focus.values(state)[0] == pytest.approx(0.783, abs=0.001)
    bo3["games"][1]["begin_at"] = "2026-11-30T09:30:00Z"
    assert focus.values(focus.fixture_state(pgl, bo3)) is None
    bo3["games"][1].pop("begin_at")
    bo3.update(team1_score=1, team2_score=0)
    assert focus.values(focus.fixture_state(pgl, bo3)) is None


def test_partial_ban_is_visible_and_blocks_contradictory_orders():
    pgl, bo3 = feeds()
    bo3["match_maps"] = [
        {
            "match_id": focus.MID,
            "order": 1,
            "choice_type": 2,
            "team_id": 1,
            "maps": {"map_name": "de_nuke"},
        }
    ]
    s = focus.fixture_state(pgl, bo3)
    assert s["actions"] == [["ban", "de_nuke", "FlyQuest"]]
    assert s["conflict"] and not s["confirmed"]
    for m in pgl["maps"]:
        m["map"] = ""
    for m in bo3["games"]:
        m["map_name"] = None
    pending = focus.fixture_state(pgl, bo3)
    assert (
        not pending["conflict"]
        and not pending["confirmed"]
        and len(pending["actions"]) == 1
    )


@pytest.mark.parametrize("revised", [False, True])
def test_pregame_executor_rechecks_veto_before_preview(
    monkeypatch, tmp_path, capsys, revised
):
    import hashlib
    import sys
    from datetime import UTC
    from email.utils import format_datetime
    from types import SimpleNamespace

    from analysis.singapore_kalshi import trade

    state = focus.fixture_state(*feeds())
    observed = focus.datetime.fromisoformat(state["starts"][0]).astimezone(
        UTC
    ) - timedelta(hours=1)
    monkeypatch.setattr(focus, "now", lambda: observed)
    monkeypatch.setattr(trade, "now", lambda: observed)
    states = iter([state, dict(state, confirmed=not revised)])
    monkeypatch.setattr(focus, "fixture", lambda _: next(states))
    monkeypatch.setattr(trade, "STATE", tmp_path)
    tick = focus.EVENT + "-FLY"
    c = {
        "ticker": tick,
        "risk": focus.RISK,
        "teams": focus.TEAMS,
        "outcome": "match",
        "floor": 0.25,
        "team": "FlyQuest",
        "side": "yes",
    }
    monkeypatch.setattr(trade, "signals", lambda: ([dict(c, risk="unrelated"), c], {}))
    monkeypatch.setattr(trade, "current_fixture", lambda *args: True)
    monkeypatch.setattr(trade, "reconcile", lambda *args: [])
    monkeypatch.setattr(trade, "allowance", lambda *args: 34)
    monkeypatch.setitem(
        sys.modules,
        "odds.kalshi_trade",
        SimpleNamespace(
            SettlementRefused=ValueError, singapore_settlement=lambda *args: True
        ),
    )
    monkeypatch.setitem(
        trade.PDF, "KXCS2GAME", ("ESPORTSWIN", hashlib.sha256(b"terms").hexdigest())
    )

    def respond(req):
        if req.url.path.endswith(".pdf"):
            return httpx.Response(200, content=b"terms")
        if req.url.path.endswith("/orderbook"):
            return httpx.Response(
                200,
                headers={"date": format_datetime(observed, usegmt=True)},
                json={
                    "orderbook_fp": {
                        "yes_dollars": [[".09", "42"]],
                        "no_dollars": [[".90", "42"]],
                    }
                },
            )
        if "/series/" in req.url.path:
            return httpx.Response(
                200,
                json={
                    "series": {
                        "fee_type": "quadratic",
                        "fee_multiplier": 1,
                        "contract_terms_url": "https://assets.kalshi.com/contract_terms/ESPORTSWIN.pdf",
                    }
                },
            )
        return httpx.Response(
            200, json={"exchange_active": True, "trading_active": True}
        )

    venue = SimpleNamespace(
        get_market=lambda _: {"event_ticker": focus.EVENT, "yes_sub_title": "FlyQuest"},
        get_balance=lambda: 50,
    )
    with (
        httpx.Client(transport=httpx.MockTransport(respond)) as client,
        sqlite3.connect(":memory:") as db,
    ):
        trade.initialize(db)
        trade.trade(db, client, venue, False, only_risk=focus.RISK)
        result = capsys.readouterr().out
        if revised:
            assert "No qualifying" in result
        else:
            preview = json.loads(result)["preview"]
            assert (
                preview["risk"] == focus.RISK
                and preview["count"] == 3
                and preview["max_c"] <= 34
            )
        assert not db.execute("SELECT 1 FROM orders").fetchone()


def test_guard_respects_floor_and_eligibility(monkeypatch):
    state = focus.fixture_state(*feeds())
    monkeypatch.setattr(focus, "fixture", lambda client: state)
    monkeypatch.setattr(
        focus,
        "now",
        lambda: focus.datetime.fromisoformat(state["starts"][0]) - timedelta(hours=1),
    )
    c = {"team": "Eternal Fire", "floor": 0.19}
    assert focus.guard(None, c, None)["floor"] <= 0.19
    c.update(team="FlyQuest", floor=0.99)
    assert focus.guard(None, c, None)["floor"] == focus.values(state)[1]
    state["pregame"] = False
    assert focus.guard(None, c, None) is None


def test_veto_alert_persists_once_when_kalshi_unavailable(monkeypatch):
    state = focus.fixture_state(*feeds())
    monkeypatch.setattr(focus, "fixture", lambda c: state)

    def offline(*args):
        raise httpx.ConnectError("unavailable")

    monkeypatch.setattr(focus, "books", offline)
    with sqlite3.connect(":memory:") as db:
        init_journal(db)
        assert focus.step(db, None) == 6
        assert focus.step(db, None) == 6
        notices = db.execute("select body from bet_notices").fetchall()
        assert len(notices) == 1 and "Confirmed veto" in notices[0][0]
        assert (
            json.loads(
                db.execute("select quotes from flyquest_veto limit 1").fetchone()[0]
            )
            == []
        )
