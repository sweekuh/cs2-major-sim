"""Time boundaries, profile coverage and the published Singapore replay."""

import json
from datetime import date, timedelta

import pytest

from analysis.singapore_kalshi.review.faceit import study as f

DAY = date(2026, 12, 10)
START = DAY - timedelta(days=7)
FIVE = tuple("12345")


def full_profiles():
    return {(team, name): f.Profile(START - timedelta(days=1), None)
            for team in ("A", "B") for name in FIVE}


def test_date_cutoff_and_shared_lobbies():
    profiles = full_profiles()
    games = [
        (DAY, "Cache", "same-day"),
        (DAY + timedelta(days=1), "Nuke", "later"),
        (START - timedelta(days=1), "Anubis", "early"),
        (START, "Ancient", "one"),
        (START, "Ancient", "two"),
        (START, "Dust2", "one"),
    ]
    profiles["A", "1"] = f.Profile(DAY + timedelta(days=1), START - timedelta(days=1), games)
    profiles["A", "2"] = f.Profile(START, START - timedelta(days=1), [
        (START, "Ancient", "one"), (START, "Dust2", "three")
    ])
    result = f.activity("A", FIVE, profiles, DAY, 7)
    assert result.complete
    assert result.players == {"Ancient": {"1", "2"}, "Dust2": {"1", "2"}}
    assert result.shared == {"Ancient": {"one"}}


def test_incomplete_history_can_only_supply_positive_evidence():
    rosters = dict(A=FIVE, B=FIVE)
    fixture = {(DAY, 3, "A", "B"): [("Mirage", "A"), ("Nuke", "A")]}
    profiles = full_profiles()
    # More games might be hidden on the oldest displayed date.
    profiles["A", "1"] = f.Profile(START, START, [
        (START, "Mirage", "one"), (START, "Nuke", "two")
    ])
    result = f.study(rosters, profiles, fixture, 7)
    assert result.stats() == (0, 0, 0, 0)
    assert result.stats(strict=False) == (2, 2, 1, 1)
    del profiles["B", "5"]
    assert not f.study(rosters, profiles, fixture, 7).comparisons


def test_window_outside_snapshot_is_rejected():
    with pytest.raises(ValueError, match="Window"):
        f.activity("A", FIVE, full_profiles(), DAY, 90)


def test_frozen_report():
    assert "\n".join(f.report()) + "\n" == (f.HERE / "results.md").read_text(encoding="utf-8")
    profiles = f.load_profiles(json.loads((f.HERE.parents[1] / "rosters.json").read_text(
        encoding="utf-8"))["five"])
    finalists = [p for (team, _), p in profiles.items() if team in f.FINAL_FOUR]
    assert len(finalists) == 20
    assert all(p.last < f.CUTOFF - timedelta(days=7) for p in finalists)
