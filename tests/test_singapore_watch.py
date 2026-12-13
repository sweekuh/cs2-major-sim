import json
import threading
from datetime import UTC, datetime
from hashlib import sha256

import httpx
import pytest

from analysis.singapore_kalshi import discord_hooks
from analysis.singapore_kalshi.events import (
    break_open,
    final_round_score,
    init_journal,
    normalize,
    open_journal,
    record,
)
from analysis.singapore_kalshi.inplay import confirming_match
from analysis.singapore_kalshi.live import remaining_series
from analysis.singapore_kalshi.watch import notice, post_local, relay_server


def fixture(status, scores, rounds):
    a, b = "Imperial Esports", "FlyQuest"
    return normalize(
        1,
        {
            "leftTeam": a,
            "rightTeam": b,
            "leftScore": scores[0],
            "rightScore": scores[1],
            "format": "BO3",
            "date": "25.11.2026",
            "time": "16:00",
            "timeZone": "SGT",
            "round": "round 3",
            "status": status,
            "maps": [
                {
                    "leftTeam": a,
                    "rightTeam": b,
                    "map": f"de_map{i}",
                    "leftScore": x,
                    "rightScore": y,
                }
                for i, (x, y) in enumerate(rounds, 1)
            ],
        },
    )


def test_pgl_lifecycle_webhooks_and_duplicate_delivery(tmp_path):
    path = tmp_path / "events.sqlite3"
    key = b"test-only"
    with open_journal(path) as db:
        init_journal(db)
        stamps = {1: "2026-11-25T08:00:00+00:00"}
        frames = [
            fixture("upcoming", [0, 0], []),
            fixture("live", [0, 0], [(2, 1)]),
            fixture("live", [0, 1], [(10, 13)]),
            fixture("end", [0, 2], [(10, 13), (14, 16)]),
        ]
        old = fixture("end", [0, 2], [(10, 13), (14, 16)])
        assert record(db, [dict(old, fixture="prior")], stamps, 0) == []
        for i, frame in enumerate(frames, 1):
            record(db, [frame], stamps, i)
        assert not record(db, [frames[-1]], stamps, 10)
        rows = db.execute("SELECT * FROM events ORDER BY rowid").fetchall()
        assert [r["kind"] for r in rows] == [
            "game_start",
            "map_end",
            "map_end",
            "game_finish",
        ]
        assert "FlyQuest" in notice(json.loads(rows[-1]["payload"]))
        server = relay_server(path, key, 0)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        url = f"http://127.0.0.1:{server.server_port}"
        try:
            with httpx.Client(trust_env=False) as client:
                for r in rows:
                    for _ in range(2):
                        post_local(client, url, key, r["payload"], r["kind"])
                assert client.get(url + "/health").json()["pending_hooks"] == 0
                assert (
                    client.post(url + "/hooks/map_end", content=b"{}").status_code
                    == 403
                )
        finally:
            server.shutdown()
            server.server_close()
            thread.join()
        assert (
            db.execute("SELECT count(*) FROM events WHERE received=1").fetchone()[0]
            == 4
        )


@pytest.mark.parametrize("legacy_announcement", [True, False])
def test_finish_retracted_before_decider(tmp_path, legacy_announcement):
    stamps = {1: "2026-11-27T10:39:00+00:00"}
    opener = fixture("live", [1, 0], [(13, 11)])
    premature = fixture("end", [2, 0], [(13, 11), (11, 0)])
    tied = fixture("live", [1, 1], [(13, 11), (11, 13)])
    final = fixture("end", [1, 2], [(13, 11), (11, 13), (6, 13)])
    with open_journal(tmp_path / "events") as db:
        init_journal(db)
        record(db, [opener], stamps, 0)
        assert not record(db, [premature], stamps, 6)
        if legacy_announcement:
            old_id = sha256(f"pgl-sg26/{opener['fixture']}/game_finish/0".encode()).hexdigest()
            db.execute("INSERT INTO events(id,kind,payload) VALUES(?,?,?)",
                       (old_id, "game_finish", json.dumps(premature)))
            db.commit()
        record(db, [tied], stamps, 12)
        record(db, [final], stamps, 18)
        assert not record(db, [final], stamps, 24)
        history = db.execute("SELECT kind,payload FROM events ORDER BY rowid").fetchall()
        kinds = [r["kind"] for r in history]
        prefix = ["game_finish", "map_end", "result_correction"] if legacy_announcement else ["map_end"]
        assert kinds == prefix + ["map_end", "game_finish"]
        assert json.loads(history[-1]["payload"])["score"] == final["score"]
        if legacy_announcement:
            assert "match is live" in notice(json.loads(history[2]["payload"]))


