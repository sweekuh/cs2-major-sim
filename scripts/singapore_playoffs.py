"""PGL Major Singapore 2026 — exact 128-state Playoff Pick'Em solver & live Polymarket puller.

Pulls live Polymarket Winner futures + open Playoff Quarterfinal moneylines (or reads the
committed snapshot in ``data/singapore2026/playoffs.json`` under ``--offline``), jointly fits
the 8 team ratings so exact 128-state P(champion) matches the de-vigged Winner market WITH all
open QF lines held fixed, and prints the exact optimal Pick'Em card across all four objectives:

  - Diamond Coin:   P(>=2 QF AND >=1 SF AND Champion)
  - Expected Chal:  E[Playoff Challenges] = P(>=2 QF) + P(>=1 SF) + P(Champion)
  - Gold-safe:      P(>=2 Playoff Challenges)
  - Points (1/2/3): E[1*QF + 2*SF + 3*GF]

Usage:
    uv run --frozen python -m scripts.singapore_playoffs            # live Polymarket pull
    uv run --frozen python -m scripts.singapore_playoffs --offline  # committed snapshot
    uv run --frozen python -m scripts.singapore_playoffs --write-fixture
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

from engine.bracket import (
    QF_SEEDS,
    bo_from_stage_cfg,
    exact_bracket_distribution,
    overrides_from_named_lines,
)
from engine.playoff_fit import fit_champion_ratings
from engine.playoff_optimizer import ExactBallotScore, PlayoffBallot, optimize_playoffs_exact
from engine.teams import Team, load_stage

ROOT = Path(__file__).resolve().parent.parent
FIXTURE = ROOT / "data" / "singapore2026" / "playoffs.json"


def fetch_live_market_snapshot(teams: list[Team], *, timeout: float = 20.0) -> dict:
    """Pull live Polymarket Winner futures, open Playoff QF moneylines, and Reach-GF mids."""
    import httpx
    from analysis.singapore_live import markets as mk

    team_names = {t.name for t in teams}
    by_seed = {t.seed: t.name for t in teams}
    qf_pairs = {frozenset((by_seed[sa], by_seed[sb])) for sa, sb in QF_SEEDS.values()}

    with httpx.Client(timeout=timeout, follow_redirects=True) as client:
        events = mk._json(
            client,
            "GET",
            f"{mk.GAMMA}/events",
            params={"tag_id": mk.SINGAPORE_TAG, "limit": 200, "closed": "false"},
        )

    raw_champ = mk.poly_champion_futures(events)
    champ = {name: raw_champ[name]["mid"] for name in team_names if name in raw_champ}
    missing = sorted(team_names - set(champ))
    if missing:
        raise ValueError(f"Polymarket champion futures missing playoff teams: {missing}")

    qf_lines = []
    for (stage, pair), info in mk.poly_matches(events).items():
        if stage != 4 or info["closed"] or pair not in qf_pairs:
            continue
        prices = info.get("prices")
        if not prices or len(prices) != 2 or sum(prices) <= 0:
            continue
        ta, tb = info["outcomes"]
        p_a = prices[0] / (prices[0] + prices[1])
        if 0.0 < p_a < 1.0:
            qf_lines.append({
                "teams": [ta, tb],
                "p_a": round(p_a, 6),
                "volume_usd": round(float(info.get("volume") or 0.0), 2),
            })

    raw_rgf = mk.poly_reach_final(events)
    reach_final = {name: round(raw_rgf[name]["mid"], 6) for name in team_names if name in raw_rgf}

    return {
        "observed_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "venue": "polymarket",
        "champion_futures": champ,
        "qf_lines": sorted(qf_lines, key=lambda r: tuple(r["teams"])),
        "reach_final": reach_final,
    }


def solve_playoffs(
    teams: list[Team],
    stage_cfg: dict,
    snapshot: dict,
    *,
    S: float = 40.0,
) -> dict:
    """Run exact 128-state joint calibration + Pick'Em optimization."""
    id_of = {t.name: t.id for t in teams}
    name_of = {t.id: t.name for t in teams}
    bo = bo_from_stage_cfg(stage_cfg)

    champ_raw = snapshot["champion_futures"]
    targets = {id_of[name]: float(p) for name, p in champ_raw.items()}
    raw_sum = sum(targets.values())
    norm_targets = {tid: p / raw_sum for tid, p in targets.items()}

    named_qf = {
        (row["teams"][0], row["teams"][1]): float(row["p_a"])
        for row in snapshot.get("qf_lines", [])
    }
    qf_overrides = overrides_from_named_lines(teams, named_qf) if named_qf else {}

    fitted, diag = fit_champion_ratings(
        teams,
        S,
        targets,
        bo=bo,
        market_overrides=qf_overrides,
        max_iters=160,
        tol=1e-6,
        eta=0.18,
    )
    states = exact_bracket_distribution(
        teams, fitted, S, bo=bo, market_overrides=qf_overrides
    )
    opt = optimize_playoffs_exact(states, teams)

    def _ballot_dict(b: PlayoffBallot, sc: ExactBallotScore) -> dict:
        picks = b.picks_by_label()
        return {
            "qf": [name_of[picks[lbl]] for lbl in ("QF4", "QF3", "QF2", "QF1")],
            "sf": [name_of[picks["SF2"]], name_of[picks["SF1"]]],
            "champion": name_of[picks["GF"]],
            "picks_by_engine_label": {k: name_of[v] for k, v in picks.items()},
            "p_coin": round(sc.p_coin, 6),
            "e_challenges": round(sc.e_challenges, 6),
            "p_ge2_challenges": round(sc.p_ge2_challenges, 6),
            "e_points": round(sc.e_points, 6),
            "tier_qf": round(sc.tier_qf, 6),
            "tier_sf": round(sc.tier_sf, 6),
            "tier_gf": round(sc.tier_gf, 6),
        }

    objectives = {
        "diamond_coin": _ballot_dict(opt.ballot_coin, opt.scores[opt.ballot_coin]),
        "expected_challenges": _ballot_dict(opt.ballot_challenges, opt.scores[opt.ballot_challenges]),
        "gold_safe_ge2": _ballot_dict(opt.ballot_gold, opt.scores[opt.ballot_gold]),
        "points_123": _ballot_dict(opt.ballot_points, opt.scores[opt.ballot_points]),
    }

    by_seed = {t.seed: t for t in teams}
    qf_summary = []
    for label in ("QF4", "QF3", "QF2", "QF1"):
        sa, sb = QF_SEEDS[label]
        ta, tb = by_seed[sa], by_seed[sb]
        bucket = f"{min(ta.id, tb.id)}-{max(ta.id, tb.id)}"
        source = "market" if bucket in qf_overrides else "model"
        qf_summary.append({
            "engine_label": label,
            "a": ta.name,
            "b": tb.name,
            "p_a": round(opt.p_sf[ta.id], 6),
            "p_b": round(opt.p_sf[tb.id], 6),
            "source": source,
        })

    team_rows = []
    rgf = snapshot.get("reach_final") or {}
    for t in sorted(teams, key=lambda x: -opt.p_champ[x.id]):
        team_rows.append({
            "seed": t.seed,
            "team": t.name,
            "rating": round(fitted[t.id], 4),
            "poly_champ_raw": round(float(champ_raw[t.name]), 6),
            "poly_champ_norm": round(norm_targets[t.id], 6),
            "p_sf": round(opt.p_sf[t.id], 6),
            "p_gf": round(opt.p_gf[t.id], 6),
            "p_champ": round(opt.p_champ[t.id], 6),
            "poly_reach_gf": rgf.get(t.name),
        })

    top_challenges = [_ballot_dict(s.ballot, s) for s in opt.top("e_challenges", k=5)]
    all_agree = len({
        opt.ballot_coin, opt.ballot_challenges, opt.ballot_gold, opt.ballot_points
    }) == 1

    return {
        "observed_at": snapshot["observed_at"],
        "venue": snapshot.get("venue", "polymarket"),
        "overround": round(raw_sum - 1.0, 6),
        "fit": {
            "converged": diag["converged"],
            "iters": diag["iters"],
            "max_err": round(diag["max_err"], 8),
            "qf_overrides_count": len(qf_overrides),
        },
        "quarterfinals": qf_summary,
        "teams": team_rows,
        "all_objectives_agree": all_agree,
        "objectives": objectives,
        "top_expected_challenges": top_challenges,
        "fitted_ratings": {name_of[tid]: round(r, 4) for tid, r in fitted.items()},
    }


