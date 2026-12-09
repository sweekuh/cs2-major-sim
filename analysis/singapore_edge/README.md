# Singapore Major: do we have an edge? (December 5)

**Bottom line.** We did not beat the close, and the map model did not beat the closing price, so
there is no measured edge to bet on. The paper profit came from results, not from prices. Step 3
(comparing a model with today's markets) was not run, as the gate below required.

## 1. Closing line value of the 26 paper entries (`clv.py`, `clv.json`)

Cents per contract, before fees, from the side bought. Intervals are 95% and resample whole
matches, because entries exposed to the same match move together.

| Group | Entries | vs Polymarket, same minute | vs Polymarket close | Profit (settled) |
|---|---|---|---|---|
| Kalshi qualify, all | 15 | −1.2 [−7.4, +4.1] | −3.1 [−11.3, +4.7] (11 entries) | +14.3 [+1.3, +30.5] |
| During the team's live match | 5 | −4.2 [−16.2, +9.7] | 1 entry | +24.1 [+8.2, +47.2] |
| Before the match | 10 | +0.4 [−6.4, +4.5] | −0.5 [−6.9, +6.8] | +9.4 [−5.2, +30.4] |
| Polymarket reference | 3 | −11.0 [−30.5, −0.5] | −10.0 [−26.5, −0.5] | +36.5 |

- After Kalshi fees, all 15 qualify entries come to −2.5¢ (same minute) and −4.5¢ (close).
- **In-play entries were not better priced than the control.** The in-play hypothesis gets no support from prices.
- **Reference price:** Polymarket's 1-minute CLOB price history. Kalshi books were too wide to give a usable mid; around the Nemiga entry the book showed an 11-13¢ bid against an 85-99¢ ask.
- **Close:** the last Polymarket price before the team's next match starts (the earlier of the schedule and the watcher's live detection). The original prompt asked for the next match that can *settle* the market. I used the next match instead, because a later deciding match puts intermediate results inside the measurement and inflates its variance.
- **In-play closes are missing:** 4 of the 5 in-play entries were made during the team's deciding match, so there is no next match to close against.
- **Excluded:** the 8 Kalshi map-score entries. They have no Polymarket twin, and 4 were the November 25 pricing-bug fills at about 1¢.
- **[UNCLEAR]** whether Polymarket's history is last trade or midpoint. Thin markets can lag their book: the NIP 3-2 NO fill at 0.68 against a 0.375 history price is mostly that.

## 2. Gate: a map model against the closing price (`mapmodel.py`, `validate.py`, `validation.json`)

The design was fixed before any result was computed:

| Setting | Value |
|---|---|
| Model | Weighted Bradley-Terry on bo3.gg map winners: overall strength plus a pooled per-map deviation |
| History | 30-day half-life, 60-day window (the same as the repo's recent-map challenger) |
| Pooling | Team ridge 1; map ridge 2 (deviation prior SD 0.5 logits) |
| Vetoes | Each team bans its worst maps and picks its best, in the Major order |
| Refit | Before every match, on maps whose match had already ended |
| Gate | Lower mean log loss than the close over all test matches |

| Test set | Matches | Close | Map model (veto) | Same, no veto | Coin | Favorite won (close / model) |
|---|---|---|---|---|---|---|
| IEM Cologne 2026, Stages 1-2 | 65 | 0.566 | 0.669 | 0.667 | 0.693 | 70.8% / 53.8% |
| Singapore 2026, Stages 1-2 | 66 | 0.653 | 0.709 | 0.708 | 0.693 | 65.2% / 54.5% |
| All | 131 | **0.610** | **0.689** | 0.687 | 0.693 | 67.9% / 54.2% |

- **Failed.** The model is worse by 0.079 per match (95% [+0.015, +0.143]), close to a coin flip.
- **It adds nothing to the market price either:** the best blend of model and close puts −0.03 weight on the model (95% [−0.50, +0.43]).
- **Likely cause [INFERRED]:** results-only ratings across all tiers rank teams across regions badly. The model gave HEROIC 0.53 against Chinggis Warriors, where the close was 0.815.
- **No refit:** tuning on these 131 matches would fit the test set.
- **Not tested:** Austin and Budapest, which have no saved price history.
- **Plumbing checked:** every test team mapped to the right bo3.gg team, and none lacked history (median 27 maps).

## 3. Not run

The gate failed, so no current-market comparison, team-news check, or pre-registered forecasts.

## Decisions (UTC)

1. **Stage 3 Round 5 (Dec 6, from 06:00): no paper entries.** There's no measured edge and no model that beats the price.
2. **Playoff Pick'Em (locks before the first quarterfinal, Dec 10 09:00 [INFERRED]):** build the ballot from market prices with `engine/playoff_fit.py` and `engine/playoff_optimizer.py`, once Round 5 sets the bracket (about 13:30 Dec 6).
3. **Playoff and champion markets (Dec 10-13): no entries.** Re-test only with a model that first beats the close on an event it has never seen.

## Reproduce

```
PYTHONPATH=. uv run --frozen python -m analysis.singapore_edge.clv       # prices from Polymarket and Kalshi
PYTHONPATH=. uv run --frozen python -m analysis.singapore_edge.validate  # bo3.gg matches cached in data/
```
