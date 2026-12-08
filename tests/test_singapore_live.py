"""Offline checks for the live watcher and pricer (no network)."""

import json
from dataclasses import replace

import numpy as np
import pytest

from analysis.singapore_live import feed, markets as mk, price
from analysis.singapore_live.names import canon
from analysis.singapore_live.watch import diff


def fx(key="s1-20", status="upcoming", score=(0, 0), maps=(("", 0, 0), ("", 0, 0), ("", 0, 0)),
       a="Imperial", b="FlyQuest", bo=3):
    return feed.Fixture(key, 1, "round 3", 3, bo, "2026-11-25T08:00:00+00:00", status, a, b, score, maps)


def test_names_cover_every_venue_spelling():
    for raw, want in [("Ninjas in Pyjamas", "NIP"), ("PVISION (PARIVISION)", "PVISION"), ("GOSH (BC.Game)", "GOSH"),
                      ("DENDELE CS", "DENDELE"), ("9z Globant", "9z"), ("Lynn Vision Gaming", "Lynn Vision"),
                      ("Team Liquid", "Liquid"), ("FaZe Clan", "FaZe"), ("Imperial Esports", "Imperial")]:
        assert canon(raw) == want
    for raw, want in [("Team Vitality", "Vitality"), ("FURIA Esports", "FURIA"),
                      ("Team Spirit", "Spirit"), ("THE ONE (1win)", "The One")]:
        assert canon(raw) == want
    with pytest.raises(KeyError):
        canon("Not A Major Team")
    assert canon("Not A Major Team", strict=False) == "Not A Major Team"


def test_stage2_spellings_from_pgl_and_bo3_reach_one_name():
    from pathlib import Path

    for raw, want in [("FUT ESPORTS", "FUT Esports"), ("FUT", "FUT Esports"), ("Nemiga Gaming", "Nemiga"),
                      ("G2 Esports", "G2"), ("1win", "The One"), ("The One", "The One"),
                      ("NAVI", "Natus Vincere"), ("The MongolZ", "The MongolZ"), ("MIBR", "MIBR")]:
        assert canon(raw) == want
    for stage in ("stage1", "stage2"):
        data = json.loads(Path(f"data/singapore2026/{stage}.json").read_text(encoding="utf-8"))
        assert all(canon(t["name"]) == t["name"] for t in data["teams"])


def test_bo3_overlay_matches_a_stage2_team_spelled_differently():
    pgl = feed.Fixture("s2-00", 2, "Round 1", 1, 1, "2026-11-28T04:00:00+00:00", "upcoming",
                       canon("FUT ESPORTS", strict=False), "FlyQuest", (0, 0), (("", 0, 0),))
    bo3 = {2: [{"team1": {"id": 1, "name": "FUT"}, "team2": {"id": 2, "name": "FlyQuest"},
                "start_date": "2026-11-28T04:00:00.000+00:00", "status": "current", "bo_type": 1,
                "games": [{"number": 1, "status": "current", "map_name": "de_mirage"}]}]}
    live = feed.overlay({"s2-00": pgl}, bo3)["s2-00"]
    assert (live.status, live.underway, live.maps) == ("live", True, (("de_mirage", 0, 0),))


def test_first_poll_is_silent_and_bo3_lifecycle_emits_each_event_once():
    at = "2026-11-25T08:05:00+00:00"
    assert diff(None, {"s1-20": fx()}, at=at) == []
    steps = [
        fx(status="live", maps=(("de_nuke", 3, 2), ("de_inferno", 0, 0), ("", 0, 0))),
        fx(status="live", score=(1, 0), maps=(("de_nuke", 13, 9), ("de_inferno", 0, 0), ("de_ancient", 0, 0))),
        fx(status="live", score=(1, 1), maps=(("de_nuke", 13, 9), ("de_inferno", 10, 13), ("de_ancient", 0, 0))),
        fx(status="end", score=(2, 1), maps=(("de_nuke", 13, 9), ("de_inferno", 10, 13), ("de_ancient", 16, 13))),
    ]
    prev, seen = fx(), []
    for cur in steps:
        seen += diff({"s1-20": prev}, {"s1-20": cur}, at=at)
        prev = cur
    kinds = [e["type"] for e in seen if e["type"] != "round_update"]
    assert kinds.count("match_start") == 1 and kinds.count("match_finish") == 1
    ends = [e for e in seen if e["type"] == "map_end"]
    assert [(e["map_index"], e["map_winner"]) for e in ends] == [(1, "Imperial"), (2, "FlyQuest"), (3, "Imperial")]
    assert seen[-1]["type"] == "match_finish" and seen[-1]["winner"] == "Imperial"


