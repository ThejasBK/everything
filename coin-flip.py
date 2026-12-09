import numpy as np
from scipy.stats import binom

p_values = [0.5, 0.6, 0.7]
matches = 5
wins_needed = 3
experiments = 100

rng = np.random.default_rng(seed=42)


for p in p_values:
    match_results = rng.random((experiments, matches)) < p
    series_wins = match_results.sum(axis=1) >= wins_needed

    simulated = np.mean(series_wins) * 100
    exact = binom.sf(wins_needed - 1, matches, p) * 100

    print(
        f"p={p}: simulated={simulated:.3f}%  exact={exact:.3f}%  "
        f"diff={simulated - exact:+.3f}"
    )
