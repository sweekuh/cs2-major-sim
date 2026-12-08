"""Offline regression cases for live-state conditioning and prospective paper fills."""

import json
from dataclasses import replace
from datetime import datetime
from decimal import Decimal

import numpy as np
import pytest

from analysis.singapore_live import feed, price, watch
from engine.swiss import simulate_stage
from engine.teams import Team, load_stage


@pytest.fixture(autouse=True)
def _no_kalshi_map_markets(monkeypatch):
    """Keep these cases offline: the map-score family is covered in test_singapore_live.py."""
    monkeypatch.setattr(price.mk, "kalshi_bo3_markets", lambda *_: {})
    monkeypatch.setattr(price.mk, "kalshi_series_multiplier", lambda *_: Decimal("1"))


def stage_at_round_three(path=None, stage=1):
    teams, _ = load_stage(path or price.FIXTURE)
    by_id = {t.id: t for t in teams}
    fixtures, locks, wins = {}, {}, {t.id: 0 for t in teams}
    for rnd in (1, 2, 3):
        pairings = []
        fresh = [Team(t.id, t.name, t.seed, t.rating) for t in teams]
        simulate_stage(fresh, None, price.S, np.random.default_rng(0), locks, pairings_out=pairings)
        for pair in pairings[rnd - 1]:
            a, b = sorted(pair)
            key = f"r{rnd}-{a}-{b}"
            decider = wins[a] in (0, 2) and rnd == 3
            f = feed.Fixture(key, stage, f"round {rnd}", rnd, 3 if decider else 1,
                             "2026-11-25T00:00:00+00:00", "upcoming", by_id[a].name, by_id[b].name,
                             (0, 0), ())
            if rnd < 3:
                locks[pair] = a
                wins[a] += 1
                f = replace(f, status="end", score=(1, 0))
            elif wins[a] == 2:
                target = f
            fixtures[key] = f
    return fixtures, target


def poly_market(team):
    return {"venue": "polymarket", "market": "target-3-0", "family": "3-0", "team": team,
            "question": "Stage 1 record?", "rules": "Finishes Stage 1 at 3-0", "tokens": ["yes", "no"],
            "closed": False, "accepting": True, "volume": 100, "fee_rate": 0.05}


def book(ask, shares=100):
    return {"bids": [(ask / 2, shares)], "asks": [(ask, shares)]}


def test_snapshot_conditions_the_break_and_holds_mid_map(monkeypatch, tmp_path):
    fixtures, f = stage_at_round_three()
    # This case exercises map-break conditioning through a Polymarket market; the live default
    # records Kalshi entries only.
    monkeypatch.setattr(price, "PAPER_VENUES", {"kalshi", "polymarket"})
    monkeypatch.setattr(price, "STATE", tmp_path)
    monkeypatch.setattr(watch, "STATE", tmp_path)
    monkeypatch.setattr(price, "N_SIMS", 1600)
    monkeypatch.setattr(price, "SCENARIOS", {"base": (1.0, 0.3)})
    monkeypatch.setattr(feed, "fetch", lambda *_: (fixtures, {1: "test"}))
    monkeypatch.setattr(price.mk, "poly_events", lambda *_: [])
    monkeypatch.setattr(price.mk, "poly_matches", lambda *_: {})
    monkeypatch.setattr(price.mk, "poly_derivatives", lambda *_: [poly_market(f.a)])
    monkeypatch.setattr(price.mk, "kalshi_matches", lambda *_: {})
    monkeypatch.setattr(price.mk, "kalshi_qualify", lambda *_: ([], Decimal("1")))
    monkeypatch.setattr(price.mk, "poly_books", lambda client, tokens: {t: book(.01) for t in tokens})
    probs = []
    for score, first in [((1, 0), (13, 8)), ((0, 1), (8, 13))]:
        fixtures[f.key] = replace(f, status="upcoming", score=score, underway=False,  # bo3.gg: between maps
                                  maps=(("nuke", *first), ("dust2", 0, 0), ("inferno", 0, 0)))
        snap = price.snapshot("map_end", quiet=True)
        probs.append(snap["quotes"][0]["fair"])
        row = next(row for row in snap["matches"] if row["key"] == f.key)
        assert row["source"] == "remaining maps" and row["score"] == list(score)
        assert row["p_a_low"] <= row["p_a"] <= row["p_a_high"]
        assert all(s["in_play"] for s in snap["signals"])
    assert probs[0] > probs[1] + .25
    entries = (tmp_path / "entries.jsonl").read_text()
    fixtures[f.key] = replace(fixtures[f.key], maps=(("nuke", 8, 13), ("dust2", 2, 4), ("inferno", 0, 0)))
    snap = price.snapshot("round_update", quiet=True)
    assert f.key in snap["entry_hold"]
    assert snap["signals"] == [] and snap["pickem"] is None
    assert (tmp_path / "entries.jsonl").read_text() == entries
    assert not price.at_map_break(replace(fixtures[f.key], maps=(("nuke", 8, 13),)))


