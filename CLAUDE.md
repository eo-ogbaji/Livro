# Sporty Picks: 30-Day Experiment

## Goal
A 30-day experiment (**30 Nov 2026 to 29 Dec 2026**): can deep research and compute land
big SportyBet accumulators more often than luck would? Every day, go all-out to land the
three slips below. Get the slips to the user, not reasons why they might fail.

## When the user says "today's picks"
Build these three slips. The user handles stakes and money; the job here is research with no
money bias. Slips are defined by odds only:

| Slip | Target total odds | Aim |
|---|---|---|
| 1. Million slip | ~1,000 | The biggest realistic accumulator |
| 2. 100k slip | ~100 | A strong mid-size accumulator |
| 3. Safe slip | ~1.5-3 | The highest hit chance on the board |

## Process
1. **Scan the whole day's board** on SportyBet (country `ng`) for **football, basketball and
   tennis**: 100+ games. Always pass the explicit date; trust SportyBet kickoff times.
2. **Filter out traps:**
   - Football: no cup ties, no goals markets on national-team games, no goals picks on decided
     second legs, "no draw" only if one side is 55%+ to win.
   - Basketball: check injury reports, back-to-backs and rest days.
   - Tennis: check withdrawals and retirements, recent injuries, surface form and fatigue from
     the previous round.
3. **Research every candidate leg:** lineups/injuries, last 5-10 form, motivation (table
   position, dead rubbers), fixture congestion, head-to-head, weather, and at least one
   independent preview. Confirm the date and kickoff time.
4. **Cross-check against the model** (sporty-analyst skill, `scripts/sporty_analyst.py`):
   - Drop legs where the model is 12+ points below the market.
   - Void the model's view when it disagrees on who the favourite is.
5. **Build each slip:**
   - Big slips: the fewest legs that reach the target, ranked by `ln(p)/ln(odds)` (legs
     ~1.45-2.10).
   - Safe slip: the strongest legs only.
   - Keep the slips different from each other where possible, and mix markets: 1X2, double
     chance, O/U, BTTS, handicaps, player/set markets.
6. **Re-check the weakest legs** just before posting, and strike any that fail.

## Output format
For each slip, give a table of legs: kickoff, match, sport, market, odds, estimated probability,
and a one-line reason. Below the table, show total odds and **estimated hit chance
on one line**. That last number is the experiment's measurement, so keep it to a single line
without caveats, hedging paragraphs or lectures. Give a booking code if one can be generated.

## Commands
The script is `scripts/sporty_analyst.py`: Python standard library only, nothing to install.
```bash
python3 scripts/sporty_analyst.py --grade ledger/slips.jsonl
python3 scripts/sporty_analyst.py --board --date YYYY-MM-DD --daily --save ledger/slips.jsonl
python3 scripts/sporty_analyst.py --board --date YYYY-MM-DD --daily --exclude "Team name"
```
- `--daily` scans football, basketball and tennis once, then builds the SAFE (~2), 100-ODDS and
  1,000-ODDS slips from separate games. `--sports football,tennis` narrows the scan.
- Football legs are cross-checked against the Poisson model (✓✓ = confirmed). Basketball and
  tennis legs are market-only (✓) until they get their own models, so research them harder.
- Tennis doubles, simulated/e-sports and football cup ties are dropped automatically.
- The run takes ~1-2 minutes on a quiet day, mostly SportyBet event calls. Busy Saturdays trip
  SportyBet's rate limit (bizCode 19411): the script paces itself and backs off, but a 1,000-game
  board then runs slower than the 40-minute background limit. Price the top leagues first.
- Prices are pre-match only (product 3). SportyBet also sends a live-feed copy of each market, which
  the script used to mix in (fixed 5 Dec).
- Model "conflict" (⚠) often means a newly promoted side (strengths come from the lower league), as
  with Hull and Frosinone on 5 Dec. Conflicted games stay off big slips.

## Scoreboard (this is what makes it an experiment)
- The ledger lives in the repo at **`ledger/slips.jsonl`** so it survives between sessions.
  Commit and push it after every `--save` and `--grade`.
- Before building a new day's picks, **grade the previous day's slips first** (`--grade`). Then
  update the running tally:
  - slips landed vs luck-expected (the sum of each slip's all-land chance), by type
  - legs hit vs expected, plus Brier score and log loss (lower is better)
  - return at a flat 1 unit per slip (no real money figures)
- Grading uses ESPN results. Football is broad; basketball covers NBA/WNBA/US college; tennis
  covers ATP/WTA. Anything else shows `??`: settle it by hand from a results site and say so.
  Tennis retirements and walkovers count as void.
- Settle games ESPN misses by hand: `--grade ledger/slips.jsonl --settle "Hungary vs Slovenia=76-88"`
  (football/basketball; the match text is any part of the ledger's match name). Use an official
  or major results source, and leave a leg ungraded rather than guess.
- On day 30, give the verdict: compute vs luck, based on the numbers.

## Lessons log (add one line per graded day; don't retune on fewer than ~100 legs)
- 30 Nov: 6/11 legs vs 6.5 expected. Both FIBA-window basketball favourites lost (Germany lost to
  Poland with both already qualified; Hungary lost to Slovenia). Avoid national-team basketball
  where the result no longer matters to either side. Minor leagues (Cyprus, Morocco) often have
  no findable result, so they can't be scored: prefer leagues with published results.

## Project context
Livro started as a live, in-play football intelligence platform (FastAPI + Next.js: momentum
engine, Bayesian/Poisson predictions, alerts, and a backtester scoring Brier/log loss/ROI). That
code is on branch `claude/football-betting-momentum-engine-lxL6i`. This experiment is pre-match
slips. Its Brier/log-loss scoring matches that backtester, so results stay comparable if the
two are combined later.

## Environment
- Cloud sessions: use the **Livro** environment. It allows `www.sportybet.com` (odds),
  `football-data.co.uk` and `www.football-data.co.uk` (model data; the site redirects to the
  bare domain) and `site.api.espn.com` (grading).
- If a research site is blocked, request that exact host rather than skipping the research.