def test_finished_map_score_correction_emits_once(tmp_path):
    stamps = {1: "2026-11-27T10:39:00+00:00"}
    start = fixture("live", [1, 1], [(13, 6), (17, 19)])
    initial = fixture("end", [1, 2], [(13, 6), (17, 19), (0, 13)])
    corrected = fixture("end", [1, 2], [(13, 6), (17, 19), (9, 13)])
    with open_journal(tmp_path / "events") as db:
        init_journal(db)
        record(db, [start], stamps, 0)
        record(db, [initial], stamps, 6)
        assert len(record(db, [corrected], stamps, 12)) == 1
        assert not record(db, [corrected], stamps, 18)
        history = db.execute("SELECT kind,payload FROM events ORDER BY rowid").fetchall()

    assert [row["kind"] for row in history] == ["map_end", "game_finish", "result_correction"]
    payload = json.loads(history[-1]["payload"])
    assert payload["maps"] == corrected["maps"]
    assert "Final map scores" in notice(payload)
    assert "map3 13–9" in notice(payload)


def test_placeholder_scores_cannot_send_or_suppress_valid_webhooks(tmp_path):
    stamps = {1: "2026-11-25T08:00:00+00:00"}
    upcoming = fixture("upcoming", [0, 0], [])
    early_final = fixture("end", [2, 0], [(0, 0)])
    early_map = fixture("upcoming", [1, 0], [(13, 0)])
    started = fixture("live", [0, 0], [])
    opened = fixture("live", [1, 0], [(13, 9)])
    with open_journal(tmp_path / "events") as db:
        init_journal(db)
        record(db, [upcoming], stamps, 0)
        assert not record(db, [early_final], stamps, 6)
        assert not record(db, [early_map], stamps, 12)
        record(db, [upcoming], stamps, 18)
        for kind, number, payload in (("game_start", 0, early_final), ("map_end", 1, early_map)):
            eid = sha256(f"pgl-sg26/{upcoming['fixture']}/{kind}/{number}".encode()).hexdigest()
            db.execute("INSERT INTO events(id,kind,payload) VALUES(?,?,?)", (eid, kind, json.dumps(payload)))
        db.commit()
        assert len(record(db, [started], stamps, 24)) == 1
        assert len(record(db, [opened], stamps, 30)) == 1
        assert not record(db, [opened], stamps, 36)
        latest = db.execute("SELECT kind,payload FROM events ORDER BY rowid DESC LIMIT 2").fetchall()
    assert [r["kind"] for r in latest] == ["map_end", "game_start"]
    assert json.loads(latest[0]["payload"])["maps"] == opened["maps"]


def test_dust_alias_does_not_publish_a_result_correction(tmp_path):
    stamps = {1: "2026-11-27T10:38:00+00:00"}
    second_map = fixture("live", [1, 1], [(13, 6), (17, 19)])
    result = fixture("end", [1, 2], [(13, 6), (17, 19), (9, 13)])
    result["maps"][-1]["map"] = "de_dust 2"
    with open_journal(tmp_path / "events") as db:
        init_journal(db)
        record(db, [second_map], stamps, 0)
        record(db, [result], stamps, 6)
        result["maps"][-1]["map"] = "de_dust2"
        assert not record(db, [result], stamps, 12)
        assert db.execute("SELECT disputed FROM fixtures").fetchone()[0] == 0


def test_tournament_simulation_rejects_finish_without_deciding_map(monkeypatch):
    from analysis.singapore_kalshi import live

    placeholder = {"leftTeam": "", "rightTeam": "", "status": "upcoming"}
    match = dict(leftTeam="Imperial", rightTeam="Wildcard", round="round 5 match 2",
                 format="BO3", timeZone="SGT", date="27.11.2026", time="16:30",
                 status="end", leftScore=2, rightScore=0)
    match["maps"] = [
        dict(leftTeam="Imperial", rightTeam="Wildcard", map=arena, leftScore=a, rightScore=b)
        for arena, a, b in (("de_dust2", 13, 11), ("de_mirage", 11, 0), ("de_cache", 0, 0))
    ]
    def stage(_client, n):
        rows = [placeholder] * (8 if n == 4 else 33)
        if n == 1:
            rows[0] = match
        return rows

    monkeypatch.setattr(live, "pgl_stage", stage)
    with pytest.raises(ValueError, match="official result for Imperial vs Wildcard"):
        live.fixtures(None)
    match.update(status="upcoming", leftScore=1, rightScore=0)
    with pytest.raises(ValueError, match="Waiting for PGL to confirm Imperial vs Wildcard"):
        live.fixtures(None)
    match.update(status="live", leftScore=1, rightScore=1)
    match["maps"][1]["rightScore"] = 13
    stages, playing = live.fixtures(None)
    assert playing == {"Imperial", "Wildcard"}
    assert stages[0][0].winner is None


