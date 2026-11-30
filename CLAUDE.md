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

## Scoreboard (this is what makes it an experiment)
- Save every slip to the ledger (`--save`).
- Before building a new day's picks, **grade the previous day's slips first** (`--grade`). Then
  update the running tally:
  - slips landed, by type
  - legs hit vs expected
  - return at a flat 1 unit per slip (no real money figures)
- On day 30, give the verdict: compute vs luck, based on the numbers.

## Environment needs
- Network access to `www.sportybet.com` (odds), `www.football-data.co.uk` (model data) and
  ESPN (grading).
- Basketball and tennis support in the script: it currently pulls football only
  (`sr:sport:1`). Basketball is `sr:sport:2`, tennis is `sr:sport:5`.