def format_report(res: dict) -> str:
    lines = [
        f"PGL Major Singapore 2026 — Exact 128-State Playoff Pick'Em ({res['observed_at']})",
        f"Source: {res['venue']} | Champion overround: {res['overround']:+.2%} | "
        f"Fit: converged={res['fit']['converged']} (iters={res['fit']['iters']}, "
        f"max_err={res['fit']['max_err']:.2e}, QF overrides={res['fit']['qf_overrides_count']}/4)",
        "",
        "Quarterfinals (PGL broadcast order):",
    ]
    for q in res["quarterfinals"]:
        tag = "LIVE MKT" if q["source"] == "market" else "MODEL   "
        lines.append(f"  [{tag}] {q['a']:14s} {q['p_a']:5.1%}  vs  {q['p_b']:5.1%} {q['b']}")

    lines.extend([
        "",
        f"{'Team':15s} {'Seed':>4s} {'PolyCh':>7s} {'P(SF)':>7s} {'P(GF)':>7s} {'P(Ch)':>7s} {'PolyGF':>7s}",
    ])
    for r in res["teams"]:
        pgf = f"{r['poly_reach_gf']:6.1%}" if r["poly_reach_gf"] is not None else "    n/a"
        lines.append(
            f"{r['team']:15s} {r['seed']:4d} {r['poly_champ_norm']:6.1%}  "
            f"{r['p_sf']:6.1%}  {r['p_gf']:6.1%}  {r['p_champ']:6.1%}  {pgf}"
        )

    lines.append("")
    if res["all_objectives_agree"]:
        c = res["objectives"]["expected_challenges"]
        lines.append("ALL 4 OBJECTIVES AGREE (Diamond Coin / E[Challenges] / Gold >=2 / 1-2-3 Points):")
        lines.append(f"  Quarterfinals : {', '.join(c['qf'])}")
        lines.append(f"  Semifinals    : {', '.join(c['sf'])}")
        lines.append(f"  Champion      : {c['champion']}")
        lines.append(
            f"  Exact odds    : >=2 QF {c['tier_qf']:.2%} | >=1 SF {c['tier_sf']:.2%} | "
            f"Champ {c['tier_gf']:.2%} | All 3 {c['p_coin']:.2%} | "
            f">=2 Chal {c['p_ge2_challenges']:.2%} | E[Chal] {c['e_challenges']:.3f}/3"
        )
    else:
        lines.append("Optimal ballots by objective (disagreement detected):")
        for key, label in (
            ("diamond_coin", "Diamond Coin (All 3)"),
            ("expected_challenges", "Max E[Challenges]"),
            ("gold_safe_ge2", "Gold-safe (>=2 Chal)"),
            ("points_123", "Points (1/2/3)"),
        ):
            c = res["objectives"][key]
            lines.append(
                f"  {label:22s}: QF=[{', '.join(c['qf'])}] SF=[{', '.join(c['sf'])}] CH={c['champion']} "
                f"(All3={c['p_coin']:.2%}, >=2={c['p_ge2_challenges']:.2%}, E[Ch]={c['e_challenges']:.3f})"
            )

    lines.append("")
    lines.append("Top 5 ballots by E[Challenges] (closest single-pick swaps):")
    best_ec = res["top_expected_challenges"][0]["e_challenges"]
    for i, c in enumerate(res["top_expected_challenges"], 1):
        delta = c["e_challenges"] - best_ec
        lines.append(
            f"  #{i} E[Ch]={c['e_challenges']:.4f} ({delta:+.4f}) All3={c['p_coin']:.2%} >=2={c['p_ge2_challenges']:.2%} | "
            f"QF=[{', '.join(c['qf'])}] SF=[{', '.join(c['sf'])}] CH={c['champion']}"
        )
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--fixture", type=Path, default=FIXTURE, help="path to playoffs fixture JSON")
    ap.add_argument("--offline", action="store_true", help="use committed market_snapshot instead of fetching Polymarket")
    ap.add_argument("--json", action="store_true", help="print machine-readable JSON")
    ap.add_argument("--write-fixture", action="store_true", help="update fixture market_snapshot and fitted ratings in place")
    args = ap.parse_args(argv)

    raw_fixture = json.loads(args.fixture.read_text(encoding="utf-8"))
    teams, stage_cfg = load_stage(args.fixture)
    S = float((raw_fixture.get("meta") or {}).get("spread", 40.0))

    if args.offline:
        snapshot = raw_fixture["market_snapshot"]
    else:
        snapshot = fetch_live_market_snapshot(teams)

    result = solve_playoffs(teams, stage_cfg, snapshot, S=S)

    if args.write_fixture:
        raw_fixture["market_snapshot"] = snapshot
        for row in raw_fixture["teams"]:
            row["rating"] = round(result["fitted_ratings"][row["name"]], 2)
        args.fixture.write_text(json.dumps(raw_fixture, indent=2) + "\n", encoding="utf-8")

    if args.json:
        print(json.dumps(result, indent=2))
    else:
        print(format_report(result))
    return 0


if __name__ == "__main__":
    sys.exit(main())