def test_trade_window_requires_live_transition_and_untouched_next_map():
    current = fixture("live", [0, 1], [(10, 13), (0, 0)])
    at = datetime.now(UTC)
    stamp = at.isoformat()
    event = dict(
        **current,
        kind="map_end",
        number=1,
        timely=True,
        disputed=False,
        observed=at.timestamp(),
        published=stamp,
    )
    assert break_open(event, current, stamp)
    assert not break_open(event, fixture("live", [0, 1], [(10, 13), (1, 0)]), stamp)
    assert not break_open(dict(event, timely=False), current, stamp)
    assert not break_open(dict(event, observed=at.timestamp() - 91), current, stamp)
    assert not break_open(dict(event, disputed=True), current, stamp)
    match = {
        "id": 42,
        "tournament_id": 6269,
        "status": "current",
        "live_coverage": True,
        "bo_type": 3,
        "team1": {"name": "Imperial"},
        "team2": {"name": "FlyQuest"},
        "team1_id": 5,
        "team2_id": 11,
        "team1_score": 0,
        "team2_score": 1,
        "start_date": event["start"],
        "games": [
            {
                "number": 1,
                "status": "finished",
                "match_id": 42,
                "map_name": "de_map1",
                "winner_team_clan": {"team_id": 11},
                "winner_clan_score": 13,
                "loser_clan_score": 10,
            },
            {"number": 2, "status": "upcoming", "match_id": 42},
            {"number": 3, "status": "upcoming", "match_id": 42},
        ],
    }
    assert confirming_match([match], event) == "42"
    assert confirming_match([match, match], event) is None
    assert confirming_match([dict(match, team2_score=0)], event) is None
    legacy = {**event, "maps": [{**event["maps"][0], "map": "de_dust 2"}]}
    dust = {**current, "maps": [{**current["maps"][0], "map": "de_dust2"}]}
    maps = [{**match["games"][0], "map_name": "de_dust2"}, *match["games"][1:]]
    assert break_open(legacy, dust, stamp)
    assert confirming_match([{**match, "games": maps}], legacy) == "42"
    maps[0]["loser_clan_score"] = 9
    assert confirming_match([{**match, "games": maps}], legacy) is None
    match["games"][1]["begin_at"] = stamp
    assert confirming_match([match], event) is None


def test_remaining_probabilities_and_map_terminal_scores():
    assert remaining_series(0.6, 3, 1, 0) == pytest.approx(0.84)
    assert remaining_series(0.6, 3, 0, 1) == pytest.approx(0.36)
    assert remaining_series(0.6, 5, 2, 2) == pytest.approx(0.6)
    assert remaining_series(0.6, 3, 1, 2) == 0
    assert final_round_score(13, 11) and final_round_score(19, 16)
    assert not final_round_score(13, 12) and not final_round_score(15, 13)


@pytest.mark.parametrize("wins,losses", [(2, 0), (0, 2), (1, 2), (2, 1), (2, 2)])
def test_swiss_record_requires_complete_matching_rounds(wins, losses):
    from analysis.singapore_kalshi.inplay import swiss_record

    game = dict(stage=2, bo=3, round=f"round {wins + losses + 1}", teams=["A", "B"], fixture="2/A/B")
    if (wins, losses) == (2, 2):
        game["round"] = "round 5 match 3"
    rows = [game]
    for team in game["teams"]:
        for n in range(1, wins + losses + 1):
            rows.append(dict(fixture=f"{team}/other{n}", teams=[team, f"other{n}"],
                             round="opening round m1" if n == 1 else f"round {n}",
                             status="end", consistent=True, score=[1, 0] if n <= wins else [0, 1]))
    assert swiss_record(rows, game) == (wins, losses)
    assert swiss_record(rows[:-1], game) is None
    assert swiss_record(rows + [rows[-1]], game) is None
    assert swiss_record([*rows[:-1], dict(rows[-1], consistent=False)], game) is None
    assert swiss_record([*rows[:-1], dict(rows[-1], score=rows[-1]["score"][::-1])], game) is None


