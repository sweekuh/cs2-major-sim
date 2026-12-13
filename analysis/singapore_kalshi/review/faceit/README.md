# Did FACEIT play predict Singapore Major results?

**The data give us no reason to change the forecast.** None of the 20 players on
NAVI, FURIA, 1win and G2 had a recorded public FACEIT match on December 6–12,
2026. Their accounts cannot tell us which maps they practiced privately.

[Player links, official map records and every comparison](results.md)

## What we could test

Of 201 maps in 105 completed series through the semifinals, 35 had sufficient
public history for all ten players. On 27 of those maps neither team showed
recent activity on that map. On the remaining eight, the side with recorded
activity won **one map and zero of four series**. All four opponents went on
to reach the semifinals. A wider sample gives **six wins in 25 maps**, with
20 of the 25 played against eventual semifinalists.

That concentration makes team strength a plausible explanation. Maps in a series
also share the same players and veto. The results do not establish that playing
FACEIT helped or hurt. Changing the window to eight days changes both who
qualifies and the strict record, which becomes four wins in 12 maps.

## Did teammates give away their opening maps?

Five of 52 best-of-three team appearances with complete histories had two or
more teammates in the same FACEIT lobby on the same map during the preceding
week. We counted each map once per team per series, regardless of how many
lobbies or players appeared. Two of seven such maps appeared among the first
two official maps. That equals the expectation from choosing two of seven
maps uniformly. BETBOOM's Ancient appeared in the test three times from one
lobby, so the seven observations are dependent.

A shared lobby establishes neither a joint queue nor who picked a map. This
test uses the opening pair because both maps are played even in a sweep.
A better prospective comparison would use each team's prior pick frequencies
and confirmed pick owners.

## Reproduce offline

From the repository root with Python 3.12 or newer, run

```sh
python -m analysis.singapore_kalshi.review.faceit.study
uv run --frozen python -m pytest -q tests/test_singapore_faceit.py
```

The first command prints [the saved report](results.md) using the standard
library. The tests compare the full output to the saved copy. No queries,
credentials, live state or trading settings are involved.

## Evidence and cutoffs

- [Players](players.csv) maps 123 of the 160 [PGL roster slots](../../rosters.json)
  to public profiles. On December 13, before the third-place match, we matched
  the team and handle on [FRAG WATCH](https://fragwatch.co/stats/) and checked
  the final four against [CSWatch](https://cswat.ch/). For 19 of those 20 the
  FACEIT ID, handle and last date agreed. For huNter- we used the CSWatch link
  to hNt- and its last match date alone. Empty source fields mean unavailable.
- [Games](games.csv) contains player appearances from November 16 through
  December 12 in the public ten-map summaries. A lobby can contain multiple
  maps. Dates are calendar labels, with the year inferred in reverse order from
  the snapshot. The oldest displayed date is retained even if it falls before
  the extract. A missing account or a list that ends on or after the window's
  first day cannot establish inactivity. A last game before the window can.
- [Official maps](maps.csv) lists played maps in order from PGL's group and
  playoff results. The date is the scheduled series start converted to UTC.
  The stage, date and team pair distinguish rematches. The [roster publication](https://news.pglesports.com/api/articles/1794219566606)
  supplies the five names for each team.
- The main test uses the seven preceding calendar dates. It excludes the day
  of play because the public profiles lack precise finish times. A team counts
  as active if any player appeared on the official map. The strict sample
  requires full coverage on both sides. The wider sample allows incomplete
  histories on the active side only. Both require one active side and a fully
  observed opponent with no appearance. Series records count a team once per
  series with a qualifying map.
- These are retrospective snapshots. Later games can push earlier games out
  of a player's last ten, so coverage can depend on what happened afterward.
  Public appearances can include organized matches. They do not measure time
  spent on private servers or establish training intent.

For the next Major, capture timestamped matches before vetoes, separate
organized matches from public queues, and compare 7-, 30- and 90-day windows
against team strength and map preferences on a later tournament. Keep entire
series together when measuring uncertainty.
