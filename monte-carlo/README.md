# Monte Carlo Simulation — Learning Project

A hands-on project to learn Monte Carlo simulation by writing the code myself, building up from toy problems to the real goal:

> **Predict the winner of a T20 cricket match (IPL) by simulating it many times, using ball-by-ball outcome probabilities estimated from real data.**

All code lives in `monte-carlo/`. Requires Python 3, `numpy`, and `scipy` (for the exact-binomial comparison in `coin-flip.py`).

---

## Core idea

Monte Carlo = replace an analytic answer with many random experiments, then average.

- **Estimate** = fraction/mean over `N` simulated trials.
- **Standard error** shrinks like `1/√N` (100× more samples → 10× less noise).
- **Sanity check** whenever possible against a known exact answer.

---

## What has been done

### 1. Estimating π — `monte-carlo/unit-square.py`
- Sample `(x, y)` uniformly in a unit square centred on the origin; a point is inside the inscribed circle (r = 0.5) if `x² + y² ≤ 0.25`.
- `π ≈ 4 × (points inside / total points)`, fully vectorised with NumPy.
- Repeats the experiment 50 times for `N = 100`, `10,000`, `1,000,000` and prints the standard deviation and mean of the estimates.
- **Learned:** error falls ~`1/√N`, vectorisation vs. Python loops, why the estimator is unbiased.

### 2. Best-of-five series — `monte-carlo/coin-flip.py`
- Simulates a best-of-5 series for per-match win probability `p ∈ {0.5, 0.6, 0.7}` (first to 3 wins).
- Compares the simulated series-win % against the **exact** answer from the binomial distribution (`scipy.stats.binom.sf`).
- Uses a seeded generator (`default_rng(seed=42)`) for reproducibility.
- **Learned:** validating a simulation against a closed form, the effect of the number of experiments on the gap, seeding.

### 3. T20 innings / match simulator — `monte-carlo/innings-simulator.py`
- `simulate_innings(rng, options, probs, verbose, target)`: simulates one 20-over (120-ball) innings.
  - Ball outcomes: `0, 1, 2, 3, 4, 6` runs or `-1` (wicket), drawn from a probability vector.
  - All 120 deliveries are drawn up front in one `rng.choice(...)` call, then walked ball by ball.
  - Ends on 120 balls, 10 wickets, or (second innings) reaching `target`.
  - Optional verbose over-by-over scorecard.
- `decide_winner(a, b)`: returns `1` (A), `2` (B) or `0` (tie).
- `__main__`: simulates 100,000 matches (A bats first, B chases `A + 1`), reports win probabilities with standard errors `√(p(1−p)/N)`, plus tie rate.
- **Learned:** modelling a process as a sequence of random draws, chase logic (early stop changes innings details, not the winner), reporting uncertainty, and benchmarking batched draws vs. per-ball draws.

> **Caveat:** the ball-outcome probabilities are **made up**. Differences between teams (especially wicket probability) dominate the result, so current win probabilities are *not* realistic predictions. They only show the machinery works.

---

## What still needs to be done (path to the end goal)

