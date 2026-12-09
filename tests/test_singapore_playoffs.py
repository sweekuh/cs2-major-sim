"""Offline end-to-end checks for the Singapore 2026 Playoffs fixture and exact Pick'Em CLI."""

from __future__ import annotations

import json

import pytest

from engine.teams import load_stage
from scripts import singapore_playoffs as sp


def test_singapore_playoffs_fixture_loads_and_solves_exactly():
    raw = json.loads(sp.FIXTURE.read_text(encoding="utf-8"))
    teams, stage_cfg = load_stage(sp.FIXTURE)
    assert len(teams) == 8
    assert stage_cfg["qf_bo"] == 3 and stage_cfg["sf_bo"] == 3 and stage_cfg["gf_bo"] == 5

    res = sp.solve_playoffs(teams, stage_cfg, raw["market_snapshot"], S=40.0)
    assert res["fit"]["converged"] is True
    assert res["fit"]["max_err"] < 1e-5
    assert res["fit"]["qf_overrides_count"] == len(raw["market_snapshot"]["qf_lines"])

    by_team = {r["team"]: r for r in res["teams"]}
    # Live QF overrides must be respected identically in exact P(SF).
    for row in raw["market_snapshot"]["qf_lines"]:
        assert by_team[row["teams"][0]]["p_sf"] == pytest.approx(row["p_a"], abs=1e-6)
    # Champion probs must match normalized Polymarket Winner futures.
    for row in res["teams"]:
        assert row["p_champ"] == pytest.approx(row["poly_champ_norm"], abs=1e-4)

    card = res["objectives"]["expected_challenges"]
    assert len(card["qf"]) == 4 and len(card["sf"]) == 2 and card["champion"] in card["sf"]
    assert 0.0 < card["p_coin"] <= card["p_ge2_challenges"] <= 1.0
    assert 0.0 < card["e_challenges"] <= 3.0

    report = sp.format_report(res)
    assert "PGL Major Singapore 2026" in report