def test_missed_polls_still_produce_ordered_events():
    at = "2026-11-25T09:30:00+00:00"
    done = fx(status="end", score=(0, 2), maps=(("de_nuke", 5, 13), ("de_mirage", 11, 13), ("", 0, 0)))
    kinds = [e["type"] for e in diff({"s1-20": fx()}, {"s1-20": done}, at=at) if e["type"] != "round_update"]
    assert kinds == ["maps_set", "match_start", "map_end", "map_end", "match_finish"]


def test_draw_of_a_later_round_is_a_fixture_event():
    empty = fx(key="s1-24", a=None, b=None)
    drawn = fx(key="s1-24", a="NIP", b="FlyQuest")
    events = diff({"s1-24": empty}, {"s1-24": drawn}, at="2026-11-25T13:00:00+00:00")
    assert [e["type"] for e in events] == ["fixture_set"]


def test_fees_and_book_walks():
    assert mk.poly_fee(0.5, 100) == pytest.approx(1.25)  # docs table: 100 shares at 50c, rate 0.05
    assert mk.poly_fee(0.3, 100) == pytest.approx(mk.poly_fee(0.7, 100))
    assert mk.walk_asks([(0.40, 5), (0.42, 10)], 10) == pytest.approx((5 * 0.40 + 5 * 0.42) / 10)
    assert mk.walk_asks([(0.40, 5)], 10) is None
    cost = price.taker_cost_poly({"asks": [(0.40, 5), (0.42, 10)]}, 10, 0.05)
    assert cost["unit"] == pytest.approx(cost["avg"] + (5 * 0.05 * 0.4 * 0.6 + 5 * 0.05 * 0.42 * 0.58) / 10)


def test_bo3_inversion_round_trips():
    for p in (0.1, 0.35, 0.5, 0.8, 0.97):
        q = price.bo3_to_map(p)
        assert q * q * (3 - 2 * q) == pytest.approx(p, abs=1e-9)


def test_strength_fit_reproduces_a_single_price_when_the_prior_is_weak():
    from engine.probs import p_map
    from engine.teams import load_stage

    teams, _ = load_stage(price.FIXTURE)
    a, b = teams[0], teams[8]
    fit = price.fit_strengths(teams, [(a.id, b.id, 0.70, 1)], scale=1.0, lam=1e-6)
    assert p_map(fit[a.id], fit[b.id], price.S) == pytest.approx(0.70, abs=1e-4)
    # A heavier prior pulls the gap back toward the Nov 19 points.
    sticky = price.fit_strengths(teams, [(a.id, b.id, 0.70, 1)], scale=1.0, lam=5.0)
    assert abs(sticky[a.id] - sticky[b.id] - (a.rating - b.rating)) < abs(fit[a.id] - fit[b.id] - (a.rating - b.rating))


def test_simulated_records_respect_stage_totals():
    from engine.montecarlo import run_mc
    from engine.teams import load_stage

    teams, _ = load_stage(price.FIXTURE)
    res = run_mc(teams, None, price.S, 4000, {}, seed=3)
    fair, arr = price.records(res.sample, [t.id for t in teams])
    totals = {fam: sum(fair[t.id][fam] for t in teams) for fam in price.RECORDS}
    assert totals == pytest.approx({"3-0": 2, "3-1": 3, "3-2": 3, "0-3": 2, "qualify": 8})
    assert arr.shape == (4000, 16, 2)


def test_map_score_probabilities_reconcile_the_series_price():
    r = 0.55
    s0 = price.bo3_to_map  # noqa: F841  (inverse used elsewhere)
    pre = r * r * (3 - 2 * r)
    p = price.map_score_probs(pre, r, (0, 0))
    assert p["sweep_a"] + p["sweep_b"] + p["over"] == pytest.approx(1)
    assert p["sweep_a"] == pytest.approx(r * r) and p["over"] == pytest.approx(2 * r * (1 - r))
    # Leading 1-0 while trailing badly on map 2: the live series price implies a low map-2 chance,
    # so three maps become likely even though fresh maps stay at r.
    q = 0.15
    live = q + (1 - q) * r
    p = price.map_score_probs(live, r, (1, 0))
    assert p["sweep_a"] == pytest.approx(q) and p["over"] == pytest.approx(1 - q) and p["sweep_b"] == 0
    p = price.map_score_probs(0.2, r, (0, 1))
    assert p["over"] == pytest.approx(0.2 / r) and p["sweep_b"] == pytest.approx(1 - 0.2 / r)
    assert price.map_score_probs(0.6, r, (1, 1))["over"] == 1.0
    assert price.map_score_probs(1.0, r, (2, 1)) == {"sweep_a": 0.0, "sweep_b": 0.0, "over": 1.0}