def test_score_lag_keeps_in_play_price_out_of_prematch_strengths(monkeypatch, tmp_path):
    fixtures, f = stage_at_round_three()
    fixtures[f.key] = replace(f, status="upcoming", maps=(("nuke", 8, 1),))
    monkeypatch.setattr(price, "STATE", tmp_path)
    monkeypatch.setattr(watch, "STATE", tmp_path)
    monkeypatch.setattr(feed, "fetch", lambda *_: (fixtures, {}))
    monkeypatch.setattr(price.mk, "poly_events", lambda *_: [])
    moneyline = {"closed": False, "accepting": True, "outcomes": [f.a, f.b], "tokens": ["a", "b"],
                 "bo": 3, "start": f.start, "slug": "fixture"}
    monkeypatch.setattr(price.mk, "poly_matches", lambda *_: {(1, frozenset((f.a, f.b))): moneyline})
    monkeypatch.setattr(price.mk, "poly_derivatives", lambda *_: [])
    monkeypatch.setattr(price.mk, "poly_books", lambda *_: {"a": {"bids": [(.9, 10)], "asks": [(.92, 10)]}})
    monkeypatch.setattr(price.mk, "kalshi_matches", lambda *_: {})
    monkeypatch.setattr(price.mk, "kalshi_qualify", lambda *_: ([], Decimal("1")))
    monkeypatch.setattr(price, "closing_price", lambda *_: .42)
    fit = price.fit_strengths
    def check_inputs(teams, observations, scale, lam):
        assert [o[2] for o in observations] == [.42]
        return fit(teams, observations, scale, lam)
    monkeypatch.setattr(price, "fit_strengths", check_inputs)
    monkeypatch.setattr(price, "N_SIMS", 20)
    snap = price.snapshot("tick", quiet=True)
    assert next(row for row in snap["matches"] if row["key"] == f.key)["p_a"] == pytest.approx(.91)