### Step 1 — Get real data
- [ ] Download the **IPL (JSON)** archive from [Cricsheet](https://cricsheet.org/downloads/) (IPL only, downloaded by hand).
- [ ] Extract into its own empty directory (treat as untrusted data; pass its path as an argument rather than running scripts from inside it).
- [ ] Inspect one match file: `info` (teams, venue, toss, outcome), `innings → overs → deliveries`, and fields like `runs.batter`, `runs.extras`, `runs.total`, `extras`, `wickets`.

### Step 2 — Decide how to count outcomes
Real deliveries don't map cleanly to the simulator's 7 outcomes. Decide and document a rule for:
- [ ] Wides and no-balls (extra ball + runs; no-ball free hit)
- [ ] Byes / leg-byes
- [ ] Wicket **with** runs (e.g. run-outs)
- [ ] Rare totals (5, 7+) — bucket or drop
- [ ] Super overs — exclude from innings stats
- [ ] Rain-affected / shortened matches — exclude or handle separately

### Step 3 — Build outcome probabilities
- [ ] Parse all matches and count outcomes per ball.
- [ ] Compute league-wide probabilities (sanity check: average first-innings score ≈ 160–175, wicket rate plausible).
- [ ] Split by **innings phase**: powerplay (overs 1–6), middle (7–15), death (16–20).
- [ ] Optionally split by innings (1st vs. chasing).

### Step 4 — Make the simulator phase-aware
- [ ] Replace the single `probs` vector with per-phase vectors (switch on ball index).
- [ ] Count extras properly so an innings can exceed 120 legal-ball draws.
- [ ] Keep the loop version as a readable reference; optionally write a vectorised version (many innings at once) and check both agree statistically.

### Step 5 — State & matchup modelling (batters, bowlers, strike rotation)

Real cricket isn't i.i.d. ball draws: *who* is batting and *who* is bowling changes every ball's distribution. Example: Kohli takes a single off Cummins → Bumrah is now on strike, so the next ball must use Bumrah's batting profile, not Kohli's.

**5a. Track match state in the simulator**
- [ ] Batting order, which batters are out, who is on strike / at the non-striker's end.
- [ ] Current bowler (and bowling-over allocation, e.g. max 4 overs each).
- [ ] Strike rotation: odd runs or end of over swaps the batters.
- [ ] Wicket → next batter in the order comes in (handle run-outs, where the dismissed batter may be at either end).

**5b. Make each ball's probabilities depend on batter × bowler × phase**
- [ ] Build batter profiles and bowler profiles (outcome rates per phase) from the data.
- [ ] Combine them with the odds-ratio (log5-style) method: `P(outcome) ∝ batter_rate × bowler_rate / league_rate`, then normalise so probabilities sum to 1.
- [ ] Avoid raw head-to-head records (e.g. Kohli vs Cummins is only a handful of balls).

**5c. Handle small samples with shrinkage (empirical Bayes)**
- [ ] Blend a player's own rates with a prior, weighted by balls observed.
- [ ] Use a *role-appropriate* prior: tail-enders (positions 9–11) shrink toward a tail-ender average, not the league average — otherwise Bumrah gets Kohli-like wicket odds.
- [ ] Bowlers shrink toward a bowler-type prior (e.g. pace in the death overs).
- [ ] Also consider team-level profiles, venue, toss, batting first vs. chasing.

**5d. Adapt the simulator mechanics**
- [ ] The "draw all 120 balls up front" shortcut no longer works because each ball's distribution depends on state.
- [ ] Option: draw one uniform random number per ball and map it through that ball's state-specific cumulative distribution.
- [ ] Option: pre-draw all uniforms in one call, then look up outcomes inside the loop (keeps most of the speed).

**5e. Strategy (out of scope for now)**
- [ ] Batters can't *choose* to refuse a single to keep a tail-ender off strike; this behaviour is only captured implicitly in the data (tail-enders face fewer singles at the death). Explicit strategy is a possible later extension.

**Suggested build order (backtest after each stage, keep a layer only if it improves predictions):**
1. Phase-aware league-wide probabilities (Steps 3–4).
2. Strike rotation + wicket-replacement order with just two batter classes (top order vs. tail).
3. Individual batters with shrinkage.
4. Individual bowlers + odds-ratio combination.

### Step 6 — Validate against reality
- [ ] **Backtest:** hold out recent seasons, predict each match, compare with actual results (accuracy, Brier score / log loss, calibration plot).
- [ ] Check simulated score distributions against real ones (mean, spread, wickets).
- [ ] Compare against a naive baseline (e.g. 50/50, or toss/home-team rate).

### Step 7 — Produce predictions
- [ ] Input: two teams (and venue / who bats first) → output: win probability ± standard error.
- [ ] Optional: live in-match win probability from a current state (score, wickets, balls left, target).
- [ ] Optional: visualise score distributions and win probability over time.

---

## Notes / gotchas
- Fix a seed (`default_rng(seed=...)`) when debugging or comparing implementations; leave it unseeded for real runs.
- Always report the standard error; more simulations reduce *sampling* noise, not *model* error. Garbage-in probabilities give precisely-estimated garbage.
- A chase ends when B reaches A's score + 1; stopping early doesn't change who wins.