def test_push_text_is_one_short_line():
    from analysis.singapore_live.watch import push_text

    events = [{"type": "map_end", "a": "Imperial", "b": "FlyQuest", "bo": 3, "round": 3, "score": [1, 0],
               "map_index": 1, "map": "de_nuke", "rounds": [13, 9]},
              {"type": "match_start", "a": "NIP", "b": "Liquid", "bo": 3, "round": 3, "score": [0, 0]}]
    text = push_text(events, {"ok": True, "pickem_p_ge5": 0.098, "new": ["qualify FlyQuest YES @0.62 fair 0.70 in-play"]})
    assert "\n" not in text and len(text) <= 195
    assert text.startswith("Imperial 1-0 FlyQuest after map 1 Nuke 13-9") and "PickEm 10%" in text
    assert push_text([], None) is None
    held = {"ok": True, "entry_hold": "Stage 1 is complete; no new entries", "new_entries": 0}
    assert push_text(events[1:], held) == "LIVE NIP v Liquid (R3 Bo3)"


def test_map_markets_bind_to_the_fixture_and_skip_unknown_contracts(monkeypatch):
    pages = {
        "KXCS2TOTALMAPS": [
            {"event_ticker": "KXCS2TOTALMAPS-26NOV250530TLNIP", "title": "Liquid vs. NIP: Total Maps",
             "markets": [{"ticker": "T-3", "yes_sub_title": "Over 2.5 maps", "status": "active"}]},
            {"event_ticker": "KXCS2TOTALMAPS-26NOV290300TLNIP", "title": "Liquid vs. NIP: Total Maps",
             "markets": [{"ticker": "T-rematch", "yes_sub_title": "Over 2.5 maps", "status": "active"},
                         {"ticker": "T-odd", "yes_sub_title": "Over 3.5 maps", "status": "active"}]},
        ],
        "KXCS2SPREAD": [
            {"event_ticker": "KXCS2SPREAD-26NOV250530TLNIP", "title": "Liquid vs. NIP: Spread",
             "markets": [{"ticker": "S-TL", "yes_sub_title": "Liquid wins by over 1.5 maps", "status": "active"},
                         {"ticker": "S-odd", "yes_sub_title": "Someone else wins by over 1.5 maps", "status": "active"}]},
        ],
    }
    monkeypatch.setattr(mk, "_json", lambda client, method, url, params=None, **_: {"events": pages[params["series_ticker"]]})
    rows = mk.kalshi_bo3_markets(None)[frozenset(("Liquid", "NIP"))]
    assert {r["market"] for r in rows} == {"T-3", "T-rematch", "S-TL"}  # unknown wording skipped, no crash
    f = fx(key="s1-22", a="NIP", b="Liquid")
    km = {"s1-22": {"event": "KXCS2GAME-26NOV250530TLNIP"}}
    bound = price.fixture_map_markets(f, mk.kalshi_bo3_markets(None), km)
    assert {r["market"] for r in bound} == {"T-3", "S-TL"}  # the later rematch listing is excluded
    assert price.fixture_map_markets(f, mk.kalshi_bo3_markets(None), {}) == []


def test_series_score_after_each_map_when_two_maps_end_between_polls():
    from analysis.singapore_live.watch import push_text

    at = "2026-11-25T09:30:00+00:00"
    before = fx(status="live", maps=(("de_nuke", 3, 2), ("", 0, 0), ("", 0, 0)))
    after = fx(status="live", score=(1, 1), maps=(("de_nuke", 13, 9), ("de_inferno", 7, 13), ("", 0, 0)))
    ends = [e for e in diff({"s1-20": before}, {"s1-20": after}, at=at) if e["type"] == "map_end"]
    assert [e["series_after"] for e in ends] == [[1, 0], [1, 1]]
    assert push_text(ends[:1], None).startswith("Imperial 1-0 FlyQuest after map 1 Nuke 13-9")


def _bo3(status, games, t1="Imperial", t2="FlyQuest", s=(0, 0), bo=3, start="2026-11-25T08:00:00.000+00:00"):
    return {"status": status, "bo_type": bo, "start_date": start, "team1": {"name": t1}, "team2": {"name": t2},
            "team1_score": s[0], "team2_score": s[1], "games": games}


