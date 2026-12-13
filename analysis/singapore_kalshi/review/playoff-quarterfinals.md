# Singapore Major quarterfinals · opening books after restart

December 10, 04:10 UTC. The listener resumed before the four quarterfinals. PGL lists every fixture as upcoming and its reviewed roster publication is unchanged. The paired Kalshi series books matched both teams and the exact scheduled kickoffs in the contract terms. [PGL playoff fixtures](https://news.pglesports.com/api/playoffsEndpoint) · [Kalshi CS2 match markets](https://api.elections.kalshi.com/trade-api/v2/markets?series_ticker=KXCS2GAME&status=open)

| Match | Kickoff UTC | First team’s paired midpoint | Ratings estimate and stress range | Cheapest ten first-side contracts with fees | First / second buy ceilings |
| --- | --- | ---: | ---: | ---: | ---: |
| G2 vs NIP | Dec 10, 09:00 | 58.5% | 57.2% (31.8%–78.2%) | $6.07 at 59¢ plus $0.17 | 30¢ / 20¢ |
| FUT vs NAVI | Dec 10, 12:00 | 49.5% | 42.0% (20.9%–79.1%) | $5.18 at 50¢ plus $0.18 | 19¢ / 19¢ |
| Vitality vs 1win | Dec 11, 09:00 | 84.5% | 71.1% (42.6%–90.1%) | $8.59 at 85¢ plus $0.09 | 40¢ / 9¢ |
| FURIA vs Spirit | Dec 11, 12:00 | 52.5% | 54.8% (32.5%–75.7%) | $5.48 at 53¢ plus $0.18 | 31¢ / 22¢ |

For all eight sides, the fee-inclusive cost exceeded the stressed probability floor. The largest central disagreement was 1win. Ten could be bought for $1.70 at 16¢ plus $0.10 via Vitality NO, giving +$1.19 at the central rating and −$0.71 at the stressed floor. Bo3.gg continued returning HTTP 403. The observations are research quotes and no paper entry or real order resulted. The FURIA midpoint of 52.5% is below the draft ballot’s previously frozen 54.14% FURIA-to-Vitality switch point when every other probability is held fixed. The opening look leaves time for later prices and vetoes to change that assessment. [Earlier playoff research](downtime.md)

| Total maps | Over / under quote, ten per side | Over probability, ratings at center and stress endpoints | Over cost with fees |
| --- | ---: | ---: | ---: |
| G2–NIP | 49¢ / 53¢ | 49.5% (42.1%–50.0%) | $5.08 |
| FUT–NAVI | 48¢ / 54¢ | 49.4% (41.5%–50.0%) | $4.98 |
| Vitality–1win | 39¢ / 65¢ | 45.8% (31.3%–50.0%) | $4.07 |
| FURIA–Spirit | 49¢ / 53.5¢ | 49.8% (43.6%–50.0%) | $5.08 |

The over pays if three maps are played under ordinary settlement. The equal-map model uses twice the product of one-map win and loss probabilities. The lower end of every stressed range is below the observed break-even price. This is a baseline for the playoff research. Map winners for the first two maps of each fixture and Day 1 sweep lines were also listed. [Kalshi CS2 total maps](https://api.elections.kalshi.com/trade-api/v2/markets?series_ticker=KXCS2TOTALMAPS&status=open)

The pregame book responses, timing, fees, and terms are in `playoff-quarterfinal-opening-books-20261210T041044Z.json` in private state. The match-schedule snapshot is independent of the first planned six-second research window, beginning at 07:30 UTC. G2–NIP’s 09:00 UTC scheduled start is inside Kalshi’s regular Thursday maintenance window. [Kalshi trading hours](https://help.kalshi.com/en/articles/13823807-what-are-trading-hours)

## December 10, 04:17 UTC · How much of the title gap is in the quarterfinals?

Observed both match books for all four quarterfinals and all eight title books in the same collection. Every observed book had two-sided ten-contract depth within 5¢. The four paired quarterfinal midpoints still matched the 04:10 sample. Enumerated all 128 bracket outcomes with only the quarterfinal probabilities replaced by those midpoints. The semifinals and best-of-five final retained the November 19 ratings and the frozen 1,410-point spread.

| Team | Ratings throughout | Market for quarterfinals | Normalized title midpoint |
| --- | ---: | ---: | ---: |
| Vitality | 23.29% | 27.93% | 33.01% |
| FURIA | 22.98% | 21.12% | 18.66% |
| FUT | 7.71% | 8.82% | 13.88% |
| NAVI | 15.57% | 13.25% | 12.92% |
| Spirit | 16.17% | 16.23% | 12.92% |
| G2 | 7.44% | 7.49% | 4.78% |
| NIP | 3.58% | 3.40% | 2.39% |
| 1win | 3.26% | 1.78% | 1.44% |

The total variation distance to the title midpoint distribution fell from .1589 to .1014. The change explains about 1.1 points of FUT’s initial 6.2-point gap and 4.6 of Vitality’s 9.7-point gap. The remaining differences could reflect later-round strength or correlated team form. A single snapshot cannot distinguish those explanations. Archive the first post-result title books and compare them with the saved conditional branches. This is a research forecast. Raw book receipts and model inputs are in `playoff-market-fed-quarterfinals-title-20261210T041735Z.json` in private state. [PGL playoff bracket](https://news.pglesports.com/api/playoffsEndpoint) · [Kalshi title event](https://api.elections.kalshi.com/trade-api/v2/events/KXCS2-PGLSG26)

## December 10, 04:46 UTC · Price the two opening maps before the veto

Collected both match tickers, both team tickers for maps one and two, and the Over 2.5 Maps book for each quarterfinal. Matched the teams and scheduled start to PGL. Required ten contracts on both sides and a spread of at most 5¢ per book. G2–NIP, FUT–NAVI and FURIA–Spirit each had the required coverage. The Vitality–1win map-two books had 12.2¢ and 12.9¢ spreads, so that fixture has no complete comparison.

| First team | First-map midpoint | Second-map midpoint | Implied decider if the opening maps are independent | Direct over midpoint / independent split |
| --- | ---: | ---: | ---: | ---: |
| G2 | 52.5% | 57.5% | 57.1% | 48.0% / 49.6% |
| FUT | 48.0% | 53.0% | 48.0% | 48.0% / 50.1% |
| 1win | 25.25% | — | — | 37.0% / — |
| FURIA | 48.75% | 54.68% | 51.6% | 47.75% / 50.12% |

The first team was more favored on map two in all three complete comparisons. The implied decider takes the series midpoint, subtracts the chance of winning both openers, and divides by the chance of a split. This is a research comparison under independence, with map-pick identities still pending. Grade each branch once the veto and actual map results arrive. Three comparable fixtures leave the split-rate disagreement unresolved. Raw book receipts and terms are in `playoff-quarterfinal-opening-cross-market-20261210T044634Z.json` in private state. [PGL playoffs](https://news.pglesports.com/api/playoffsEndpoint) · [Kalshi map winner series](https://api.elections.kalshi.com/trade-api/v2/series/KXCS2MAP)

## December 10, 05:17 UTC · How precisely do the pre-veto books price a decider?

Used the 04:46 UTC quarterfinal order books and the same ten-contract depth screen. For the three fixtures with complete coverage, the direct Over 2.5 price gives the chance of a split. The chance of a sweep by the first-listed team is half the sum of its two map-win probabilities less the split probability. Subtract that sweep probability from the team's series-win probability, then divide by the split probability to infer its chance of winning map three if played. This calculation allows dependence between the opening maps.

| Team | Independent-map estimate | Estimate using the total | Range across the observed quotes | Possible range after winning map one, if a decider follows |
| --- | ---: | ---: | ---: | ---: |
| G2 | 57.1% | 57.3% | 55.1%–59.6% | 4.7%–100% |
| FUT | 48.0% | 47.9% | 46.8%–49.0% | 0%–100% |
| FURIA | 51.6% | 51.6% | 46.7%–57.6% | 0%–100% |

Using the direct total moves the inferred midpoint by at most 0.2 percentage points. Only G2 and FUT remain on the same side of 50% across the ten-contract bid–ask ranges. Fees and sampling uncertainty are outside those ranges. The wide last column holds the observed midpoints fixed and allows the pooled map-three wins to be assigned to either opening-map order. A live estimate specific to who won the opener needs a further model assumption or a fresh executable quote. Check the pooled forecasts against the first liquid map-three books after a confirmed split and score actual deciders separately. The source and exact calculations are archived in `playoff-quarterfinal-decider-identification-20261210T051704Z.json`. [Kalshi map winner series](https://api.elections.kalshi.com/trade-api/v2/series/KXCS2MAP) · [Kalshi total maps series](https://api.elections.kalshi.com/trade-api/v2/series/KXCS2TOTALMAPS)


## December 10, 06:01 UTC · Freeze a quiet market benchmark for reopening

Across nine scans from 04:08 to 06:00 UTC, all eight title books offered ten contracts on both sides and had a top spread of 5¢ or less. Seven ten-contract midpoints were unchanged. G2 ranged from 5.0¢ to 5.5¢, while the fee-inclusive cost of buying ten YES contracts stayed at $0.64. The tournament forecast was identical across the sample. The eight-book snapshots and costs are in `playoff-title-quiet-benchmark-20261210T060142Z.json`.

Compare the final qualifying pre-closure sample with the first qualifying reopened sample. Check whether moves exceed these quiet ranges and whether their directions match the saved G2–NIP branches at the score PGL showed by reopening. Report fixtures and sides lacking depth. The nine snapshots establish a comparison range for the observed quotes. Price moves between samples and during the closure remain unobserved. [Kalshi title event](https://api.elections.kalshi.com/trade-api/v2/events/KXCS2-PGLSG26)


## December 10, 09:31 UTC · Public veto arrives ahead of PGL’s playoff feed

Pley reported NIP picking Nuke, G2 picking Anubis, and Ancient as the decider at 08:59 UTC. Its 09:12 UTC update reported G2 leading 3–2 on Nuke. At 09:31 UTC, the PGL playoff endpoint still returned upcoming, 0–0, and blank map names. The recorder retained both the official observation and the third-party timestamps. The exchange was closed.

Selecting that order from the frozen forecast moves G2 from 57.2% on team ratings alone to 52.0% with half-strength map effects and 46.9% with full-strength effects. After a G2 opening-map win the same models give 78.3% and 76.9%, and after a loss they give 28.5% and 26.9%. This is a paper sensitivity using one reported veto. It keeps the frozen neutral Anubis adjustment and does not update the official tournament state. Compare the published order and first result once they arrive in PGL’s feed. Evidence and calculations are in `playoff-qf1-public-veto-20261210T093154Z.json`. [Pley live coverage](https://pley.gg/cs2/pgl-major-singapore-2026-live-playoffs-day-1/) · [PGL playoff feed](https://news.pglesports.com/api/playoffsEndpoint)


## December 10, 10:01 UTC · G2–NIP prices after Kalshi reopens

The first closed exchange status arrived at 08:00:06 UTC. The last complete open sample before closure was 07:59:54 UTC. The first complete reopened sample was 10:00:03 UTC. Both samples had ten contracts available on both sides for each match and title ticker shown below. HLTV reported G2 taking Nuke 13–10. PGL’s playoff feed still showed the fixture as upcoming at reopening. The research comparison uses the HLTV result and leaves it out of the official execution inputs.

| Kalshi YES contract | Before maintenance bid / ask | At reopening bid / ask |
| --- | ---: | ---: |
| G2 to win the series | 58¢ / 59¢ | 81¢ / 84¢ |
| NIP to win the series | 40¢ / 41¢ | 16¢ / 18¢ |
| G2 to win the title | 5¢ / 6¢ | 5¢ / 10¢ |
| NIP to win the title | 2¢ / 3¢ | 2¢ / 3¢ |

Reweighting the saved day-one title branches on G2 winning Nuke gives G2 a 76.9%–78.3% chance to take the series and a 10.0%–10.2% title chance across the two veto adjustments. The paired reopening series midpoint was 82.75%. Feeding that midpoint into the same bracket gave G2 a 10.77% title chance. G2’s title bid stayed at 5¢ while the offer widened from 6¢ to 10¢. The title book provides limited evidence that executable demand moved with the series quote. Fee-inclusive costs and conservative bounds still apply. The recorded observations are in `playoff-qf1-exchange-maintenance-quotes-20261210.json` and the branch results are in `playoff-qf1-reopen-branch-comparison-20261210T100150Z.json`. [HLTV live match](https://www.hltv.org/major/match/2400789/g2-vs-ninjas-in-pyjamas-pgl-major-singapore-2026) · [Kalshi title event](https://api.elections.kalshi.com/trade-api/v2/events/KXCS2-PGLSG26)


## December 10, 10:30 UTC · Did the first quote survive reopening?

Pley timestamped G2’s 13–10 Nuke win at 09:54 UTC and described Anubis as about to start in its 10:09 UTC update. In 90 recorder samples from 10:00 through 10:09 UTC, offers for ten G2 series YES stayed at 83–84¢. The G2 title bid held at 5¢ while offers ranged from 7¢ to 10¢. All four series and title books had two-sided depth with spreads of 5¢ or less in those samples. The series price held near reopening, while the title offer moved without a higher bid.

The Pley times mark coverage updates. A verified break still requires independent timing for the next map and a confirmed PGL result. PGL’s playoff feed still showed the series as upcoming at 10:30 UTC. The quote series is in `playoff-qf1-first-nine-minutes-reopening-20261210.json`. [Pley live coverage](https://pley.gg/cs2/pgl-major-singapore-2026-live-playoffs-day-1/) · [PGL playoff feed](https://news.pglesports.com/api/playoffsEndpoint)


## December 10, 10:45 UTC · Official G2–NIP score arrives

The first recorder response showing the quarterfinal live arrived at 10:41:58 UTC. It confirmed G2’s 13–10 Nuke win and the Nuke, Anubis and Ancient order. That observation came about 48 minutes after Pley’s time-stamped map result. The listener recorded and delivered both the start and map-end events. The tournament simulator then used the confirmed 1–0 score, replacing the forecast used at reopening. The official forecast put G2’s title chance at 9.83%, with a 4.38%–13.32% scenario range. At 10:45 UTC the title YES ask was 9¢ for ten contracts. The order scan found no qualifying position. Bo3.gg still returned HTTP 403, leaving independent next-map timing unavailable. [PGL playoff feed](https://news.pglesports.com/api/playoffsEndpoint) · [Pley live coverage](https://pley.gg/cs2/pgl-major-singapore-2026-live-playoffs-day-1/)


## December 10, 11:15 UTC · G2 advances to the semifinal

The first official final was observed at 11:01:17 UTC. G2 beat NIP 2–0, winning Nuke 13–10 and Anubis 13–9. The listener delivered the second map-end and series-finish events. The updated forecast puts G2’s title chance at 13.12%, with a 5.91%–17.48% scenario range. The 11:15 UTC order book showed ten title YES contracts near 11¢ per contract, for $1.17 including fees. The implied net expected payout was +$0.14 at the central estimate and −$0.58 at the low estimate. The scan passed on the position. G2 awaits FUT or NAVI, whose quarterfinal remains scheduled for 12:00 UTC. [PGL playoff feed](https://news.pglesports.com/api/playoffsEndpoint) · [Kalshi title event](https://api.elections.kalshi.com/trade-api/v2/events/KXCS2-PGLSG26)


## December 10, 11:31 UTC · Freeze FUT–NAVI prices with G2 through

The paired FUT–NAVI series midpoint was 48.0% for FUT at 11:31 UTC, down from 49.5% in the opening sample. With G2 through, weighting the two saved semifinal branches by that midpoint gives title estimates of 13.16% for G2, 8.33% for FUT, and 13.32% for NAVI. The FUT and NAVI title midpoints were 14.0% and 13.5%, respectively. The pre-match series price explains little of the gap on FUT. The production scenario range still spans the offered price. The book and branch inputs are in `playoff-qf2-midday-book-and-title-branches-20261210T113123Z.json`. Compare the branches after the official result or a confirmed intermediate score. [PGL playoff feed](https://news.pglesports.com/api/playoffsEndpoint) · [Kalshi FUT–NAVI market](https://api.elections.kalshi.com/trade-api/v2/events/KXCS2GAME-26DEC100700NAVIFUT)


## December 10, 13:01 UTC · FUT–NAVI veto and first-map branches

Pley published Ancient (NAVI), Dust II (FUT) and Nuke (decider) at 12:21 UTC. HLTV shows the same picks. PGL marked the series live, with map names still blank at this check. Selecting the announced order from the frozen forecasts lowers FUT’s pre-map series estimate from 42.0% to 39.2%–40.4%. With Dust II and Nuke remaining, the same scenarios give FUT 22.0%–24.2% after a loss on Ancient and 71.9%–74.4% after a win. The ratings-only branches are 19.9% and 69.3%, respectively. These are paper forecasts conditional on either completed opening-map result. The last liquid pre-start pair at 11:59:54 UTC put FUT at 49.0%. Source observations and model selections are in `playoff-qf2-veto-branch-20261210T130118Z.json` and `playoff-qf2-last-scheduled-prestart-20261210.json`. [Pley live coverage](https://pley.gg/cs2/pgl-major-singapore-2026-live-playoffs-day-1/) · [HLTV match coverage](https://www.hltv.org/major/match/2400790/fut-vs-natus-vincere-pgl-major-singapore-2026)


## December 10, 13:15 UTC · NAVI takes Ancient

The recorder first saw the official 13–10 NAVI win at 13:14:21 UTC. The first complete book requests after that response went out at 13:14:27. FUT series YES offered ten contracts at 28¢, and NAVI YES at 73¢. The paired FUT midpoint fell from 49.0% before kickoff to 27.5%. The two veto branches gave FUT 22.0%–24.2% with Dust II and Nuke remaining. The production ratings-only estimate was 19.9%. The listener delivered the map-end notification and recorded the decision. Bo3.gg still returned 403, so independent timing for the next map remained unavailable.

At that first sample the FUT title book moved from 13¢ / 15¢ to 8¢ / 12¢ and NAVI moved from 13¢ / 14¢ to 14¢ / 15¢. Reweighting the frozen title paths by the two veto forecasts gives FUT 3.82%–4.20% and NAVI 19.42%–19.97%. Using the series midpoint gives FUT 4.77% and NAVI 18.57%. The updated production forecast puts NAVI at 20.14%, with a 9.39%–26.35% scenario range. No order qualified. The four books and official map observations are in `playoff-qf2-first-books-after-ancient-20261210.json`. [PGL playoff feed](https://news.pglesports.com/api/playoffsEndpoint) · [Kalshi FUT–NAVI market](https://api.elections.kalshi.com/trade-api/v2/events/KXCS2GAME-26DEC100700NAVIFUT)


## December 10, 14:45 UTC · NAVI advances to play G2

PGL confirmed a 2–0 NAVI sweep of FUT, with Ancient 13–10 and Dust II 13–11. The recorder first observed the final at 14:31:16 UTC and the listener delivered the last map and series events. The new tournament estimates are 25.91% for NAVI and 12.03% for G2, close to the previously frozen G2–NAVI branch at 25.62% and 12.00%. Ten NAVI title YES at 24¢ cost $2.53 with fees. The 13.95%–29.97% scenario range spans that cost. The scan found no qualifying orders. The semifinal is Saturday at 09:00 UTC. No corresponding Kalshi match, map, total, or spread listings were open in the 14:46 UTC check. [PGL playoff feed](https://news.pglesports.com/api/playoffsEndpoint) · [Kalshi title event](https://api.elections.kalshi.com/trade-api/v2/events/KXCS2-PGLSG26)


## December 10, 15:01 UTC · Grade the first two quarterfinal forecasts

G2 and NAVI both won in two maps. Of the frozen forecasts and archived market observations, the ratings-only model had the lowest Brier score on this two-series sample. The half-strength veto adjustment reduced confidence in G2 and raised FUT’s comeback chance after it lost the opener. Both changes went against the eventual results.

| Forecast | Before play Brier / log loss | After opener Brier / log loss |
| --- | ---: | ---: |
| Ratings only | .180 / .552 | .041 / .225 |
| Half-strength veto effects | .197 / .586 | .048 / .247 |
| Full-strength veto effects | .218 / .627 | .056 / .270 |
| Kalshi paired midpoints | .204 / .601 | .053 / .256 |

The G2–NIP market benchmark uses the last complete book before maintenance, about an hour before kickoff, and the first complete book after reopening for the opener comparison. The FUT–NAVI benchmark uses the last complete pre-start sample and the first complete books requested after PGL’s opener update. The cuts differ across fixtures, and the sample cannot establish which forecast is better. Continue grading the frozen methods on the remaining quarterfinals. Exact probabilities and scores are in `playoff-qf-day-one-forecast-grades-20261210T150119Z.json`. [PGL playoff results](https://news.pglesports.com/api/playoffsEndpoint)


## December 10, 15:16 UTC · Freeze the first semifinal ratings

PGL lists G2–NAVI as a best-of-three at 09:00 UTC on December 12. At this check the match had no open Kalshi listing. The existing match model gives G2 39.5% using November 19 strengths. The same fitted spread gives G2 51.6% with the earlier strengths, so the favored team depends on the rating snapshot. The full match stress range is 18.5%–72.1%, including the historical residual allowance. Compare those frozen probabilities with the first liquid paired market and the eventual result. The simulation ID, fixture and inputs are in `playoff-sf1-ratings-prior-20261210T151631Z.json`. [PGL playoff feed](https://news.pglesports.com/api/playoffsEndpoint)


## December 10, 16:31 UTC · G2–NAVI listing cites the other semifinal’s time

Kalshi opened series, opening-map winner and total-map contracts for G2–NAVI. Their terms say December 12 at 07:00 Eastern, or 12:00 UTC. PGL’s bracket and playoff feed put G2–NAVI in semifinal one at 17:00 SGT, or 09:00 UTC. Semifinal two occupies the 12:00 UTC slot. The three-hour difference exceeds the fixture matcher’s tolerance, so the new listings are on hold for match pricing and execution until the terms and schedule can be reconciled. Archived both sources in `playoff-sf1-market-time-discrepancy-20261210T163106Z.json`. [PGL official bracket](https://www.pglesports.com/cs2/pgl-major-singapore-2026/) · [Kalshi series terms](https://api.elections.kalshi.com/trade-api/v2/events/KXCS2GAME-26DEC120700NAVIG2)


## December 11, 09:15 UTC · Vitality–1win veto

1win picked Cache, Vitality picked Inferno, and Mirage was left as the decider. The recorder first saw all three official map names at 09:03:32 UTC. The frozen HLTV simulation ranked Cache and Mirage in the top three and favored Dust2 over Inferno. Its Brier score for inclusion across the seven maps was .152, versus .245 for a uniform three-of-seven forecast.

For the confirmed order, the frozen veto-aware scenarios give Vitality a 73.5%–75.7% series win chance, compared with 71.1% from ratings alone. The last pre-start paired Kalshi midpoint was 87.5% for Vitality at 08:59:56 UTC. The veto-aware scenarios give Vitality 89.4%–91.3% if it wins Cache and 45.5%–49.2% if it loses. The map-two check froze both Inferno branches before play. Grade the selected branch after both results are official. No real position was opened at this check. [PGL playoff results](https://news.pglesports.com/api/playoffsEndpoint) · [HLTV veto](https://www.hltv.org/matches/2400791/vitality-vs-1win-pgl-major-singapore-2026)

## December 11, 10:15 UTC · 1win takes Cache

1win won its pick 13–11. The recorder first saw PGL's result at 10:11:35 UTC and requested the next books at 10:11:40. 1win's paired series midpoint moved from 12.5¢ before kickoff to 38.5¢. Ten 1win series YES contracts were offered at 39¢ with $0.17 in fees, for a $4.07 total. The two frozen veto scenarios put 1win at 50.8%–54.5% with Inferno and Mirage left, for hypothetical net EV of $1.01–$1.38 on that snapshot. The live ratings-only estimate was 58.4%, with a 35.1%–79.7% range. At the conservative estimate, expected P&L was −$0.56 for ten. Bo3.gg still returned HTTP 403, so the independent map-break check could not be completed. The listener delivered the map event and reran the simulation. No order filled.

The first ten-contract 1win title book changed from 1¢ / 2¢ before play to 2¢ / 4¢ rounded, or $0.43 to buy ten after fees. The tournament simulation now puts 1win at 6.1% (2.8%–10.6%), close to the frozen 6.0% branch after winning Cache. Vitality fell to 12.7% (2.4%–34.0%), close to the frozen 12.9% branch. Its first title quote was about 28.3¢ / 31¢. The selected map-two paper branch makes Vitality 63.4% on Inferno after losing Cache, versus 70.6% from the pick alone. Raw books and timings are in playoff-qf3-map1-first-books-20261211.json in private state. [PGL playoff results](https://news.pglesports.com/api/playoffsEndpoint) · [Kalshi series](https://api.elections.kalshi.com/trade-api/v2/events/KXCS2GAME-26DEC110400VITONE)

## December 11, 11:30 UTC · 1win sweeps Vitality

1win took Inferno 13–7 and advanced 2–0. PGL first published the series result at 11:21:11 UTC, the recorder observed it at 11:21:43, and the listener delivered the map-end and match-finish events. 1win faces the FURIA–Spirit winner. On the first post-final tournament scan, 1win title YES was 10¢ bid / 12¢ ask. At 11:30 UTC the ask was 11¢, or $1.17 after fees for ten. Its simulated title chance rose from 3.0% before the quarterfinal to 10.6% (6.1%–17.7%). The frozen central branches put it at 9.6% against FURIA and 11.1% against Spirit.

Spirit champion NO returned to the watchlist. At 11:31:28 UTC, ten at 75¢ plus $0.14 in fees cost $7.64. The model gives NO 80.57% (77.33%–83.29%), or +$0.42 in central EV and +$0.09 at the low estimate. The ten-contract ceiling is 76¢. The existing Spirit position blocked an additional order. Discord acknowledged the watch update. [PGL playoff results](https://news.pglesports.com/api/playoffsEndpoint) · [Kalshi Spirit champion market](https://api.elections.kalshi.com/trade-api/v2/markets/KXCS2-PGLSG26-TS)

### Score the first three quarterfinal forecasts

| Forecast | Before first map Brier / log loss | After first map Brier / log loss |
| --- | ---: | ---: |
| Ratings only | .288 / .782 | .085 / .329 |
| Half-strength veto effects | .311 / .833 | .101 / .367 |
| Full-strength veto effects | .336 / .890 | .118 / .405 |
| Kalshi paired midpoints | .391 / 1.093 | .161 / .488 |

The ratings-only model has been closer across these three series. The market benchmark for G2–NIP came from before the maintenance closure and the veto forecasts use map picks confirmed around the start. The comparison mixes observation times and the sample is small. In the separate Inferno test, adding the opener result moved Vitality's forecast from 70.6% to 63.4%. It improved the Brier score from .499 to .401 on this one map. Keep the baseline and grade the frozen FURIA–Spirit branch before drawing a conclusion. Exact grades are in playoff-qf-first-three-forecast-grades-20261211.json in private state.

## December 11, 12:45 UTC · FURIA–Spirit veto

Spirit picked Ancient, FURIA picked Dust II, and Mirage was left as the decider. The recorder first saw the official map order at 12:42:33 UTC. PGL retained the original 12:00 UTC scheduled start, while HLTV shows 12:40 UTC. The price benchmark uses the earlier scheduled cutoff. The last paired ten-contract midpoint at 11:59:56 UTC was 51.5¢ for FURIA.

All three maps were in the top three of HLTV's frozen veto forecast. Its inclusion Brier score was .097 against .245 for a uniform three-of-seven forecast. The two frozen veto-aware scenarios give FURIA 56.9%–58.7% before any map result, 81.9%–85.4% if it wins Ancient, and 32.7%–37.0% if it loses. The ratings-only pre-map estimate was 54.8%. Nothing qualified for an order at this check. [PGL playoff feed](https://news.pglesports.com/api/playoffsEndpoint) · [HLTV veto](https://www.hltv.org/matches/2400792/furia-vs-spirit-pgl-major-singapore-2026)

## December 11, 13:45 UTC · Spirit wins Ancient

Spirit took the opener 13–10. The recorder saw the result at 13:34:53 UTC and requested the next books at 13:34:59. The first paired FURIA series midpoint was 28.75¢, down from 51.5¢ before the scheduled start. The frozen veto estimates for a FURIA comeback were 32.7%–37.0%, compared with 28.3% from ratings alone. The independent map feed returned HTTP 403. The listener delivered the result and reran the tournament forecast.

The latest title forecast gives Spirit 30.8%, FURIA 13.7% and 1win 11.0%. The frozen branch after 1win advanced and Spirit won Ancient gave them 31.1%, 14.1% and 10.7%, respectively. The earlier Spirit champion NO watch was withdrawn after the repricing. The selected research forecast gives FURIA 54.3% on Dust II after losing Ancient, versus 62.3% using the pick alone. The raw sample is in playoff-qf4-map1-first-books-20261211.json in private state. [PGL playoff feed](https://news.pglesports.com/api/playoffsEndpoint)

## December 11, 15:15 UTC · FURIA forces Mirage

FURIA won Dust II 16–14 in overtime. The recorder first saw the result at 15:07:20 UTC. The next paired series midpoint was 52.5¢ for FURIA, with ten offered at 53¢ plus $0.18 in fees. The frozen map model gives FURIA 53.8%–54.3% on Mirage. The live ratings estimate is 53.2% (38.1%–67.9%). The quoted ten-contract cost was $5.48. Independent break timing remained unavailable and no order filled. The updated title forecast gives FURIA 25.9%, Spirit 20.2% and 1win 10.6%.

For the two Friday map-two forecasts, adding the opener result improved the mean Brier score from .321 to .305 and log loss from .849 to .807. It helped on Inferno and hurt on Dust II. Two maps are too few to select a model. Retain both forecasts for a larger prospective test. Exact post-map books are in playoff-qf4-map2-first-books-20261211.json in private state. [PGL playoff feed](https://news.pglesports.com/api/playoffsEndpoint)

## December 11, 16:20 UTC · FURIA advances to face 1win

FURIA won Mirage 13–8 and the quarterfinal 2–1. The recorder captured the final at 16:14:10 UTC and stopped on schedule after all four quarterfinals. The match-finish webhook reached Discord. PGL lists G2 vs NAVI on Saturday at 09:00 UTC and FURIA vs 1win at 12:00 UTC. The 1win rematch has no matching series contract yet. The G2–NAVI listing still carries 12:00 UTC, so its fixture remains unmatched.

The title forecast is FURIA 49.9%, NAVI 27.0%, G2 13.5% and 1win 9.6%. FURIA and 1win agree closely with the frozen 1win–FURIA branch, at 49.9% and 9.6%. The two existing Spirit champion NO contracts are awaiting venue settlement. No additional real or paper position was opened. [PGL playoff feed](https://news.pglesports.com/api/playoffsEndpoint) · [Kalshi title event](https://api.elections.kalshi.com/trade-api/v2/events/KXCS2-PGLSG26)

### Score all four quarterfinals

| Forecast | Before first map Brier / log loss | After first map Brier / log loss |
| --- | ---: | ---: |
| Ratings only | .267 / .736 | .192 / .562 |
| Half-strength veto effects | .280 / .766 | .189 / .554 |
| Full-strength veto effects | .295 / .801 | .188 / .553 |
| Kalshi paired midpoints | .352 / .986 | .248 / .678 |

Including the last quarterfinal puts both veto adjustments slightly ahead of ratings alone after the opener. Ratings alone still scored best before play on these four matches. The observations came from different cutoffs, including the Thursday maintenance window. Four series are enough to score these forecasts and too few to select an adjustment. Exact scores are in playoff-qf-all-four-forecast-grades-20261211.json in private state.
