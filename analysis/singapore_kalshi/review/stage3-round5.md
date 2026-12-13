# Singapore Major Stage 3 Round 5

PGL published three best-of-three elimination matches for December 6. The simulator reproduced all three pairings from the 30 completed Stage 3 matches. Each winner advances to playoffs at 3–2. Each loser goes out at 2–3. [Official PGL Stage 3 match sheet](https://news.pglesports.com/api/groupStageEndpoint?stage=3)

| December 6 UTC | Pacific time | Match | First team fair and stress range | Buy ceilings, first / second |
| --- | --- | --- | ---: | ---: |
| 06:00 | Dec 5, 10 p.m. | NIP vs Legacy | 43.8% (22.8%–66.4%) | 21¢ / 31¢ |
| 08:30 | Dec 6, 12:30 a.m. | NAVI vs Aurora | 47.4% (13.6%–68.5%) | 12¢ / 29¢ |
| 11:00 | Dec 6, 3 a.m. | MOUZ vs Spirit | 56.1% (33.6%–78.2%) | 32¢ / 20¢ |

The 15:01 UTC check on December 5 found no Kalshi match-winner listings for these fixtures. The ceilings are whole-cent entry prices for ten contracts after estimated fees at the conservative end of each range. Bo3.gg returned HTTP 403, so independent schedule verification and the production pre-match scan remain unavailable. No new paper entry or real order. [Kalshi match markets](https://api.elections.kalshi.com/trade-api/v2/markets?series_ticker=KXCS2GAME&status=open)

## First available Kalshi match prices

At 17:00:51 UTC, both sides of all three match markets matched PGL's teams and original scheduled starts. Each model-favored side had ten contracts available on its own YES listing. The conservative net expected value uses the lower end of the stress range and includes the quoted fee.

| Team | Ask for ten | Estimated fee | Total debit | Conservative ceiling | Conservative net EV |
| --- | ---: | ---: | ---: | ---: | ---: |
| Legacy | 42¢ | $0.18 | $4.38 | 31¢ | −$1.02 |
| Aurora | 36¢ | $0.17 | $3.77 | 29¢ | −$0.62 |
| MOUZ | 49¢ | $0.18 | $5.08 | 32¢ | −$1.72 |

All six match sides fall below the conservative return threshold at the observed prices. The three new Over 2.5 Maps markets also matched the fixtures and times. The unannounced map pairs give a 48.8%–50.6% chance of a third map across the three fixtures. NIP–Legacy had no ten-contract NO route, and the other totals had 77¢ and 97¢ spreads. The first depth ladders, receipt times and terms are in `stage3-round5-first-match-and-total-books-20261205.json` in private state. [Kalshi match markets](https://api.elections.kalshi.com/trade-api/v2/markets?series_ticker=KXCS2GAME&status=open) · [Kalshi total-map markets](https://api.elections.kalshi.com/trade-api/v2/markets?series_ticker=KXCS2TOTALMAPS&status=open)

## Open positions and Pick’Em

The existing Aurora playoff YES position pays if Aurora beats NAVI. The tournament model puts that at 53.1% (51.1%–66.9%). At 15:00 UTC, ten YES averaged 38¢ plus $0.17 in fees, with a 36¢ spread at that size. The model implies +$1.34 net centrally and +$1.14 at its lower estimate, but the spread exceeds the 5¢ limit. The quote did not qualify.

The frozen card has three points locked from FURIA 3–0, Astralis 0–3, and Vitality’s qualification. Aurora or NAVI will supply the fourth point. Spirit supplies the fifth if it beats MOUZ. The tournament simulation estimates a 43.7% chance of five correct, with a 39.6%–46.6% range across its stress estimates. The frozen picks are intact.

Kalshi finalized Aurora’s Round 4 match win. Both Falcons NO positions and both BB Team YES positions were still awaiting settlement at the 15:01 snapshot. No anticipated payouts have been added to the tournament budget.

## First-map scenarios before the veto

These are the first team’s series probabilities after the opener, across all possible remaining maps using the frozen half-strength map adjustment. In Round 5, a series win also means playoff qualification. The six Round 4 results favored ratings plus the map score over the two veto adjustments, so both adjustments remain research comparisons. The map priors are frozen in `stage3-round5-veto-map-priors-20261205.json` in private state.

| First team | Wins the opener | Loses the opener |
| --- | ---: | ---: |
| NIP | 67.6%–76.4% | 18.5%–26.3% |
| NAVI | 69.9%–78.3% | 20.4%–28.5% |
| MOUZ | 77.2%–82.2% | 27.3%–33.5% |

## December 6, 01:31 UTC watch update

| Playoff payout | Kalshi route | Ten contracts after fees | Tournament fair range | Net EV at low estimate | Buy ceiling |
| --- | --- | ---: | ---: | ---: | ---: |
| Aurora qualifies | `KXCS2QUALIFIERS-26PGLSGPO-NAVI` NO, 36¢ | $3.77 ($0.17 fees) | 51.07%–66.89% | +$1.34 | 49¢ |
| MOUZ qualifies | `KXCS2QUALIFIERS-26PGLSGPO-MOUZ` YES, 49¢ | $5.08 ($0.18 fees) | 53.42%–60.37% | +$0.26 | 51¢ |

Both matchups are 2–2. Aurora's equivalent match YES cost $3.66 and MOUZ's $5.08. At the independent match model's lower estimates, those quotes give −$0.51 and −$1.72 respectively. The NAVI NO qualifier has the same ordinary payout as the five Aurora playoff YES contracts already held. MOUZ and Spirit have linked title exposure. Discord acknowledged one notice per matchup. Bo3.gg still returned HTTP 403 and the required scan could not complete. The paired order books and exact terms are in `stage3-round5-first-liquid-qualifier-watches-20261206T0130.json` in private state. [Kalshi playoff markets](https://api.elections.kalshi.com/trade-api/v2/markets?event_ticker=KXCS2QUALIFIERS-26PGLSGPO)


### December 6, 03:46 UTC · MOUZ title at 6¢

Ten MOUZ champion YES contracts were offered at 6¢ plus $0.04 in fees ($0.64 total, 1¢ spread). The updated market-fed model, using the three match books observed alongside the title book, puts MOUZ at 12.46% (6.54%–15.81%), equivalent to +$0.61 central EV and +$0.01 at the lower estimate. The conservative ceiling is now 6¢. The ratings simulation remains at 14.79% (7.87%–19.61%). The ledger already holds five MOUZ champion YES contracts. This remains a watch through the MOUZ–Spirit decider at 11:00 UTC. Bo3.gg verification is still unavailable. The raw quotes and scenario outputs are archived in private state as stage3-round5-three-market-fed-bracket-projection-20261206T0344.json and stage3-round5-mouz-market-fed-stress-20261206T0344.json.


### December 6, 04:45 UTC · MOUZ title quote above the 6¢ ceiling

Ten MOUZ champion YES contracts returned to 7¢ plus $0.05 in fees ($0.75 total, 1¢ spread). The three match markets and estimated title odds were unchanged from 03:46 UTC. The market-fed 12.46% central estimate gives +$0.50 EV per ten, and its 6.54% lower estimate gives −$0.10. The ratings-only lower estimate was still 7.87%. The 6¢ market-fed ceiling stands, with five existing contracts and no new order. The updated quotes and scenarios are in stage3-round5-three-market-fed-bracket-projection-20261206T0444.json and stage3-round5-mouz-market-fed-stress-20261206T0444.json.


### December 6, 06:16 UTC · NIP–Legacy veto

PGL marked the series live at 06:01:46 UTC and published Inferno, Ancient and Mirage before any map result. The paired Kalshi benchmark immediately before scheduled kickoff was 54.5% for NIP. With the actual map order, the frozen map model gives NIP 48.6% for the series, up from 43.8% using ratings alone. It gives NIP 74.5% after winning Inferno and 24.3% after losing Inferno. These are research estimates. The Bo3.gg feed remains unavailable for real map-break verification.


### December 6, 06:39 UTC · Legacy wins Inferno

PGL published Legacy's 13–5 Inferno win. At 06:39:52 UTC, after the recorder first saw the result, the cheaper equivalent series offer was ten NIP NO at 70.0¢, costing $7.15 with $0.15 in fees. The paired Legacy market midpoint was 70.0%. The frozen veto model gave Legacy 75.7% and the ratings scenarios gave it 79.0% (62.6%–90.4%). The veto estimate gave $+0.42 per ten at the archived offer. The lower ratings estimate gave $-0.89. Bo3.gg did not verify the break. The live worker recorded three checks and no fill.


### December 6, 07:00 UTC · Aurora qualifier watch withdrawn

NAVI playoff NO widened to a 6.5¢ spread at 06:59:48 UTC. At the fresh 07:00:28 UTC check, ten were available at 39¢ plus $0.17 fees ($4.07 total). Aurora playoff YES offered the equivalent normal-format payout for $3.93 including fees, with a 9.6¢ spread. The 5¢ spread limit excludes both. The qualifier estimate stays at 53.14% (51.07%–66.89%) and its price ceiling is 49¢ under a qualifying spread. The 35¢ equivalent match offer still fails the separate match model floor. The five signed Aurora playoff YES contracts at 22¢ are still open. MOUZ playoff YES holds at 49¢ with a spread now at the 5¢ limit. Raw quotes are in stage3-round5-qualifier-watch-recheck-20261206T0659.json.


### December 6, 07:48 UTC · NIP wins Ancient and forces Mirage

PGL initially listed Ancient as 13–0 to NIP in the map-end event and subsequently corrected it to 13–10. The map winner and 1–1 series score agree. At 07:48:22 UTC, after the recorder saw the corrected score, two equivalent ways to back Legacy on Mirage offered ten at 48¢ per contract plus $0.18 fees ($4.98 total), with a 1¢ spread. The frozen veto model gives Legacy 54.34% (+$0.45 net EV per ten). The ratings model gives 54.15% (38.86%–69.07%), for −$1.09 at the low estimate. The conservative limit is 37¢ per contract at ten. These quotes are archived for research. Bo3.gg did not verify the break, and the worker recorded no fill. The map win and score change triggered a fresh tournament simulation.


### December 6, 09:30 UTC · NIP qualifies after four overtimes on Mirage

PGL confirmed NIP 2–1 over Legacy, with Mirage ending 22–18. The round-score revision on Ancient did not change a map winner. The grading script compared the published final with a fresh PGL match sheet and used the unchanged Inferno winner. Before kickoff, the match book priced NIP at 54.5% and the ratings estimate was 43.8%. After Inferno, the first eligible paired book observed after PGL gave NIP 30.0%. The frozen ratings and veto models gave NIP 21.0% and 24.3%. The experimental market-plus-veto forecast gave NIP 34.0%. This is one graded series, with no independent map timing. The tournament simulation now locks NIP into the playoffs. All four remaining simulated draws put NIP against G2, pending PGL's published quarterfinals.


### December 6, 10:02 UTC · NAVI–Aurora starts on Dust II

PGL marked the delayed match live at 10:02:00 UTC. The confirmed order was Dust II, Mirage and Anubis. The recorder first saw all three map names before a result at 10:02:35 UTC. The 08:30 scheduled-cutoff benchmark was 34.5% for Aurora, and the final paired quote before PGL went live was 35.5%. The frozen ratings-only estimate was 52.6% for Aurora. With the actual veto, it gives Aurora 56.8% for the series, 78.9% if they win Dust II and 29.2% if they lose it. The five signed Aurora playoff YES contracts cover the same outcome under the normal format. These are research forecasts, with no real order or independently verified map start.


### December 6, 10:46 UTC · NAVI wins Dust II

PGL published NAVI’s 13–5 win at 10:46:26 UTC. The first eligible paired match quote after the recorder saw it was ten Aurora YES at 16¢ plus $0.10 fees ($1.70) at 10:47:00 UTC. The equivalent NAVI NO cost the same. The frozen veto model gives Aurora 29.18% to win both remaining maps (+$1.22 per ten). The live ratings model gives 26.79% (13.98%–59.08%), for +$0.98 centrally and −$0.30 at the low end. The ten-contract conservative ceiling was 13¢. The updated tournament simulation put Aurora’s playoff chance at 26.83% (25.42%–38.77%). Both playoff books still failed the 5¢ spread limit at 10:59 UTC. Our Aurora playoff YES and champion YES positions remain open. Bo3.gg verification was unavailable. No order filled.


### December 6, 11:56 UTC · NAVI qualifies and Aurora is eliminated

NAVI beat Aurora 2–0, winning Dust II 13–5 and Mirage 13–9. The tournament simulator now fixes NAVI in the playoffs. This result implies zero payouts on the existing five Aurora playoff YES and five Aurora champion YES contracts under their published terms. Their combined signed cost including fees was $1.2670. Kalshi still showed both markets as active and returned no signed settlement. The NAVI champion NO position remains open. This result gives the frozen Pick’Em its fourth correct entry. Spirit still needs to beat MOUZ for its fifth.


### December 6, 12:16 UTC · Remaining Pick’Em and portfolio paths

With NIP and NAVI qualified, the frozen card needs Spirit to win the last series for its fifth hit. The current ratings simulations put that at 43.25% (39.61%–46.31%). The signed ledger has $49.73 available. Across the normal settlement outcomes and with no further trades, eventual cash can be $54.73 or $56.73 if Spirit qualifies and $54.73, $56.73 or $61.73 if MOUZ qualifies. The simulator-weighted ending balance is $56.91. Credit the outstanding qualifying and title payouts only when Kalshi confirms the receipts. The scenario breakdown is archived in stage3-round5-after-nip-navi-portfolio-20261206.json.


### December 6, 12:23 UTC · MOUZ–Spirit starts on Ancient

PGL marked the series live at 12:23:30 UTC and published Ancient, Mirage, and Dust II before either team completed a map. The last paired quote before the scheduled kickoff implied 49.5% for Spirit. The last paired quote before the PGL start implied 50.5%. The frozen ratings-only series estimate was 43.9% for Spirit. The frozen map model, using the published veto, puts Spirit at 41.2% for the series and the fifth Pick’Em hit, 66.5% if Spirit wins Ancient and 17.8% if Spirit loses it. The ledger holds MOUZ champion YES and Spirit champion NO. The recorder is capturing both playoff contracts and MOUZ champion alongside match quotes.


### December 6, 13:09 UTC · MOUZ wins Ancient

MOUZ took Ancient 13–9. The updated tournament simulation puts Spirit at 21.62% to win the series and earn the fifth Pick’Em hit. The veto model puts Spirit at 17.76%. At the first paired observation after the recorder saw PGL’s result, the match books implied 75.0% for MOUZ, with the lowest ten-contract series offer at $7.64 after fees. The qualifier books for equivalent MOUZ exposure still exceeded a 5¢ spread. MOUZ champion YES held at $0.96 for ten across the pre-publication observation and the first two post-result observations, with a 5¢ spread. Using the fresh match midpoint and the confirmed NIP and NAVI results, the market-fed title estimate was 16.76% (9.31%–20.88%), giving +$0.72 centrally and −$0.03 at the low end. The conservative ceiling was 8¢ and ten were offered at 9¢. The ratings-only title simulation gave 17.18% (8.94%–22.24%). Five existing title YES contracts remain open. Actual map timing could not be independently verified and no order filled.


### December 6, 14:01 UTC · Spirit wins Mirage and forces Dust II

PGL published Spirit’s 13–2 win on Mirage. The veto model gives Spirit 42.88% to win Dust II and secure the fifth Pick’Em hit. The tournament simulation gives Spirit 45.46% (42.57%–47.72%). The paired Kalshi match quote after the recorder first saw the result put Spirit at 55.5%. MOUZ match YES was 45¢ for ten plus $0.18 fees ($4.68). The veto estimate sees +$1.03 net EV per ten and the ratings floor sees −$0.79. The market-fed MOUZ title estimate decreased to 9.94% (5.50%–12.45%). Ten title YES were available at 7¢ plus $0.05 fees ($0.75, 2¢ spread), giving +$0.24 at the center and −$0.20 at the floor. The conservative ceiling is 5¢. No new order filled.

### December 6, 15:11 UTC · Spirit qualifies

Spirit beat MOUZ 2–1 after closing Dust II 13–9. The frozen Pick’Em finishes Stage 3 with five hits. FURIA went 3–0, Astralis went 0–3, and Vitality, NAVI and Spirit qualified at 3–1 or 3–2. The five MOUZ champion YES contracts cost $0.4258 including fees. Elimination implies a $0 payout, pending Kalshi settlement. Spirit champion NO remains open. [PGL Stage 3 results](https://news.pglesports.com/api/groupStageEndpoint?stage=3)

### December 6, 15:18 UTC · Official playoff draw

The four quarterfinal pairings match the frozen Stage 3 projection. PGL numbers the slots in reverse order from the simulation. Mapping the published quarterfinal and semifinal numbers to the corresponding simulation slots restored the live forecast.

| UTC | Match |
| --- | --- |
| December 10, 09:00 | G2 vs Ninjas in Pyjamas |
| December 10, 12:00 | FUT vs Natus Vincere |
| December 11, 09:00 | Vitality vs 1win |
| December 11, 12:00 | FURIA vs Spirit |

The first day's winners meet in the first semifinal and the second day's winners meet in the second. PGL schedules semifinals for 09:00 and 12:00 UTC on December 12. The third-place match starts December 13 at 06:30 UTC and the best-of-five final starts at 10:00 UTC. The refreshed ten-thousand-run scenarios give title estimates of 23.30% for Vitality, 22.54% for FURIA, 16.28% for Spirit and 15.61% for NAVI. The futures scan found zero candidates among 32 listings. [PGL playoff fixtures](https://news.pglesports.com/api/playoffsEndpoint)

### December 6, 17:06 UTC · Settlement status going into playoffs

Kalshi returned no new signed receipts. Five settled positions have $8.4155 in realized profit after fees. The tournament has $49.73 available, with nine positions awaiting settlement. The three held playoff qualifier contracts still show active beyond their expected expiration of December 6 at 14:00 UTC. Their published latest expiration is December 20 at 14:00 UTC. The six held champion contracts show active with expected expiration December 14 at 03:00 UTC and latest expiration December 28 at 03:00 UTC.

Under ordinary settlement and with no further trades, the official bracket implies $3 of eventual Falcons NO payouts. The NAVI and Spirit champion NO positions together pay $2 if either wins, or $4 if another team wins. That gives projected ending cash of $54.73 or $56.73, with $56.09 at the refreshed production model's title probabilities. Keep the $49.73 available balance until signed receipts arrive. [Kalshi Falcons qualifier](https://external-api.kalshi.com/trade-api/v2/markets/KXCS2QUALIFIERS-26PGLSGPO-FAL) · [Kalshi Falcons champion](https://external-api.kalshi.com/trade-api/v2/markets/KXCS2-PGLSG26-FAL)

### December 6, 17:42 UTC · Falcons payouts confirmed

Kalshi finalized the seven affected contracts between 17:42:29 and 17:42:54 UTC. Falcons playoff NO paid $1 and champion NO paid $2, for $0.5116 profit after costs and fees. Aurora qualifier and title YES, BB Team qualifier and title YES, and MOUZ title YES paid $0. Those five cost $2.5426. All seven public settlements agreed with the signed receipts and Discord acknowledged four team updates.

The tournament ledger has $52.73 available with $16.00 paid out to date. Realized profit on settled positions is $6.3845 after exact fees. The remaining positions are two NAVI champion NO and two Spirit champion NO. [Kalshi Falcons qualifier](https://external-api.kalshi.com/trade-api/v2/markets/KXCS2QUALIFIERS-26PGLSGPO-FAL) · [Kalshi Falcons champion](https://external-api.kalshi.com/trade-api/v2/markets/KXCS2-PGLSG26-FAL)

At 19:51 UTC, reconciled the exact signed fill debit of $13.2026 to the $13.27 used for sizing. The ledger rounds each order's debit up to the next cent, leaving a $0.0674 difference across the tournament. Use the conservative ledger balance for new orders and exact signed debits for profit. The frozen post-draw model gives a 31.89% chance that NAVI or Spirit wins. The normalized midpoint in the 18:06 title benchmark gives 24.19%. Under those estimates, the remaining two positions have expected payouts of $3.36 and $3.52 respectively. Both depend on the same single-winner settlement. [Kalshi champion event](https://external-api.kalshi.com/trade-api/v2/events/KXCS2-PGLSG26)