def test_bo3_overlay_drives_start_map_end_and_finish_while_pgl_lags():
    pgl = {"s1-20": fx()}  # PGL still shows the match as upcoming throughout
    at = "2026-11-25T08:40:00+00:00"
    live = feed.overlay(pgl, {1: [_bo3("current", [{"number": 1, "status": "current", "map_name": "de_nuke"}])]})
    assert live["s1-20"].status == "live" and live["s1-20"].maps[0] == ("de_nuke", 0, 0)
    first = feed.overlay(pgl, {1: [_bo3("current", [
        {"number": 1, "status": "finished", "map_name": "de_nuke", "winner_clan_name": "FlyQuest",
         "winner_clan_score": 13, "loser_clan_score": 9},
        {"number": 2, "status": "current", "map_name": "de_inferno"}], t1="FlyQuest", t2="Imperial Esports")]})
    assert first["s1-20"].score == (0, 1) and first["s1-20"].maps[0] == ("de_nuke", 9, 13)
    done = feed.overlay(pgl, {1: [_bo3("finished", [
        {"number": 1, "status": "finished", "map_name": "de_nuke", "winner_clan_name": "FlyQuest",
         "winner_clan_score": 13, "loser_clan_score": 9},
        {"number": 2, "status": "finished", "map_name": "de_inferno", "winner_clan_name": "FlyQuest",
         "winner_clan_score": 13, "loser_clan_score": 5}], t1="FlyQuest", t2="Imperial", s=(2, 0))]})
    assert done["s1-20"].status == "end" and done["s1-20"].score == (0, 2) and done["s1-20"].winner == "FlyQuest"
    kinds = []
    for prev, cur in ((pgl, live), (live, first), (first, done)):
        kinds += [e["type"] for e in diff(prev, cur, at=at) if e["type"] not in ("round_update", "maps_set")]
    assert kinds == ["match_start", "map_end", "map_end", "match_finish"]


def test_bo3_overlay_defers_to_pgl_and_ignores_mismatches():
    ended = fx(status="end", score=(2, 1), maps=(("de_nuke", 13, 9), ("de_inferno", 9, 13), ("de_ancient", 13, 7)))
    record = _bo3("finished", [], s=(0, 2))
    assert feed.overlay({"s1-20": ended}, {1: [record]})["s1-20"] == ended  # PGL's result stands
    upcoming = fx()
    playing = [{"number": 1, "status": "current", "map_name": "de_nuke"}]
    assert feed.overlay({"s1-20": upcoming}, {1: [_bo3("current", playing)]})["s1-20"].status == "live"
    assert feed.overlay({"s1-20": upcoming}, {1: [_bo3("current", playing, t2="NIP")]})["s1-20"] == upcoming
    assert feed.overlay({"s1-20": upcoming}, {1: [_bo3("current", playing, start="2026-11-29T08:00:00.000+00:00")]})["s1-20"] == upcoming
    assert feed.overlay({"s1-20": upcoming}, {1: [_bo3("current", playing, bo=1)]})["s1-20"] == upcoming
    assert feed.overlay({"s1-20": upcoming}, {1: [_bo3("finished", [], s=(1, 1))]})["s1-20"] == upcoming
    twice = [_bo3("current", playing), _bo3("current", playing)]
    assert feed.overlay({"s1-20": upcoming}, {1: twice})["s1-20"] == upcoming  # ambiguous: no overlay


def test_bo3_never_hides_a_map_result_pgl_already_has():
    """On November 25 bo3.gg listed Dust2 finished with no winner while PGL had FlyQuest 13-11."""
    was = fx(status="live", maps=(("de_dust2", 0, 0), ("de_cache", 0, 0), ("de_inferno", 0, 0)))
    pgl = fx(status="live", score=(0, 1), maps=(("de_dust2", 11, 13), ("de_cache", 0, 0), ("de_inferno", 0, 0)))
    unnamed = [{"number": 1, "status": "finished", "map_name": "de_dust2", "winner_clan_name": None,
                "winner_clan_score": None, "loser_clan_score": None},
               {"number": 2, "status": "upcoming", "map_name": None}, {"number": 3, "status": "upcoming", "map_name": None}]
    now = feed.overlay({"s1-20": pgl}, {1: [_bo3("current", unnamed)]})["s1-20"]
    assert now == replace(pgl, underway=False)  # map 1 finished, map 2 not started: a break
    ends = [e for e in diff({"s1-20": was}, {"s1-20": now}, at="2026-11-25T09:30:00+00:00") if e["type"] == "map_end"]
    assert [(e["map"], e["rounds"], e["map_winner"]) for e in ends] == [("de_dust2", [11, 13], "FlyQuest")]
    upcoming = fx(maps=(("de_dust2", 0, 0), ("de_cache", 0, 0), ("de_inferno", 0, 0)))
    assert feed.overlay({"s1-20": upcoming}, {1: [_bo3("current", unnamed)]})["s1-20"].status == "live"


