# Singapore Major 2026 · After the final

November 24 – December 13 · 32 teams · 107 series · 208 maps · 4,511 rounds

**Keep the bracket simulator. Fix the live record first.** The central playoff draft got six of seven picks right, including both finalists and the champion. The Swiss cards passed once in three attempts. On the 50 matches with a comparable liquid price, Kalshi had a small forecasting advantage. One event leaves considerable uncertainty about that difference.

The next Major should answer one question first. **At the same time, with the same available information, does our estimate improve on the market enough to cover actual costs?** Singapore's records let us test the forecast more thoroughly than the execution.

## 1 · How the tournament turned

| Phase | What mattered | What the next forecast needs to capture |
|---|---|---|
| [Stage 1](https://news.pglesports.com/api/groupStageEndpoint?stage=1) | NIP and FlyQuest both went 3–0 without losing a map. FaZe and BC.Game were out before the deciders. Chinggis Warriors eliminated BC.Game, then lost to Wildcard in overtime. | Sweep probability matters even when qualification looks likely. NIP advancing in three cost our card a point. |
| [Stage 2](https://news.pglesports.com/api/groupStageEndpoint?stage=2) | G2 and FUT swept. FlyQuest reached 2–2 and beat 100 Thieves on Dust2, then lost the Ancient decider 1–13. NIP and 100 Thieves were the only opening-stage teams to reach Stage 3. | A strong map and a vulnerable remaining pool can coexist. Estimate the whole route through a series. |
| [Stage 3](https://news.pglesports.com/api/groupStageEndpoint?stage=3) | FURIA and FUT swept. Defending champion Falcons and top seed MOUZ went out. NIP won a 22–18 decider against Legacy to become the only Stage 1 team in the arena. | Fixed pre-event ratings missed several runs. Test how much fresh results should move ratings against a frozen control. |
| [Quarterfinals](https://news.pglesports.com/api/playoffsEndpoint) | FUT entered 6–0 in series and 10–1 in maps. NAVI swept them. G2 swept NIP. [1win swept Vitality](https://www.hltv.org/matches/2400791/vitality-vs-1win-pgl-major-singapore-2026). FURIA survived a 10–13 opener and 16–14 Dust2 against Spirit. | A correct champion pick depended on a narrow quarterfinal escape. The 1win upset was the central draft’s only miss. |
| [Medal rounds](https://news.pglesports.com/api/playoffsEndpoint) | NAVI swept G2 and FURIA swept 1win. [G2 took bronze](https://www.hltv.org/news/46241/g2-claim-third-place-over-1win-in-singapore) after losing Mirage, winning Ancient 13–6 and Dust2 13–11. | The same underdog that beat Vitality lost twice afterward. Quote each matchup independently. |

**FURIA finished 6–0 in series and 13–3 in maps.** They beat NAVI twice, once in Swiss and again in the final. FalleN won his third Major, FURIA its first, and molodoy earned MVP. [HLTV final report](https://www.hltv.org/news/46243/furia-crowned-pgl-major-singapore-champions-with-3-1-victory-over-navi) · [MVP report](https://www.hltv.org/news/46244/molodoy-claims-pgl-major-singapore-mvp-medal)

The [Swiss review](https://github.com/sweekuh/cs2-major-sim/blob/ba214936fd2e4999f4a45402632caa9ec25d0683/analysis/singapore_kalshi/review/swiss-retrospective.md) has the full team paths, roster changes, player context and standings. PGL's The One and 1win refer to the same roster here.

## 2 · Grade the cards as they stood

| Card | Simulated chance of five | Hits | Seed card | Exact hits on our card |
|---|---:|---:|---:|---|
| [Stage 1](../../../README.md) | 40.9% | 2/10 | 4/10¹ | Liquid and Eternal Fire in the middle |
| [Stage 2](https://github.com/sweekuh/cs2-major-sim/blob/ba214936fd2e4999f4a45402632caa9ec25d0683/analysis/singapore_kalshi/review/stage2-opening-round.md) | 24.0% | 3/10 | 5/10 | NAVI and 1win in the middle, Lynn Vision 0–3 |
| [Stage 3](https://github.com/sweekuh/cs2-major-sim/blob/ba214936fd2e4999f4a45402632caa9ec25d0683/analysis/singapore_kalshi/review/stage3-opening-round.md) | 28.2–34.2% | 5/10 | 2/10 | FURIA 3–0, Spirit, Vitality and NAVI in the middle, Astralis 0–3 |

¹ The Stage 1 seed card was constructed after round four. Across the two stages with prospective comparisons, the model earned eight hits and seeds seven. Each passed once. The two Stage 3 percentages come from different rating dates. They measure sensitivity to the inputs.

Stage 1 put 100 Thieves in a sweep slot and NIP in the middle. Their actual finishes were the reverse. Stage 2 put **both** sweep teams in the middle. Stage 3 got to five with Spirit's last series, even as the NIP 0–3 pick missed by three wins. We should show the cost of each slot swap and each card’s chance of clearing five across plausible ratings. More simulations narrow sampling error within a model. They cannot correct a misplaced team strength.

**Playoff draft, December 6 at 16:07 UTC.** The central bracket picked G2, NAVI, Vitality and FURIA in the quarters, NAVI and FURIA in the semis and FURIA to win. It scored **3/4 + 2/2 + 1/1 = 6/7**. Its pre-event estimate of clearing all three playoff goals was 21.4% in the central scenario. The alternative draft optimized for the worst scenario took FUT and then G2 on the top side and scored 4/7. These are saved drafts. Submission to the game client is unverified. Bronze is outside the bracket.

## 3 · Did our probabilities help?

The original paper ledger scored 100 decisions, with Brier 0.24275 and log loss 0.67854. We preserved that ledger. This second audit uses the final PGL scheduled time as a common cutoff. A late scheduled timestamp alone cannot prove play had started.

- **Seven missing.** Stage 2 G2–NIP and Lynn Vision–Nemiga, Stage 3 Legacy–NIP, Aurora–NAVI and MOUZ–Spirit, then G2–NIP and FUT–NAVI in the quarters. Separate [quarterfinal research](https://github.com/sweekuh/cs2-major-sim/blob/ba214936fd2e4999f4a45402632caa9ec25d0683/analysis/singapore_kalshi/review/playoff-quarterfinals.md) existed. Backfilling those rows would change what the operational system actually captured.
- **Two excluded on time.** NIP–Lynn Vision and HEROIC–Chinggis Warriors first appeared around 08:20 UTC against 08:00 PGL starts. Their other provider listed later starts. Keep both clocks, plus actual first-round time when known.
- **98/107 usable before the cutoff.** Favorites won 59 (60.2%). Brier is mean squared probability error. Log loss penalizes confident mistakes more heavily. Lower is better for both. A constant 50% scores 0.2500 and 0.6931.

| Scheduled cohort | Series | Favorite wins | Brier | Log loss |
|---|---:|---:|---:|---:|
| Stage 1 | 31 | 17 | .24725 | .68745 |
| Stage 2 | 31 | 20 | .23665 | .66597 |
| Stage 3 | 30 | 17 | .25634 | .70627 |
| Playoffs including bronze | 6 | 5 | .21305 | .61963 |
| **All** | **98** | **59** | **.24459** | **.68226** |

Best-of-ones scored .23958 across 36 matches. Best-of-threes scored .24931 across 61, nearly even with a coin flip. There was one best-of-five. Resampling entire scheduled UTC days 10,000 times gave a 95% interval of **−.03069 to +.02013** for model minus 50% Brier. Fifteen days and repeat teams limit this approximation.

| Favorite probability | Series | Mean prediction | Won | Observed |
|---|---:|---:|---:|---:|
| 50 to under 60% | 55 | 54.7% | 34 | 61.8% |
| 60 to under 70% | 30 | 64.4% | 14 | 46.7% |
| 70 to under 80% | 13 | 72.5% | 11 | 84.6% |

The middle band is the first diagnostic to investigate. Those 30 favorites were expected to win about 19. Among the misses were 1win beating both Aurora and Falcons, and NIP beating both NAVI and Falcons. Repeated teams mean several misses can stem from one bad strength estimate. Avoid mechanically cutting every 65% forecast to 47% on this sample.

### The market comparison

Of 53 fixtures with stored closing marks, Lynn Vision–PARIVISION involved an excluded scan. The 100 Thieves–Imperial and 9z–M80 marks arrived 51 and 35 minutes after PGL's scheduled starts. For the remaining 50 we checked both YES midpoints against the archived options, complemented the opponent’s price, and averaged them. Each scan had to fall within 30 minutes before PGL's start, after or at the forecast time. The stored model estimate was unchanged in the matched scan. The median gap from first forecast to mark was 16.63 hours.

| Same 50 series | Favorite wins | Brier | Log loss |
|---|---:|---:|---:|
| Ratings | 32 | .23585 | .66489 |
| Equal blend | 32 | .23018 | .65436 |
| Kalshi midpoint | 33 | .22781 | .65302 |

Kalshi led by .00804 Brier. The paired 95% day-bootstrap interval for model minus market was **−.01775 to +.03029** across 13 days. The market could incorporate later information. The 48 unmatched forecasts scored .25369, so the matched sample was also easier for the model. Just four playoff matches qualified. A midpoint is a benchmark. An executable comparison needs the ask, depth, fees and timing. Neither paper entry had a verified liquid closing comparison, leaving **closing-price advantage unknown, coverage 0/2**.

## 4 · What maps and vetoes actually added

We graded each played playoff map once, then gave each series one vote to check whether longer matches changed the conclusion. For the last day we reconstructed probabilities using the pre-veto rating and frozen map coefficients with the actual arena. These conditional forecasts do not establish that any quote was still available. [Map inputs](singapore_playoff_maps.csv) · [Earlier grades and timing studies](https://github.com/sweekuh/cs2-major-sim/blob/ba214936fd2e4999f4a45402632caa9ec25d0683/analysis/singapore_kalshi/review/downtime.md)

| Model | Correct favorites / 20 | Map Brier | Equal-series Brier |
|---|---:|---:|---:|
| Ratings alone | 15 | .227755 | .227142 |
| Half map effect | 14 | .227713 | .229214 |
| Full map effect | 12 | .232806 | .236057 |

The tiny half-effect advantage per map reverses with equal series weights. Half effects helped on bronze (.2237 vs .2409) and hurt on the final (.2304 vs .2198). With eight series, leave map effects as a challenger until they win on later events.

**The bigger surprise was the veto itself.** The stored bronze forecast gave Mirage–Ancient–Dust2 3.65% of its weight across 110 orders. In the final, Dust2 first had just 6.78% weight. None of 62 saved orders began Dust2–Ancient–Inferno–Cache. The highest-weight line began Ancient–Inferno–Mirage. The finite list omitted the eventual sequence. Track the probability of the first pick, of the next pick given previous actions and of omitted orders separately. Rebuild the remaining pool after each confirmed action.

| Final, FURIA perspective | Map estimate before play, conditional on arena | Score | Series estimate after result¹ |
|---|---:|---:|---:|
| Full veto known | — | 0–0 | 65.5% |
| Dust2 | 65.1% | 13–5 | 78.3% |
| Ancient | 46.9% | 13–7 | 93.6% |
| Inferno | 59.9% | 8–13 | 84.0% |
| Cache | 60.2% | 13–4 | 100% |

¹ Recomputed from independent map probabilities with half effects, including 59.8% for the unused Mirage. Mirage contributes to possible paths while the series is alive and receives no score. The frozen series model used for the actual FURIA entry was **63.0%**. The conditional estimate above belongs to a different calculation.

**Did live rounds help?** The final-day recorder captured 2,691 live snapshots across seven maps. To avoid counting the same result hundreds of times, take the first non-provisional observation at 12 completed rounds on each map. We had six such observations. The recorder joined bronze Mirage late. The halftime leader won all six. The live model with half effects scored .0277 Brier, compared with .0294 using live scores and ratings alone and .0266 with full effects. Simply picking the leader also went six for six. There were no halftime comebacks in this tiny sample to test how quickly the model should move. Next time compare with a score-only probability fitted on earlier events, including tied halves and comebacks.

The [FACEIT study](https://github.com/sweekuh/cs2-major-sim/blob/ba214936fd2e4999f4a45402632caa9ec25d0683/analysis/singapore_kalshi/review/faceit/README.md) found no public games in the preceding week for any of the 20 final-day players. Only 35 of 201 earlier maps had complete player history, with eight asymmetric observations. Missing public history tells us little about private practice. Leave it out of the production estimate.

## 5 · Decisions we should remember

**1win against Vitality.** The central estimate was 28.9%, the pessimistic one 9.9%. Two contracts at 12¢ needed 13¢ each after modeled fees. The quote was visible at that price or cheaper in 269 of 274 archived checks. We passed because of the stress rule. Two hypothetical contracts would have gained $1.74. The [large-gap replay](https://github.com/sweekuh/cs2-major-sim/blob/ba214936fd2e4999f4a45402632caa9ec25d0683/analysis/singapore_kalshi/review/large_edge_backtest.py) found two qualifying trades across 65 eligible Singapore matches in the last 30 minutes. They made $1.06 combined and lost $0.68 excluding the match that inspired the test. Ten Cologne trades lost $4.82 under proxy prices. Keep the exception on paper for a fresh test.

**1win against G2.** At 1–1 the first post-alert Dust2 ask was 40¢. The map model gave 45.25%. Ten hypothetical contracts cost $4.17 and showed $0.36 expected profit. G2 won 13–11. We passed. A retrospective that counts only the Vitality opportunity rewards the wrong behavior. [Quarterfinal quote audit](https://github.com/sweekuh/cs2-major-sim/blob/ba214936fd2e4999f4a45402632caa9ec25d0683/analysis/singapore_kalshi/review/downtime.md)

**FURIA and Ancient.** The main-model exception allowed a series position with a very thin margin and a separate small NAVI map position. FURIA won both. Judge the series entry on the price available at that moment. A one-cent increase would have erased the estimated advantage. A request to spend a particular amount should be recorded separately from a rule for sizing by uncertainty.

**Keep three ledgers distinct.** The primary paper strategy took two ten-contract match entries from 100 logged fixtures. Chinggis Warriors lost against 100 Thieves (−$2.12) and beat BC.Game (+$7.99), net **+$5.87**. The latter overlaps a real position. The [market-fed simulator](https://github.com/sweekuh/cs2-major-sim/blob/ba214936fd2e4999f4a45402632caa9ec25d0683/analysis/singapore_kalshi/README.md) separately recorded 12 Stage 1 qualification entries for **+$8.27** hypothetical, including three explicitly in play (+$3.70). Neither simulation belongs in real profit. The account-level settlement review stays outside this repository.

## 6 · Where the live system lost time

The lifecycle archive contains 92 starts, 193 map ends, 92 finishes and nine correction events with Discord receipts. Those receipts document delivery, including catch-up. We counted one possible break after every nonterminal map, so the denominator is 208 maps less 107 series. A timely observation also had to be live, consistent, undisputed and show no rounds on the following map.

| Stage | Possible breaks | Timely | Checked | Median publication age |
|---|---:|---:|---:|---:|
| 1 | 20 | 18 | 18 | 32.4 s |
| 2 | 20 | 16 | 16 | 31.6 s |
| 3 | 49 | 40 | 39 | 32.8 s |
| Playoffs | 12 | 10 | 10 | 31.7 s |
| **Total** | **101** | **84** | **83** | |

- **17 breaks lacked a timely eligible observation.** The NIP–Vitality check also expired. Both semifinals were missing from timely coverage. Catch-up alerts came too late for the windows. The central break table retained zero candidate quotes. Independent recorders did see books. We cannot assign every empty check to a price pass.
- **Of 84 timely observations, 70 matched the final map prefix exactly, six differed only in Dust2 spelling and eight had changed round scores.** All 84 agreed on the winners. One early Imperial–Wildcard map read 13–0 and finished in the archive at 13–11. Conditioning on the winner was safer here than treating every reported margin as final.
- **The final veto was published at 10:52:57 UTC, seen at 10:53:29.** A 90-second window already had about a third gone. The first map was ineligible. A fixed list of the first three map markets also delayed discovery of Cache. Refresh the market list on every veto and map transition.
- **A provider returning HTTP 403 interrupted pre-match coverage.** PGL recovery restored playoff decisions, but the separate research and operating ledgers diverged. A valid fixture should still get a time-stamped forecast and a clear unavailable-price reason during an outage.

## 7 · Changes before the next Major

The next target is [FiReMAJOR Buenos Aires in June 2027](https://www.hltv.org/news/43664/official-firemajor-buenos-aires-2027-announced). Start with a fresh tournament configuration and verify the organizer's schedule, team aliases, advancement rules and active map pool. These are proposed release checks. This review leaves execution settings and frozen records unchanged.

| Priority and timing | Change | Acceptance test |
|---|---|---|
| 1 · Before the next rehearsal | Capture every fixture independently of price availability. Record scheduled, published, received, decision and quote times. Separate paper, submitted, filled and settled in every alert. | Replay Singapore with a missing provider, duplicate event, restart, corrected winner, 13–0 correction and newly listed map four. Every fixture gets a forecast or explicit miss. No duplicate actions or stale entries. |
| 2 · During two earlier LAN events | Capture both books and all rejection reasons at first observation, veto, lock and each break. Add an alert if a scheduled match has no active recorder. | Aim for ≥95% timely pre-match and break coverage. Every eligible window ends with an archived quote or a specific reason. Report latency percentiles separately from source publication age. |
| 3 · Before roster lock | Freeze a seed card, a ratings card and one challenger. Update roster identities and map pool. Test recent results with shrinkage toward pre-event ratings and leave entire tournaments out of fitting. | Publish each card and its pass probability before play. Compare exact slots, probability calibration and pass rate across events. Keep the simple baseline if differences remain uncertain. |
| 4 · Before enabling a map adjustment | Forecast veto actions sequentially, retain probability for unseen legal orders and recompute after confirmed picks. Compare ratings, half effects and a market blend at the same timestamp. | Report omitted-order rate, per-series Brier and log loss, and fees at executable depth. Grade map wins and veto choice separately. Use a fresh event for the final decision. |
| 5 · Before risking funds | Aggregate match, title and map positions by possible outcome. Show break-even, worst loss and a one-tick price shock. Run any large-gap exception in parallel on paper. | Require explicit review when one result can flip the tournament profit or one tick erases the edge. Reconcile every fill, fee and unique settlement. Never pool hypothetical gains with cash. |

## Reproduce the audit

Run `uv run --frozen python -m analysis.singapore_kalshi.review.singapore_audit` from the repository root. It reads the [fixture export](singapore_fixtures.csv) and [played playoff maps](singapore_playoff_maps.csv) without credentials or network access. Run `uv run --frozen python -m pytest -q tests/test_singapore_retrospective.py` for the cutoff, identity, correction and outcome checks.

The bundled CSVs reproduce the scheduled forecast comparisons, break coverage and playoff map scores. The veto scenarios, round snapshots and paper decisions come from separate historical logs. The [audit script](singapore_audit.py) can rebuild the fixture export from the normalized PGL archive and read-only paper and event databases. Times are UTC. First-team probability and scores follow the team column, which can differ between exports. Break observations list only eligible transitions. The playoff map file aligns outcomes by team pair and map number. The day bootstrap uses seed 20261213. It describes uncertainty within this tournament and cannot establish performance at another Major.
