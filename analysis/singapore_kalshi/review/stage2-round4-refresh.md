# Singapore Stage 2, Round 4 forecast refresh

November 29, 2026. Six best-of-threes are drawn. PGL has confirmed 33 Stage 1 and 24 Stage 2 results. FUT and G2 have advanced. Imperial and Lynn Vision are out. The ranking refresh moves FlyQuest the most, up 5.3 percentage points against Eternal Fire. None of the six match books or 64 futures passed the conservative price check.

## Round 4 match prices

Probabilities and costs refer to the first team. The two rating columns use the same fitted 1,410-point spread. Kalshi is the average of the two fixture-matched listings’ ten-contract midpoints. Cost is the cheapest available ten-contract buy across the listings, including taker fees, in cents per contract. The match books were observed at 20:15 UTC.

| Nov 30 UTC | Series | Nov 19 ratings | Nov 29 ratings | Kalshi midpoint | All-in cost | Central edge after fees |
|---|---|---:|---:|---:|---:|---:|
| 06:00 | Liquid vs MIBR | 52.1% | 54.6% | 47.3¢ | 48.8¢ | +5.8¢ |
| 06:00 | 1win vs Nemiga | 44.1% | 46.2% | 39.5¢ | 41.7¢ | +4.5¢ |
| 08:30 | Astralis vs The MongolZ | 35.1% | 36.9% | 39.5¢ | 41.7¢ | -4.8¢ |
| 08:30 | FlyQuest vs Eternal Fire | 41.4% | 46.8% | 40.1¢ | 41.9¢ | +4.9¢ |
| 11:00 | Ninjas in Pyjamas vs Natus Vincere | 32.8% | 36.4% | 28.2¢ | 30.5¢ | +5.9¢ |
| 11:00 | 100 Thieves vs PARIVISION | 46.3% | 45.7% | 48.2¢ | 50.8¢ | -5.1¢ |

Ninjas in Pyjamas and Liquid had the largest point-estimate edges on executable prices. When rating spread, old rating snapshots and the historical model error were included, the lower estimated fair value fell below the all-in cost for each side of all six matches.

## Map-one scenarios

Neither PGL nor Bo3 had published a veto for these six fixtures. We refit opponent-adjusted team effects by map on 4,847 verified maps from the preceding 60 days, with a 30-day half-life. The latest included series ended at 19:36 UTC on November 29. There were 574 maps since the old cutoff and every completed Stage 2 series was represented. The API query returned 2,670 series including date-boundary overlap. We excluded 602 map records inside the window that failed checks for a completed, scored CS2 map with identified teams.

These are sensitivity ranges across the 21 possible pairs of remaining maps, using half the fitted map adjustment on the updated ratings. They are conditional on the first team winning or losing map one. They do not assign odds to any veto or incorporate a picker bonus.

| First team | Wins map one | Loses map one |
|---|---:|---:|
| Liquid | 75.6%–79.8% | 25.6%–30.3% |
| 1win | 65.8%–77.8% | 17.3%–27.8% |
| Astralis | 62.8%–67.0% | 15.2%–18.1% |
| FlyQuest | 67.0%–78.3% | 18.1%–28.4% |
| Ninjas in Pyjamas | 62.1%–68.2% | 14.7%–19.0% |
| 100 Thieves | 66.2%–79.7% | 17.5%–29.1% |

## Chances to reach Stage 3

The market-fed scenario uses the six live Kalshi pregame midpoints directly for their drawn matches. For later draws, it fits team strengths to those six prices and 11 archived Stage 2 match closes using a ridge penalty of 0.3 toward the November 29 ratings. The sensitivity run uses a penalty of 2.0. Each match contributed once, with listings aligned to the same team. The pregame archive supplied usable closes for 11 of the 24 completed series.

| Team | Nov 19 ratings | Nov 29 ratings | Market-fed |
|---|---:|---:|---:|
| Natus Vincere | 88.7% | 86.8% | 91.8% |
| The MongolZ | 86.0% | 84.9% | 83.4% |
| Nemiga | 80.7% | 79.5% | 83.7% |
| 1win | 71.5% | 74.3% | 69.3% |
| Astralis | 69.0% | 70.4% | 72.9% |
| Ninjas in Pyjamas | 66.0% | 69.4% | 67.4% |
| PARIVISION | 28.6% | 27.4% | 25.5% |
| Liquid | 25.6% | 26.6% | 21.1% |
| Eternal Fire | 25.6% | 22.4% | 25.8% |
| 100 Thieves | 21.9% | 20.6% | 21.3% |
| MIBR | 22.5% | 19.8% | 24.9% |
| FlyQuest | 14.1% | 17.9% | 12.7% |

## Title probabilities

| Team | Nov 19 ratings | Nov 29 ratings | Market-fed |
|---|---:|---:|---:|
| MOUZ | 18.5% | 18.1% | 15.7% |
| FURIA | 16.9% | 16.7% | 15.1% |
| Vitality | 12.4% | 11.9% | 10.0% |
| Spirit | 10.6% | 10.4% | 9.0% |
| BETBOOM | 9.7% | 10.2% | 8.6% |
| Aurora | 7.9% | 7.2% | 6.7% |
| Falcons | 5.9% | 5.2% | 4.7% |
| Natus Vincere | 4.9% | 4.7% | 9.9% |

## Checks and interpretation

We ran seven scenarios of 10,000 full tournaments with the same seed (20261124). They covered the saved and updated ratings, the two historical spread endpoints, a lineup sensitivity, and the two market fits. All simulations reproduced the official draws and allocated exactly eight advancing teams at each stage and one champion per tournament. The saved-ratings run matched the prior forecast for every team and outcome. At 50%, sampling error for a single 10,000-run estimate is about ±1 percentage point at 95%. Model uncertainty is larger.

PGL’s roster sheet matched the reviewed version. HLTV’s daily ranking carries a different five for Vitality, Legacy and 9z, and lists four players for Astralis. The lineup sensitivity reused November 19 team points for these four. It tests input dependence and does not estimate the value of any individual player.

For the 11 completed Stage 2 matches with retained pregame quotes, the market midpoints recorded Brier 0.141 and log loss 0.466. The frozen November 19 ratings recorded 0.173 and 0.536 on the same matches. Lower is better. This is a small subset. The November 29 ratings already include tournament results, so scoring them retrospectively on these games would leak information.

Futures were observed at 20:18 UTC. A candidate had to clear the worst case across the previously frozen scenarios and this refresh, including simulation intervals, fees, and a two-sided ten-contract spread of at most 5¢. The forecasts are research snapshots. No order was submitted by this run.

[HLTV daily ranking](https://www.hltv.org/valve-ranking/teams/2026/november/29) · [PGL fixtures](https://news.pglesports.com/api/groupStageEndpoint?stage=2) · [PGL rosters](https://news.pglesports.com/api/articles/1794219566606) · [Bo3 match and map feed](https://api.bo3.gg/api/v1/matches) · [Kalshi market data](https://docs.kalshi.com/getting_started/quick_start_market_data).