def test_bo3_map_winners_are_matched_by_team_id_not_clan_tag():
    """On November 25 bo3.gg named FlyQuest's map wins by clan tag "FLY" and finished the match before PGL."""
    from analysis.singapore_live.watch import push_text

    was = fx(status="live", score=(0, 1), maps=(("de_dust2", 11, 13), ("de_cache", 0, 0), ("de_inferno", 0, 0)))
    fly = {"team_id": 10398}
    games = [{"number": 1, "status": "finished", "map_name": "de_dust2", "winner_clan_name": "FLY",
              "winner_team_clan": fly, "winner_clan_score": 13, "loser_clan_score": 11},
             {"number": 2, "status": "finished", "map_name": "de_cache", "winner_clan_name": "FLY",
              "winner_team_clan": fly, "winner_clan_score": 13, "loser_clan_score": 9}]
    record = {**_bo3("finished", games, s=(0, 2)), "team1": {"name": "Imperial", "id": 1430},
              "team2": {"name": "FlyQuest", "id": 10398}}
    done = feed.overlay({"s1-20": was}, {1: [record]})["s1-20"]
    assert done.status == "end" and done.score == (0, 2)
    assert done.maps == (("de_dust2", 11, 13), ("de_cache", 9, 13), ("de_inferno", 0, 0))
    events = [e for e in diff({"s1-20": was}, {"s1-20": done}, at="2026-11-25T10:42:22+00:00") if e["type"] != "round_update"]
    assert push_text(events, None) == "Imperial 0-2 FlyQuest after map 2 Cache 9-13 | FINAL Imperial 0-2 FlyQuest"
    blind = {**record, "games": [{**g, "winner_team_clan": None, "winner_clan_name": "???"} for g in games]}
    unknown = feed.overlay({"s1-20": was}, {1: [blind]})["s1-20"]  # winners unknown: names kept, no fake scores
    events = [e for e in diff({"s1-20": was}, {"s1-20": unknown}, at="2026-11-25T10:42:22+00:00") if e["type"] != "round_update"]
    assert push_text(events, None) == "Imperial 0-2 FlyQuest after map 2 Cache | FINAL Imperial 0-2 FlyQuest"


def test_bo3_current_before_a_map_starts_is_not_a_start():
    """On November 25 bo3.gg marked Imperial v FlyQuest current at 08:10 with no map underway, then reverted."""
    vetoed = fx(maps=(("de_dust2", 0, 0), ("de_cache", 0, 0), ("de_inferno", 0, 0)))
    veto = [{"number": n, "status": "upcoming", "map_name": None} for n in (1, 2, 3)]
    assert feed.overlay({"s1-20": vetoed}, {1: [_bo3("current", veto)]})["s1-20"] == vetoed
    playing = [{"number": 1, "status": "current", "map_name": "de_dust2"}] + veto[1:]
    live = feed.overlay({"s1-20": vetoed}, {1: [_bo3("current", playing)]})["s1-20"]
    assert live.status == "live" and [m for m, _, _ in live.maps] == ["de_dust2", "de_cache", "de_inferno"]
    assert live.underway is True
    kinds = [e["type"] for e in diff({"s1-20": vetoed}, {"s1-20": live}, at="2026-11-25T08:20:00+00:00")]
    assert kinds == ["match_start"]  # PGL's veto survives the overlay, so no maps_set churn


def test_a_flapping_start_is_reported_once(monkeypatch, tmp_path):
    from analysis.singapore_live import watch

    monkeypatch.setattr(watch, "STATE", tmp_path)
    upcoming, live = fx(key="s1-18", bo=1, maps=(("", 0, 0),)), fx(key="s1-18", bo=1, status="live", maps=(("de_nuke", 0, 0),))
    states = iter([upcoming, live, upcoming, live])
    monkeypatch.setattr(watch.feed, "fetch", lambda *_: ({"s1-18": next(states)}, {1: "t"}))
    for _ in range(4):
        watch.main(["--once", "--no-track-prices", "--price-on", "", "--price-every-live", "0"])
    starts = [json.loads(x) for x in (tmp_path / "events.jsonl").read_text().splitlines()]
    assert [e["type"] for e in starts if e["type"] == "match_start"] == ["match_start"]


def test_map_break_needs_bo3_to_confirm_no_map_is_underway():
    """Neither feed shows live round scores, so "no rounds yet" held for all of map 2 of 9z v
    DENDELE on November 25. When the series quotes vanished near its end, the pricer took it
    for a break, priced a fresh map at about 50%, and logged 1-cent map entries."""
    from analysis.singapore_live import price

    f = fx(status="live", score=(1, 0), maps=(("de_mirage", 13, 5), ("de_cache", 0, 0), ("de_nuke", 0, 0)))
    assert not price.at_map_break(f)  # unknown
    assert not price.at_map_break(replace(f, underway=True))
    assert price.at_map_break(replace(f, underway=False))


