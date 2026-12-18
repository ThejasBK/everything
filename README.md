# IPL Win Probability Simulator

This project processes 2025–2026 Cricsheet IPL YAML matches, creates SQLite player statistics, and runs an RCB-vs-CSK Monte Carlo T20 simulation.

## Project files

- `implementation/data-prep.py`: processes match YAML files and rebuilds `data/processed/ipl_deliveries.csv` and `data/processed/ipl_player_stats.sqlite`.
- `implementation/win-prob-simulator.py`: core processing, aggregation, bowler-profile, and simulation functions.
- `implementation/match-simulator.py`: runs the configurable RCB-vs-CSK simulation.
- `data/ipl/`: source Cricsheet match YAML files.
- `data/processed/`: generated CSV, pickle, and SQLite files.

## Setup

From the project root:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
```

## Prepare the data

Run this once after cloning or when the source match files change:

```bash
python implementation/data-prep.py
```

## Run the simulation

The simulation reads the existing SQLite database and does not repeat data preparation:

```bash
python implementation/match-simulator.py
```

Generated simulation output:

- `data/processed/t20_simulation_summary.csv`
- `data/processed/t20_simulation_timeline.csv`

## Explore the database

Open the SQLite database:

```bash
sqlite3 data/processed/ipl_player_stats.sqlite
```

List tables:

```sql
.tables
```

Example query:

```sql
SELECT *
FROM player_phase_matchup
WHERE Batsman = 'V Kohli'
  AND bowler = 'K Rabada'
ORDER BY phase_number;
```

The `sqlite3` command-line program is optional. Python can query the database with `sqlite3` and `pandas`.

SELECT
    bowler,
    phase_number,
    phase,
    legal_balls,
    runs_conceded,
    wickets,
    dots,
    singles_conceded,
    twos_conceded,
    threes_conceded,
    fours_conceded,
    sixes_conceded,
    ROUND(economy, 2) AS economy
FROM bowler_phase_stats
WHERE bowler="B Kumar"
ORDER BY bowler, phase_number;