@pytest.mark.parametrize("venue", ["polymarket", "kalshi"])
@pytest.mark.parametrize("change", ["better", "worse", "thin", "closed", "terms", "score"])
def test_freeze_rechecks_size_price_terms_and_pgl(venue, change, monkeypatch):
    fixtures, f = stage_at_round_three()
    poly = poly_market(f.a)
    km = {"venue": "kalshi", "family": "qualify", "team": f.a, "market": "qual-K",
          "rules": "Advances to Stage 2", "status": "active"}
    original = poly if venue == "polymarket" else km
    fresh = dict(original)
    if change == "closed":
        fresh.update(closed=True, accepting=False, status="finalized")
    if change == "terms":
        fresh["rules"] = "Other settlement"
    signal = {"venue": venue, "market": original["market"], "side": "yes", "shares": 20 if venue == "polymarket" else 10,
              "worst_fair": .6, "unit_cost": .5, "avg": .49, "edge": .1}
    if venue == "polymarket":
        signal["token"] = "yes"
    ask = .90 if change == "worse" else .4
    qty = 1 if change == "thin" else 100
    monkeypatch.setattr(price.mk, "poly_events", lambda *_: [])
    monkeypatch.setattr(price.mk, "poly_derivatives", lambda *_: [fresh])
    monkeypatch.setattr(price.mk, "poly_books", lambda *_: {"yes": book(ask, qty)})
    monkeypatch.setattr(price.mk, "kalshi_qualify", lambda *_: ([fresh], Decimal("1")))
    monkeypatch.setattr(price.mk, "kalshi_book", lambda *_: {"no_dollars": [[round(1-ask, 2), qty]]})
    checked = dict(fixtures)
    if change == "score":
        checked[f.key] = replace(f, status="live", maps=(("nuke", 4, 1),))
    monkeypatch.setattr(feed, "fetch", lambda *_: (checked, {}))
    entries, hold = price.confirm_signals(None, [signal], fixtures, {}, {(venue, original["market"]): original})
    if change == "better":
        assert len(entries) == 1 and hold is None
        entry = entries[0]
        assert entry["avg"] == .4
        assert entry["unit_cost"] == pytest.approx(.412 if venue == "polymarket" else .417)
        assert entry["edge"] == pytest.approx(.6 - entry["unit_cost"])
        assert datetime.fromisoformat(entry["quote_observed_at"]) <= datetime.fromisoformat(entry["state_observed_at"])
        assert entry["at"] == entry["state_observed_at"]
    else:
        assert entries == []


def test_live_input_moves_before_freeze(monkeypatch):
    fixtures, f = stage_at_round_three()
    poly = poly_market(f.a)
    signal = {"venue": "polymarket", "market": poly["market"], "token": "yes", "side": "yes", "shares": 20,
              "worst_fair": .9}
    monkeypatch.setattr(price.mk, "poly_events", lambda *_: [])
    monkeypatch.setattr(price.mk, "poly_derivatives", lambda *_: [poly])
    monkeypatch.setattr(price.mk, "poly_matches", lambda *_: {})
    monkeypatch.setattr(price.mk, "poly_books", lambda *_: {"yes": book(.1)})
    monkeypatch.setattr(price.mk, "kalshi_matches", lambda *_: {f.key: {"quotes": {f.a: (.43, .45)}}})
    entries, hold = price.confirm_signals(None, [signal], fixtures, {f.key: .8}, {("polymarket", poly["market"]): poly})
    assert not entries and "live match price changed" in hold


def test_fee_refresh_uses_full_precision_for_edge(monkeypatch):
    poly = poly_market("NIP")
    fresh = {**poly, "fee_rate": .05}
    original = {**poly, "fee_rate": 0.0}
    # 40-cent takes cost .412 after fees; rounding fair first would create a 2c signal.
    signal = {"venue": "polymarket", "market": poly["market"], "side": "yes", "shares": 20,
              "token": "yes", "worst_fair": .431999, "unit_cost": .4}
    monkeypatch.setattr(price.mk, "poly_events", lambda *_: [])
    monkeypatch.setattr(price.mk, "poly_derivatives", lambda *_: [fresh])
    monkeypatch.setattr(price.mk, "poly_books", lambda *_: {"yes": book(.4)})
    monkeypatch.setattr(feed, "fetch", lambda *_: ({}, {}))
    entries, _ = price.confirm_signals(None, [signal], {}, {}, {("polymarket", poly["market"]): original})
    assert entries == []


def test_grade_on_fresh_checkout(monkeypatch, tmp_path):
    state = tmp_path / "state"
    monkeypatch.setattr(price, "STATE", state)
    monkeypatch.setattr(feed, "fetch", lambda *_: ({}, {}))
    assert price.grade()["entries"] == 0
    assert json.loads((state / "graded.json").read_text())["settled"] == 0