@pytest.mark.parametrize("record,allowed", [((2, 1), {"yes"}), ((1, 2), {"no"}),
                                              ((2, 2), {"yes", "no"}), (None, set())])
def test_break_futures_use_the_correct_team_and_side_without_a_match_listing(monkeypatch, record, allowed):
    from analysis.singapore_kalshi import inplay

    event = dict(kind="map_end", status="live", consistent=True, teams=["FlyQuest", "Imperial"], stage=2,
                 start="2026-11-30T06:00:00Z", bo=3, score=[1, 0], id="break")
    monkeypatch.setattr(inplay, "confirm_break", lambda *args: ("42", record))
    monkeypatch.setattr(inplay, "roster_check", lambda *_: ("hash", False))
    monkeypatch.setattr(inplay, "fitted_prior", lambda: {})
    monkeypatch.setattr(inplay, "conditional_fair", lambda *args: {"p": .80, "low": .65, "high": .90})
    monkeypatch.setattr(inplay, "catalog", lambda *_: ({}, {}, []))
    event_ticker = inplay.EVENTS["stage3"]
    market = dict(event_ticker=event_ticker, status="active", yes_ask_dollars=".05", no_ask_dollars=".05")
    markets = [dict(market, ticker=event_ticker + "-" + t, yes_sub_title=t) for t in event["teams"]]
    monkeypatch.setattr(inplay, "get", lambda *args: {"markets": [*markets, dict(markets[0], event_ticker="wrong")]})
    routes, context = inplay.candidates(None, event)
    assert context == ("42", record)
    assert len(routes) == 2 * len(allowed)
    assert {r["side"] for r in routes} == allowed
    for r in routes:
        backs_fly = (r["side"] == "yes") == (r["team"] == "FlyQuest")
        assert r["floor"] == pytest.approx(.65 if backs_fly else .10)
        assert r["fair"] == pytest.approx(.80 if backs_fly else .20)
        assert r["fair_kind"] == ("point" if record == (2, 2) else "lower_bound")
        assert r["risk"] == "fixture-42" and r["teams"] == event["teams"]


def test_simulation_refresh_keeps_events_that_arrive_during_the_run(
    tmp_path, monkeypatch
):
    from types import SimpleNamespace

    from analysis.singapore_kalshi import watch

    with open_journal(tmp_path / "events") as db:
        init_journal(db)

        def event(key):
            with db:
                db.execute(
                    "INSERT INTO events(id,kind,payload,received) VALUES(?,'map_end','{}',1)",
                    (key,),
                )

        event("map1")
        monkeypatch.setattr(
            watch.subprocess, "run", lambda *a, **kw: SimpleNamespace(returncode=1)
        )
        with pytest.raises(RuntimeError, match="refresh"):
            watch.refresh_tournament(db, None)
        assert db.execute("SELECT simulation FROM events").fetchone()[0] == 0

        def run(cmd, **kw):
            assert cmd[-1] == "analysis.singapore_kalshi.live"
            event("map2")
            return SimpleNamespace(returncode=0)

        monkeypatch.setattr(watch.subprocess, "run", run)
        watch.refresh_tournament(db, None)
        assert dict(db.execute("SELECT id,simulation FROM events")) == {
            "map1": 1,
            "map2": 0,
        }


def test_discord_recovers_missing_receipt_without_reposting(tmp_path):
    calls = []

    def respond(request):
        if request.method == "GET":
            return httpx.Response(
                200,
                json=[{"id": "99", "webhook_id": "hook", "embeds": calls[0]["embeds"]}],
            )
        calls.append(json.loads(request.content))
        raise httpx.ReadTimeout("response lost")

    with (
        open_journal(tmp_path / "events") as db,
        httpx.Client(transport=httpx.MockTransport(respond)) as client,
    ):
        init_journal(db)
        args = db, client, ("42", {}), ("hook", "test-only"), "1" * 64, "game ended"
        with pytest.raises(httpx.ReadTimeout):
            discord_hooks.deliver(*args)
        assert discord_hooks.deliver(*args) == "99"
        assert discord_hooks.deliver(*args) == "99"
    assert len(calls) == 1 and calls[0]["allowed_mentions"] == {"parse": []}