def test_map_entries_at_extreme_prices_or_huge_gaps_are_skipped():
    from analysis.singapore_live.price import plausible_map_entry

    assert not plausible_map_entry(0.01, 0.06)  # GOSH sweep at 1 cent on November 25
    assert not plausible_map_entry(0.01, 0.49)  # 9z v DENDELE over 2.5 maps at 1 cent
    assert not plausible_map_entry(0.50, 0.30)
    assert plausible_map_entry(0.85, 0.07)


def test_entries_from_a_live_tick_wake_the_supervisor(monkeypatch, tmp_path, capsys):
    from analysis.singapore_live import watch

    monkeypatch.setattr(watch, "STATE", tmp_path)
    live = fx(key="s1-22", status="live", score=(1, 0), maps=(("de_inferno", 13, 3), ("de_ancient", 0, 0), ("de_nuke", 0, 0)))
    monkeypatch.setattr(watch.feed, "fetch", lambda *_: ({"s1-22": live}, {1: "t"}))
    watch.main(["--once", "--no-track-prices", "--price-on", "", "--price-every-live", "0"])
    capsys.readouterr()
    pricing = {"ok": True, "new_entries": 1, "new": ["kalshi qualify NIP YES @0.90 fair>=0.943"], "pickem_p_ge5": 0.01}
    monkeypatch.setattr(watch, "run_pricer", lambda *_: pricing)
    assert watch.main(["--no-track-prices", "--price-on", "", "--price-every-live", "180"]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["exit"] == "entries" and out["events"] == []
    assert out["push"] == "1 new Kalshi paper: kalshi qualify NIP YES @0.90 fair>=0.943 | PickEm 1%"


def test_map_entries_use_the_least_favorable_fresh_map_strength():
    from analysis.singapore_live.price import map_fair_range

    # M80 v Eternal Fire, November 26 06:34: M80 at 0.715 with 0-0 maps and a 0.47 fresh-map
    # strength put an Eternal Fire sweep near zero. Five points more for M80 leaves about 5%,
    # the price the market charged for the sweep's NO side (94.4 cents).
    p, lo, hi = map_fair_range(0.715, 0.47, (0, 0), "sweep_b")
    assert p < 0.01 and hi > 0.05
    # Imperial v FlyQuest, November 25 10:04: over 2.5 maps at 85.9 cents looked 7 cents cheap;
    # the least favorable value sits below the cost, and the entry lost.
    p, lo, hi = map_fair_range(0.4415, 0.477, (0, 1), "over")
    assert p > 0.92 and lo < 0.859


def test_a_half_entered_pgl_map_score_is_not_a_finished_map():
    """PGL read Lynn Vision 1-1 PVISION with Dust2 at 10-0 at 11:01:49 on November 26, then
    PVISION 2-0 with Dust2 at 10-13 eight seconds later."""
    def row(status, score, dust2):
        return {"status": status, "timeZone": "SGT", "date": "26.11.2026", "time": "16:30", "format": "BO3",
                "round": "Round 4", "leftTeam": "Lynn Vision", "rightTeam": "PVISION",
                "leftScore": score[0], "rightScore": score[1],
                "maps": [{"map": "de_ancient", "leftScore": 7, "rightScore": 13},
                         {"map": "de_dust2", "leftScore": dust2[0], "rightScore": dust2[1]},
                         {"map": "de_inferno", "leftScore": 0, "rightScore": 0}]}

    before = feed.parse(1, [row("live", (0, 1), (0, 0))])["s1-00"]
    torn = feed.parse(1, [row("live", (1, 1), (10, 0))])["s1-00"]
    final = feed.parse(1, [row("end", (0, 2), (10, 13))])["s1-00"]
    assert torn.score == (0, 1) and torn.status == "live"
    assert final.score == (0, 2) and final.status == "end"
    assert [e["type"] for e in diff({"s1-00": before}, {"s1-00": torn}, at="2026-11-26T11:01:49+00:00")
            if e["type"] != "round_update"] == []
    ends = diff({"s1-00": torn}, {"s1-00": final}, at="2026-11-26T11:01:57+00:00")
    assert [(e["type"], e.get("map"), e.get("rounds"), e.get("map_winner")) for e in ends if e["type"] != "round_update"] == [
        ("map_end", "de_dust2", [10, 13], "PVISION"), ("match_finish", None, None, None)]


def test_final_score_accepts_only_scores_a_cs2_map_can_end_on():
    for a, b in [(13, 0), (13, 11), (11, 13), (16, 12), (16, 14), (14, 16), (19, 15), (19, 17), (22, 20)]:
        assert feed.final_score(a, b), (a, b)
    for a, b in [(0, 0), (10, 0), (13, 12), (14, 0), (14, 12), (16, 15), (17, 15), (19, 0), (19, 14), (20, 18)]:
        assert not feed.final_score(a, b), (a, b)


def test_pgl_rows_caught_mid_edit_on_november_28_wait_for_the_finished_map():
    """PGL showed Natus Vincere v PVISION ended 1-0 with an unnamed map at 13-0 (Ancient 13-10 a
    poll later), and Liquid v Eternal Fire at 1-0 with an unnamed map at 19-0 (Anubis 19-17)."""
    def row(status, score, name, rounds, left="Natus Vincere", right="PVISION"):
        return {"status": status, "timeZone": "SGT", "date": "28.11.2026", "time": "15:00", "format": "BO1",
                "round": "opening round m7", "leftTeam": left, "rightTeam": right,
                "leftScore": score[0], "rightScore": score[1],
                "maps": [{"map": name, "leftScore": rounds[0], "rightScore": rounds[1]}]}

    before = feed.parse(2, [row("live", (0, 0), "de_ancient", (0, 0))])["s2-00"]
    torn = feed.parse(2, [row("end", (1, 0), "de_", (13, 0))])["s2-00"]
    final = feed.parse(2, [row("end", (1, 0), "de_ancient", (13, 10))])["s2-00"]
    assert (torn.status, torn.score) == ("live", (0, 0))
    assert (final.status, final.score) == ("end", (1, 0))
    assert [e["type"] for e in diff({"s2-00": before}, {"s2-00": torn}, at="2026-11-28T08:19:54+00:00")
            if e["type"] in ("map_end", "match_finish")] == []
    ends = diff({"s2-00": torn}, {"s2-00": final}, at="2026-11-28T08:20:34+00:00")
    assert [(e["type"], e.get("rounds")) for e in ends if e["type"] in ("map_end", "match_finish")] == [
        ("map_end", [13, 10]), ("match_finish", None)]
    liquid = feed.parse(2, [row("live", (1, 0), "", (19, 0), "Team Liquid", "Eternal Fire")])["s2-00"]
    assert (liquid.a, liquid.status, liquid.score) == ("Liquid", "live", (0, 0))


def test_a_changed_result_waits_for_a_second_matching_poll():
    """PGL showed FUT Esports v Astralis ended 2-0 with Mirage at 13-0 for a poll before 13-9."""
    from analysis.singapore_live.watch import confirm_results

    maps = (("de_dust2", 13, 11), ("de_mirage", 0, 0), ("de_ancient", 0, 0))
    live = fx(key="s2-22", status="live", score=(1, 0), maps=maps, a="FUT Esports", b="Astralis")
    torn = replace(live, status="end", score=(2, 0), maps=(maps[0], ("de_mirage", 13, 0), maps[2]))
    final = replace(torn, maps=(maps[0], ("de_mirage", 13, 9), maps[2]))
    held, seen, prev = {}, [], {"s2-22": live}
    for cur in (torn, final, final):
        out = confirm_results(prev, {"s2-22": cur}, held)
        seen += [e for e in diff(prev, out, at="2026-11-29T12:23:00+00:00") if e["type"] in ("map_end", "match_finish")]
        prev = out
    assert [(e["type"], e.get("rounds")) for e in seen] == [("map_end", [13, 9]), ("match_finish", None)]
    assert held == {}


def test_starts_pass_through_and_unsettled_results_go_through_after_the_hold():
    from analysis.singapore_live.watch import HOLD_POLLS, confirm_results

    up = fx()
    live = fx(status="live", maps=(("de_nuke", 3, 2), ("de_inferno", 0, 0), ("", 0, 0)))
    held = {}
    assert confirm_results({"s1-20": up}, {"s1-20": live}, held)["s1-20"] == live and held == {}
    done = fx(status="live", score=(1, 0), maps=(("de_nuke", 13, 9), ("de_inferno", 0, 0), ("de_ancient", 0, 0)))
    assert confirm_results({"s1-20": live}, {"s1-20": done}, held)["s1-20"] == live and held["s1-20"]["polls"] == 1
    assert confirm_results({"s1-20": live}, {"s1-20": done}, held)["s1-20"] == done and held == {}
    for i in range(HOLD_POLLS):  # a reading that never settles is held at most HOLD_POLLS polls
        moving = replace(done, maps=(("de_nuke", 13, i), ("de_inferno", 0, 0), ("de_ancient", 0, 0)))
        assert confirm_results({"s1-20": live}, {"s1-20": moving}, held)["s1-20"] == live
    last = replace(done, maps=(("de_nuke", 13, 11), ("de_inferno", 0, 0), ("de_ancient", 0, 0)))
    assert confirm_results({"s1-20": live}, {"s1-20": last}, held)["s1-20"] == last and held == {}
    assert confirm_results(None, {"s1-20": last}, {"x": 1}) == {"s1-20": last}


def test_a_draw_made_before_a_live_match_ends_holds_entries():
    from analysis.singapore_live.price import premature_draw

    decider = fx(key="s1-29", status="live", score=(1, 1), a="Wildcard", b="Chinggis Warriors")
    later = feed.Fixture("s1-31", 1, "round 5", 5, 3, "2026-11-27T08:30:00+00:00", "upcoming", "Imperial", "Wildcard",
                         (0, 0), (("", 0, 0),) * 3)
    assert premature_draw([decider, later]) == "PGL drew Imperial v Wildcard before Wildcard's live match ended"
    assert premature_draw([replace(decider, status="end", score=(2, 1)), later]) is None
    assert premature_draw([decider, replace(later, b="NIP")]) is None


def test_confirm_results_does_not_stall_while_next_map_rounds_advance():
    """Once map 1 is settled (13-9, score 1-0), live map 2 rounds must not delay map_end confirmation."""
    from analysis.singapore_live.watch import confirm_results

    live_m1 = fx(status="live", score=(0, 0), maps=(("de_nuke", 12, 9), ("de_inferno", 0, 0), ("de_ancient", 0, 0)))
    m2_r1 = fx(status="live", score=(1, 0), maps=(("de_nuke", 13, 9), ("de_inferno", 1, 0), ("de_ancient", 0, 0)))
    m2_r2 = fx(status="live", score=(1, 0), maps=(("de_nuke", 13, 9), ("de_inferno", 2, 1), ("de_ancient", 0, 0)))
    held = {}
    # First poll holds the new map_end reading; second poll confirms immediately despite map 2 ticking.
    assert confirm_results({"s1-20": live_m1}, {"s1-20": m2_r1}, held)["s1-20"] == live_m1
    assert held["s1-20"]["polls"] == 1
    assert confirm_results({"s1-20": live_m1}, {"s1-20": m2_r2}, held)["s1-20"] == m2_r2
    assert held == {}


def test_kalshi_qualify_does_not_crash_on_unknown_stage_teams(monkeypatch):
    from analysis.singapore_live import markets as mk

    def fake_json(_client, _method, url, **_kw):
        if "/series/" in url:
            return {"series": {"fee_type": "quadratic", "fee_multiplier": "0.07"}}
        return {"markets": [
            {"yes_sub_title": "FURIA", "ticker": "KX-FUR", "status": "active", "rules_primary": ""},
            {"yes_sub_title": "Brand New Invite", "ticker": "KX-NEW", "status": "active", "rules_primary": ""},
        ]}

    monkeypatch.setattr(mk, "_json", fake_json)
    rows, mult = mk.kalshi_qualify(None, "KXCS2QUALIFIERS-26PGLSGS3")
    assert [r["team"] for r in rows] == ["FURIA", "Brand New Invite"]
    assert str(mult) == "0.07"


def test_poly_matches_discovers_playoffs_and_champion_futures():
    import json
    from analysis.singapore_live import markets as mk

    events = [
        {
            "slug": "cs2-g2-nip-2026-12-10",
            "title": "Counter-Strike: G2 vs NIP (BO3) - PGL Major Singapore Playoffs",
            "markets": [{
                "slug": "cs2-g2-nip-2026-12-10",
                "sportsMarketType": "moneyline",
                "outcomes": json.dumps(["G2", "NIP"]),
                "outcomePrices": json.dumps(["0.575", "0.425"]),
                "clobTokenIds": json.dumps(["t1", "t2"]),
                "closed": False, "acceptingOrders": True, "volumeNum": 75000,
                "bestBid": 0.57, "bestAsk": 0.58,
            }],
        },
        {
            "slug": "pgl-major-singapore-2026-winner-1793811600000",
            "title": "PGL Major Singapore 2026: Winner",
            "markets": [
                {"groupItemTitle": "THE ONE (1win)", "slug": "m1", "closed": False,
                 "outcomePrices": json.dumps(["0.016", "0.984"]), "clobTokenIds": json.dumps(["w1", "w2"]),
                 "bestBid": 0.014, "bestAsk": 0.018, "volumeNum": 190000},
                {"groupItemTitle": "Other", "slug": "m2", "closed": False,
                 "outcomePrices": json.dumps(["0.5", "0.5"]), "clobTokenIds": json.dumps(["o1", "o2"]),
                 "bestBid": 0.0, "bestAsk": 1.0, "volumeNum": 0},
            ],
        },
    ]
    matches = mk.poly_matches(events)
    assert (4, frozenset(("G2", "NIP"))) in matches
    info = matches[(4, frozenset(("G2", "NIP")))]
    assert info["bo"] == 3 and info["prices"] == [0.575, 0.425]

    champs = mk.poly_champion_futures(events)
    assert list(champs.keys()) == ["The One"]
    assert champs["The One"]["mid"] == 0.016
