"""Run RCB vs CSK Monte Carlo simulations from the prepared SQLite database."""

import importlib.util
from pathlib import Path


SCRIPT_DIRECTORY = Path(__file__).resolve().parent
SIMULATOR_PATH = SCRIPT_DIRECTORY / "win-prob-simulator.py"

spec = importlib.util.spec_from_file_location("win_prob_simulator", SIMULATOR_PATH)
win_prob_simulator = importlib.util.module_from_spec(spec)
spec.loader.exec_module(win_prob_simulator)


if __name__ == "__main__":
    win_prob_simulator.simulate_t20_match(
        team_a="Royal Challengers Bengaluru",
        team_b="Chennai Super Kings",
        toss_winner="Royal Challengers Bengaluru",
        simulations=1000,
        seed=42,
    )