@pytest.mark.parametrize(
    "book_after_result,break_still_open,expected",
    [(False, True, 0), (True, False, 0), (True, True, 1)],
)
@pytest.mark.parametrize("outcome", ["match", "stage3"])
def test_map_break_execution_uses_shared_order_budget_and_final_state_check(
    monkeypatch, tmp_path, book_after_result, break_still_open, expected, outcome
):
    import hashlib
    import sys
    import time
    from email.utils import formatdate
    from types import SimpleNamespace

    from analysis.singapore_kalshi import inplay, trade

    tick = "KXCS2GAME-26NOV250300FLYIMP-FLY" if outcome == "match" else "KXCS2QUALIFIERS-26PGLSGS3-FLY"
    context = ("42", (2, 1))
    candidate = {
        "ticker": tick,
        "teams": ["FlyQuest", "Imperial"],
        "team": "FlyQuest",
        "side": "yes",
        "outcome": outcome,
        "risk": "fixture-42",
        "floor": 0.65,
        "fixture": "42",
        "fair": 0.73,
        "fair_kind": "point" if outcome == "match" else "lower_bound",
        "stage_record": context[1],
        "series_winner": "FlyQuest",
    }
    monkeypatch.setattr(trade, "STATE", tmp_path)
    monkeypatch.setattr(inplay, "candidates", lambda *a: ([candidate], context))
    monkeypatch.setattr(
        inplay, "confirm_break", lambda *a: context if break_still_open else ("42", (1, 2))
    )
    monkeypatch.setattr(trade, "roster_check", lambda *a: ("hash", False))
    monkeypatch.setattr(trade, "reconcile", lambda *a: [])
    monkeypatch.setitem(
        sys.modules,
        "odds.kalshi_trade",
        SimpleNamespace(
            SettlementRefused=ValueError, singapore_settlement=lambda *a: True
        ),
    )
    monkeypatch.setitem(
        trade.PDF, tick.split("-")[0], ("ESPORTSWIN", hashlib.sha256(b"terms").hexdigest())
    )
    now_ts = time.time()
    book_at = now_ts - (0 if book_after_result else 5)
    event = {"published": datetime.fromtimestamp(now_ts - 3, UTC).isoformat(), "observed": now_ts - 2}

    def public_response(req):
        assert req.url.host in ("external-api.kalshi.com", "assets.kalshi.com")
        p = req.url.path
        if p.endswith("ESPORTSWIN.pdf"):
            return httpx.Response(200, content=b"terms")
        if "/series/" in p:
            return httpx.Response(
                200,
                json={
                    "series": {
                        "contract_terms_url": "https://assets.kalshi.com/contract_terms/ESPORTSWIN.pdf",
                        "fee_type": "quadratic",
                        "fee_multiplier": 1,
                    }
                },
            )
        if p.endswith("/orderbook"):
            return httpx.Response(
                200,
                headers={"Date": formatdate(book_at, usegmt=True)},
                json={
                    "orderbook_fp": {
                        "yes_dollars": [[".39", "10"]],
                        "no_dollars": [[".60", "10"]],
                    }
                },
            )
        return httpx.Response(
            200, json={"exchange_active": True, "trading_active": True}
        )

    placements = []

    class Venue:
        def get_market(self, ticker):
            return {
                "event_ticker": ticker.rsplit("-", 1)[0],
                "yes_sub_title": "FlyQuest",
            }

        def get_balance(self):
            return 25

        def place_order(self, **kw):
            placements.append(kw)
            return {"order_id": "o"}

        def _request(self, *args, **kw):
            return {
                "order": {
                    "client_order_id": placements[0]["client_order_id"],
                    "ticker": tick,
                    "outcome_side": "yes",
                    "initial_count_fp": "5",
                    "yes_price_dollars": ".40",
                    "status": "executed",
                    "remaining_count_fp": "0",
                    "order_id": "o",
                    "fill_count_fp": "5",
                    "last_update_time": "2026-11-25T08:45:00Z",
                }
            }

        def _paged_status(self, *args, **kwargs):
            return [
                {
                    "ticker": tick,
                    "order_id": "o",
                    "outcome_side": "yes",
                    "yes_price_dollars": ".40",
                    "count_fp": "5",
                    "fee_cost": ".084",
                    "fill_id": "f",
                }
            ], True

    with (
        open_journal(tmp_path / "orders") as db,
        httpx.Client(transport=httpx.MockTransport(public_response)) as client,
    ):
        trade.initialize(db)
        quotes = []
        for _ in range(2):
            trade.trade(
                db,
                client,
                Venue(),
                True,
                map_event=event,
                record_quote=lambda c, e: quotes.append(
                    (c["ticker"], e["plan"]["max_c"])
                ),
            )
        assert len(placements) == expected
        assert bool(quotes) == book_after_result
        assert (
            db.execute("SELECT coalesce(sum(debit_c),0) FROM orders").fetchone()[0]
            == 209 * expected
        )