def test_small_live_move_raises_the_bar_instead_of_blocking(monkeypatch):
    """In-play prices tick constantly; a move within tolerance only raises the required edge."""
    fixtures, f = stage_at_round_three()
    poly = poly_market(f.a)
    monkeypatch.setattr(price.mk, "poly_events", lambda *_: [])
    monkeypatch.setattr(price.mk, "poly_derivatives", lambda *_: [poly])
    monkeypatch.setattr(price.mk, "poly_matches", lambda *_: {})
    monkeypatch.setattr(price.mk, "poly_books", lambda *_: {"yes": book(.5)})
    monkeypatch.setattr(price.mk, "kalshi_matches", lambda *_: {f.key: {"quotes": {f.a: (.80, .82)}}})
    monkeypatch.setattr(feed, "fetch", lambda *_: (fixtures, {1: "test"}))
    terms = {("polymarket", poly["market"]): poly}
    cost = .5 + .05 * .5 * .5
    # The quote moved 1 cent (0.80 -> 0.81). An edge of 2.5 cents fails (needs 2 + 1); 3.5 passes.
    thin = {"venue": "polymarket", "market": poly["market"], "token": "yes", "side": "yes", "shares": 20,
            "worst_fair": cost + .025}
    assert price.confirm_signals(None, [thin], fixtures, {f.key: .80}, terms)[0] == []
    wide = {**thin, "worst_fair": cost + .035}
    entries, hold = price.confirm_signals(None, [wide], fixtures, {f.key: .80}, terms)
    assert hold is None and len(entries) == 1 and entries[0]["live_price_drift"] == pytest.approx(.01)


def test_the_pricer_follows_the_latest_drawn_stage(monkeypatch, tmp_path):
    """From November 30 the pricer trades Kalshi's reach-Stage-3 futures; Stage 1 is history."""
    fixtures, f = stage_at_round_three(price.STAGES[2]["fixture"], stage=2)
    done = feed.Fixture("s1-00", 1, "opening round m1", 1, 1, "2026-11-24T04:00:00+00:00", "end",
                        "HEROIC", "Imperial", (1, 0), (("de_nuke", 13, 5),))
    monkeypatch.setattr(price, "STATE", tmp_path)
    monkeypatch.setattr(watch, "STATE", tmp_path)
    monkeypatch.setattr(price, "N_SIMS", 1600)
    monkeypatch.setattr(price, "SCENARIOS", {"base": (1.0, 0.3)})
    monkeypatch.setattr(feed, "fetch", lambda *_: ({done.key: done, **fixtures}, {1: "t1", 2: "t2"}))
    monkeypatch.setattr(price.mk, "poly_events", lambda *_: [])
    monkeypatch.setattr(price.mk, "poly_matches", lambda *_: {})
    monkeypatch.setattr(price.mk, "poly_derivatives", lambda *_: pytest.fail("Stage 2 has no Polymarket derivatives"))
    monkeypatch.setattr(price.mk, "kalshi_matches", lambda *_: {})
    monkeypatch.setattr(price.mk, "kalshi_bo3_markets", lambda *_: pytest.fail("Stage 2 trades no map markets"))
    events = []
    rows = [{"venue": "kalshi", "family": "qualify", "team": f.a, "market": "S3-A", "status": "active",
             "rules": "reach Stage 3"},
            # The reach-Stage-3 event also lists Stage 1 teams; they are not Stage 2 teams.
            {"venue": "kalshi", "family": "qualify", "team": "HEROIC", "market": "S3-HERO", "status": "active",
             "rules": "reach Stage 3"}]

    def qualify(client, event):
        events.append(event)
        return [dict(r) for r in rows], Decimal("1")

    monkeypatch.setattr(price.mk, "kalshi_qualify", qualify)
    monkeypatch.setattr(price.mk, "kalshi_book", lambda client, ticker: {"no_dollars": [[0.95, 100]], "yes_dollars": [[0.01, 100]]})
    snap = price.snapshot("fixture_set", quiet=True)
    assert snap["stage"] == 2 and snap["feed_updated"] == "t2"
    assert set(events) == {price.STAGES[2]["kalshi"]} and len(events) == 2  # scan and recheck
    assert [q["team"] for q in snap["quotes"]] == [f.a]
    entry, = [json.loads(x) for x in (tmp_path / "entries.jsonl").read_text().splitlines()]
    assert (entry["stage"], entry["team"], entry["side"], entry["in_play"]) == (2, f.a, "yes", False)
    card = json.loads(price.STAGES[2]["card"].read_text())["card"]
    assert snap["pickem"]["max_possible"] <= sum(map(len, card.values()))


