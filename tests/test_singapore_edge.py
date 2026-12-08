"""Offline checks for the edge audit: the veto order, series math, map fit and closing-match choice."""

from analysis.singapore_edge import clv, mapmodel as mm

P = {"ancient": 0.2, "anubis": 0.3, "cache": 0.4, "dust2": 0.5, "inferno": 0.6, "mirage": 0.7, "nuke": 0.8}


def test_bo3_veto_follows_the_major_order():
    # A bans its worst (ancient), B bans A's best (nuke), A picks mirage, B picks anubis,
    # A bans cache, B bans inferno, dust2 is the decider.
    assert mm.veto(P, 3) == ["mirage", "anubis", "dust2"]
    assert abs(mm.series_from_maps([0.7, 0.3, 0.5], 3) - 0.5) < 1e-12


def test_bo1_veto_leaves_team_a_the_better_of_the_last_two():
    # A bans ancient and anubis, B bans nuke, mirage and inferno, A picks dust2 over cache.
    assert mm.veto(P, 1) == ["dust2"]


def test_fit_finds_a_map_specialist_and_ignores_maps_outside_the_window():
    day = 86400.0
    cutoff = 100 * day
    rows = []
    for i in range(12):  # team 1 is stronger overall; team 2 wins only on nuke
        t = cutoff - (i + 1) * day
        rows.append((t, "mirage", 1, 2))
        rows.append((t, "nuke", 2, 1) if i % 3 else (t, "nuke", 1, 2))
        rows.append((t, "mirage", 1, 3))
        rows.append((t, "mirage", 3, 2))
    rows += [(cutoff - 90 * day, "mirage", 3, 1)] * 50  # older than the window: must not count
    model = mm.fit(rows, cutoff, ["mirage", "nuke"])
    assert model.theta[1] > model.theta[3] > model.theta[2]
    # Team 2 won 8 of 12 nuke maps against team 1; pooling shrinks that toward its weak overall
    # strength but keeps a large nuke edge over its mirage chances.
    assert model.delta[(2, "nuke")] > 0 > model.delta[(1, "nuke")]
    assert model.p_map(2, 1, "nuke") - model.p_map(2, 1, "mirage") > 0.2
    assert model.counts[3] == 24  # the 50 stale wins are outside the 60-day window


def test_the_close_is_before_the_next_match_after_the_entry():
    fixtures = {"s1-01": {"stage": 1, "a": "NIP", "b": "M80"}, "s1-09": {"stage": 1, "a": "NIP", "b": "9z"},
                "s1-20": {"stage": 1, "a": "FaZe", "b": "NIP"}}
    starts = {"s1-01": 1000, "s1-09": 5000, "s1-20": 9000}
    # An entry during the first match closes before the second; the match in progress is skipped.
    assert clv.next_match(fixtures, starts, 1, "NIP", 1500)[1] == "s1-09"
    assert clv.current_match(fixtures, starts, 1, "NIP", 1500)[1] == "s1-01"
    assert clv.next_match(fixtures, starts, 1, "NIP", 9500) is None
    assert clv.side_value(0.3, "no") == 0.7 and clv.side_value(0.3, "yes") == 0.3


def test_maps_cluster_prefers_match_key_and_pair_over_latest_live_match():
    """Over-2.5 maps entries have team=None; they must cluster by match_key, not max(live)."""
    fixtures = {
        "s1-20": {"stage": 1, "a": "Imperial", "b": "FlyQuest"},
        "s1-21": {"stage": 1, "a": "9z", "b": "DENDELE"},
    }
    # s1-20 started AFTER s1-21, so naive max(live) mis-assigned DEN vs 9z to s1-20.
    starts = {"s1-20": 2000, "s1-21": 1000}
    entry_with_key = {
        "family": "maps", "team": None, "match_key": "s1-21",
        "a": "9z", "b": "DENDELE", "market": "KXCS2TOTALMAPS-26NOV250300DEN9Z-3",
    }
    assert clv.maps_cluster(entry_with_key, fixtures, starts, 1, 2500) == "s1-21"

    entry_pair_only = {
        "family": "maps", "team": None, "a": "DENDELE", "b": "9z",
        "market": "KXCS2TOTALMAPS-26NOV250300DEN9Z-3",
    }
    assert clv.maps_cluster(entry_pair_only, fixtures, starts, 1, 2500) == "s1-21"
