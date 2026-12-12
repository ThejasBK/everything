import sqlite3
import pandas as pd

with sqlite3.connect("data/processed/ipl_player_stats.sqlite") as db:
    kohli_vs_bumrah = pd.read_sql_query(
        """
        SELECT *
        FROM player_phase_matchup
        WHERE Batsman = 'V Kohli'
          AND bowler = 'JJ Bumrah'
        ORDER BY phase_number
        """,
        db,
    )

print(kohli_vs_bumrah)