def test_stage_markets_raise_only_when_a_stage_team_is_lost_to_an_unknown_name():
    """kalshi_qualify passes unknown names through; the stage filter is where strictness belongs."""
    stage = {"Nemiga": 1, "G2": 2}
    rows = [{"team": "Nemiga", "market": "A"}, {"team": "G2", "market": "B"}, {"team": "Some Invitee", "market": "C"}]
    assert [m["market"] for m in price.stage_markets(rows, stage, "EV")] == ["A", "B"]  # other-stage name: fine
    assert price.stage_markets(rows[:1], stage, "EV") == rows[:1]  # a team the event does not list: fine
    with pytest.raises(KeyError, match="G2"):  # G2 lost to a spelling names.py does not know
        price.stage_markets([rows[0], {"team": "G2 Esports Club", "market": "B"}], stage, "EV")


def played_rounds(path, stage, rounds):
    """Every match of the first ``rounds`` Swiss rounds, ended; the lower team id wins each."""
    teams, _ = load_stage(path)
    by_id = {t.id: t for t in teams}
    fixtures, locks = {}, {}
    for rnd in range(1, rounds + 1):
        pairings = []
        fresh = [Team(t.id, t.name, t.seed, t.rating) for t in teams]
        simulate_stage(fresh, None, price.S, np.random.default_rng(0), locks, pairings_out=pairings)
        for pair in pairings[rnd - 1]:
            a, b = sorted(pair)
            locks[pair] = a
            key = f"r{rnd}-{a}-{b}"
            fixtures[key] = feed.Fixture(key, stage, f"round {rnd}", rnd, 1, "2026-11-28T00:00:00+00:00", "end",
                                         by_id[a].name, by_id[b].name, (1, 0), ())
    return fixtures


def test_a_stage_is_decided_only_when_every_team_has_three_wins_or_losses():
    """After round 4 on November 30 every drawn match had ended, but round 5 was not drawn yet."""
    path = price.STAGES[2]["fixture"]
    for rounds, known in ((3, 4), (4, 10)):
        fixtures = played_rounds(path, 2, rounds).values()
        assert len(price.decided_teams(fixtures)) == known
        assert not price.stage_decided(fixtures)
    done = played_rounds(path, 2, 5).values()
    assert len(done) == 33 and len(price.decided_teams(done)) == 16 and price.stage_decided(done)


