"""Prepare the IPL delivery CSV and SQLite analysis tables."""

import importlib.util
from pathlib import Path


SCRIPT_DIRECTORY = Path(__file__).resolve().parent
SIMULATOR_PATH = SCRIPT_DIRECTORY / "win-prob-simulator.py"

spec = importlib.util.spec_from_file_location("win_prob_simulator", SIMULATOR_PATH)
win_prob_simulator = importlib.util.module_from_spec(spec)
spec.loader.exec_module(win_prob_simulator)


if __name__ == "__main__":
    win_prob_simulator.process_ipl_deliveries(years=(2025, 2026))
    win_prob_simulator.build_ipl_player_database()