def test_between_rounds_the_pricer_enters_only_teams_still_playing_for_a_place(monkeypatch, tmp_path):
    """A stale YES ask on a qualified team is not a forecast; a 2-2 team's is."""
    fixtures = played_rounds(price.STAGES[2]["fixture"], 2, 4)
    wins = {}
    for f in fixtures.values():
        wins[f.winner] = wins.get(f.winner, 0) + 1
    teams = {t for f in fixtures.values() for t in (f.a, f.b)}
    qualified = sorted(t for t in teams if wins.get(t, 0) == 3)[0]
    open_team = sorted(teams - price.decided_teams(fixtures.values()))[0]
    monkeypatch.setattr(price, "STATE", tmp_path)
    monkeypatch.setattr(watch, "STATE", tmp_path)
    monkeypatch.setattr(price, "N_SIMS", 1600)
    monkeypatch.setattr(price, "SCENARIOS", {"base": (1.0, 0.3)})
    monkeypatch.setattr(feed, "fetch", lambda *_: (fixtures, {2: "t2"}))
    monkeypatch.setattr(price.mk, "poly_events", lambda *_: [])
    monkeypatch.setattr(price.mk, "poly_matches", lambda *_: {})
    monkeypatch.setattr(price.mk, "kalshi_matches", lambda *_: {})
    rows = [{"venue": "kalshi", "family": "qualify", "team": t, "market": f"S3-{i}", "status": "active",
             "rules": "reach Stage 3"} for i, t in enumerate((qualified, open_team))]
    monkeypatch.setattr(price.mk, "kalshi_qualify", lambda *_: ([dict(r) for r in rows], Decimal("1")))
    # Both books offer YES at 5 cents.
    monkeypatch.setattr(price.mk, "kalshi_book", lambda client, ticker: {"no_dollars": [[0.95, 100]],
                                                                         "yes_dollars": [[0.01, 100]]})
    snap = price.snapshot("match_finish", quiet=True)
    assert snap["entry_hold"] is None
    quotes = {q["team"]: q for q in snap["quotes"]}
    assert quotes[qualified]["decided"] and quotes[qualified]["fair"] == 1.0
    assert quotes[qualified]["yes_edge"] > price.EDGE_MIN and not quotes[open_team]["decided"]
    entries = [json.loads(x) for x in (tmp_path / "entries.jsonl").read_text().splitlines()]
    assert [(e["stage"], e["team"], e["side"]) for e in entries] == [(2, open_team, "yes")]


def test_grade_settles_each_entry_by_its_own_stage(monkeypatch, tmp_path):
    """NIP went 3-0 in Stage 1; that record must not settle a Stage 2 NIP entry."""
    def match(key, stage, rnd, a, b, winner):
        score = (1, 0) if winner == a else (0, 1)
        return feed.Fixture(key, stage, f"round {rnd}", rnd, 1, "2026-11-28T04:00:00+00:00", "end", a, b, score,
                            (("de_nuke", *((13, 7) if winner == a else (7, 13))),))
    stage1 = {f"s1-{i}": match(f"s1-{i}", 1, i, "NIP", f"T{i}", "NIP") for i in (1, 2, 3)}
    stage2 = {"s2-1": match("s2-1", 2, 1, "Nemiga", "NIP", "NIP"), "s2-2": match("s2-2", 2, 2, "G2", "NIP", "G2"),
              "s2-3": match("s2-3", 2, 3, "NIP", "MIBR", "NIP")}
    entry = {"venue": "kalshi", "family": "qualify", "team": "NIP", "side": "yes", "shares": 10, "unit_cost": .5}
    monkeypatch.setattr(price, "STATE", tmp_path)
    (tmp_path / "entries.jsonl").write_text("\n".join(json.dumps(e) for e in ({**entry, "market": "S2-NIP"},
                                                                          {**entry, "market": "S3-NIP", "stage": 2})) + "\n")
    monkeypatch.setattr(feed, "fetch", lambda *_: ({**stage1, **stage2}, {}))
    out = price.grade()
    assert [(r["market"], r["record"]) for r in out["rows"]] == [("S2-NIP", (3, 0))]
    assert out["stage2_hypothesis_kalshi_qualify_in_play"]["settled"] == 0
    stage2["s2-4"] = match("s2-4", 2, 4, "NIP", "Liquid", "NIP")
    out = price.grade()
    assert sorted((r["market"], tuple(r["record"])) for r in out["rows"]) == [("S2-NIP", (3, 0)), ("S3-NIP", (3, 1))]
    assert out["stage2_control_kalshi_qualify_not_in_play"] == {"settled": 1, "pnl_usd": 5.0, "mean_per_share": 0.5,
                                                               "se_per_share": None}
    assert out["control_kalshi_qualify_not_in_play"]["settled"] == 1
