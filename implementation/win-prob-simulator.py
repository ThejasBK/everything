from pathlib import Path
import re
import sqlite3

import pandas as pd
import yaml


def find_ipl_matches_by_year(years, data_directory="data/ipl"):
    """Find IPL matches in the given years and return match details.

    Args:
        years: One year or an iterable of years, for example 2025 or (2025, 2026).
        data_directory: Directory containing the IPL YAML match files.

    Returns:
        A list of dictionaries containing match_id, date, and teams.
    """
    if isinstance(years, (int, str)):
        years = {str(years)}
    else:
        years = {str(year) for year in years}

    matches = []
    for path in sorted(Path(data_directory).glob("*.yaml")):
        text = path.read_text(encoding="utf-8", errors="replace")

        dates_match = re.search(
            r"^  dates:\n((?:  - ['\"]?[^\n]+['\"]?\n)+)",
            text,
            re.MULTILINE,
        )
        if not dates_match:
            continue

        dates = re.findall(
            r"  - ['\"]?(\d{4}-\d{2}-\d{2})['\"]?",
            dates_match.group(1),
        )
        matching_dates = [date for date in dates if date[:4] in years]
        if not matching_dates:
            continue

        teams_match = re.search(
            r"^  teams:\n((?:  - ['\"]?[^\n]+['\"]?\n)+)",
            text,
            re.MULTILINE,
        )
        teams = []
        if teams_match:
            teams = [
                team.strip("'\" ")
                for team in re.findall(r"^  - (.+)$", teams_match.group(1), re.MULTILINE)
            ]

        matches.append({
            "match_id": path.stem,
            "dates": matching_dates,
            "teams": teams,
        })

    return matches


def process_ipl_deliveries(
    data_directory=None,
    output_directory=None,
    years=(2025, 2026),
    output_name="ipl_deliveries",
):
    """Process IPL match YAML files into one delivery-level dataframe.

    Args:
        data_directory: Match YAML directory. Defaults to ../data/ipl.
        output_directory: Destination directory. Defaults to ../data/processed.
        years: Year or iterable of years to include. Defaults to (2025, 2026).
        output_name: Base filename for CSV and pickle exports.

    Returns:
        A pandas DataFrame containing every delivery in the selected matches.
    """
    workspace_root = Path(__file__).resolve().parent.parent
    data_directory = (
        Path(data_directory)
        if data_directory is not None
        else workspace_root / "data" / "ipl"
    )
    output_directory = (
        Path(output_directory)
        if output_directory is not None
        else workspace_root / "data" / "processed"
    )

    if years is not None:
        if isinstance(years, (int, str)):
            selected_years = {str(years)}
        else:
            selected_years = {str(year) for year in years}
    else:
        selected_years = {"2025", "2026"}

    # Reject a caller-provided year outside the 2025–2026 dataset scope.
    selected_years = selected_years.intersection({"2025", "2026"})
    if not selected_years:
        return pd.DataFrame()

    rows = []
    for match_path in sorted(data_directory.glob("*.yaml")):
        with match_path.open("r", encoding="utf-8") as match_file:
            match = yaml.safe_load(match_file)

        info = match.get("info", {})
        dates = info.get("dates", [])
        date_of_game = str(dates[0]) if dates else None

        if selected_years is not None:
            if date_of_game is None or date_of_game[:4] not in selected_years:
                continue

        teams = info.get("teams", [])
        city = info.get("city")

        for innings_number, innings_entry in enumerate(match.get("innings", []), start=1):
            innings_name = next(iter(innings_entry))
            innings_data = innings_entry[innings_name]
            batting_team = innings_data.get("team")

            bowling_team = next(
                (team for team in teams if team != batting_team),
                None,
            )

            for row_index, delivery_entry in enumerate(
                innings_data.get("deliveries", []), start=1
            ):
                delivery_number = next(iter(delivery_entry))
                delivery = delivery_entry[delivery_number]

                actual_delivery = str(delivery.get("actual_delivery", delivery_number))
                ball_match = re.match(r"(\d+)\.(\d+)", actual_delivery)
                if ball_match:
                    over_number = int(ball_match.group(1))
                    ball_in_over = int(ball_match.group(2))
                    ball_number = (over_number * 6) + ball_in_over
                else:
                    ball_number = row_index

                runs = delivery.get("runs", {})
                wides = int(runs.get("wides", 0))
                legbyes = int(runs.get("legbyes", 0))
                no_ball = int(runs.get("noball", 0))
                byes = int(runs.get("byes", 0))
                penalty = int(runs.get("penalty", 0))

                wickets = delivery.get("wickets", [])
                if "wicket" in delivery:
                    wicket_data = delivery["wicket"]
                    wickets = wicket_data if isinstance(wicket_data, list) else [wicket_data]
                wicket = 1 if wickets else 0
                wicket_type = wickets[0].get("kind") if wickets else None

                rows.append({
                    "match_id": match_path.stem,
                    "Batting team": batting_team,
                    "Bowling team": bowling_team,
                    "Batsman": delivery.get("batsman"),
                    "non-striker": delivery.get("non_striker"),
                    "bowler": delivery.get("bowler"),
                    "ball number": ball_number,
                    "runs_scored_of_bat": int(runs.get("batsman", 0)),
                    "wides": wides,
                    "legbyes": legbyes,
                    "no ball": no_ball,
                    "byes": byes,
                    "penalty": penalty,
                    "other_runs_scored": byes + penalty,
                    "wicket": wicket,
                    "type of wicket": wicket_type,
                    "player_out": wickets[0].get("player_out") if wickets else None,
                    "innings number": innings_number,
                    "date of game": date_of_game,
                    "city": city,
                })

    data_frame = pd.DataFrame(rows)
    output_directory.mkdir(parents=True, exist_ok=True)

    csv_path = output_directory / f"{output_name}.csv"
    pickle_path = output_directory / f"{output_name}.pkl"
    data_frame.to_csv(csv_path, index=False)
    data_frame.to_pickle(pickle_path)

    print(f"Processed {len(data_frame)} deliveries from 2025–2026 IPL match files")
    print(f"Saved CSV: {csv_path}")
    print(f"Saved dataframe: {pickle_path}")
    return data_frame


def build_ipl_player_database(
    csv_path=None,
    database_path=None,
):
    """Build 20-ball phase and city-vs-overall batting/bowling tables."""
    workspace_root = Path(__file__).resolve().parent.parent
    csv_path = (
        Path(csv_path)
        if csv_path is not None
        else workspace_root / "data" / "processed" / "ipl_deliveries.csv"
    )
    database_path = (
        Path(database_path)
        if database_path is not None
        else workspace_root / "data" / "processed" / "ipl_player_stats.sqlite"
    )

    deliveries = pd.read_csv(csv_path)
    deliveries["ball number"] = pd.to_numeric(deliveries["ball number"], errors="coerce")
    for column in (
        "runs_scored_of_bat", "wides", "legbyes", "no ball",
        "byes", "penalty", "wicket",
    ):
        deliveries[column] = pd.to_numeric(deliveries[column], errors="coerce").fillna(0)

    deliveries = deliveries[
        deliveries["ball number"].between(1, 120)
        & deliveries["date of game"].astype(str).str.startswith(("2025-", "2026-"))
    ].copy()

    deliveries["ball number"] = deliveries["ball number"].astype(int)
    deliveries["phase_number"] = ((deliveries["ball number"] - 1) // 20) + 1
    deliveries["phase"] = deliveries["phase_number"].map(
        lambda number: f"{(number - 1) * 20 + 1}-{number * 20}"
    )

    deliveries["balls_faced"] = (deliveries["wides"] == 0).astype(int)
    deliveries["is_four"] = (deliveries["runs_scored_of_bat"] == 4).astype(int)
    deliveries["is_six"] = (deliveries["runs_scored_of_bat"] == 6).astype(int)
    deliveries["batter_dismissal"] = (
        (deliveries["wicket"] == 1)
        & (deliveries["player_out"].fillna("") == deliveries["Batsman"].fillna(""))
    ).astype(int)

    credited_wicket_types = {
        "bowled", "caught", "caught and bowled", "lbw", "stumped", "hit wicket"
    }
    deliveries["bowler_wicket"] = (
        deliveries["type of wicket"].fillna("").str.lower().isin(credited_wicket_types)
        & (deliveries["wicket"] == 1)
    ).astype(int)
    deliveries["bowler_balls"] = (
        (deliveries["wides"] == 0) & (deliveries["no ball"] == 0)
    ).astype(int)
    deliveries["bowler_runs_conceded"] = (
        deliveries["runs_scored_of_bat"]
        + deliveries["wides"]
        + deliveries["no ball"]
    )

    deliveries["is_single"] = (deliveries["runs_scored_of_bat"] == 1).astype(int)
    deliveries["is_two"] = (deliveries["runs_scored_of_bat"] == 2).astype(int)
    deliveries["is_three"] = (deliveries["runs_scored_of_bat"] == 3).astype(int)

    extra_run_columns = ["wides", "no ball", "legbyes", "byes", "penalty"]
    deliveries["has_extra"] = (
        deliveries[extra_run_columns].gt(0).any(axis=1)
    ).astype(int)
    deliveries["is_dot"] = (
        (deliveries["runs_scored_of_bat"] == 0)
        & (deliveries["has_extra"] == 0)
    ).astype(int)

    deliveries["extras_total"] = deliveries[extra_run_columns].sum(axis=1)
    deliveries["is_wide"] = (deliveries["wides"] > 0).astype(int)
    deliveries["is_no_ball"] = (deliveries["no ball"] > 0).astype(int)
    deliveries["is_legbye"] = (deliveries["legbyes"] > 0).astype(int)
    deliveries["is_bye"] = (deliveries["byes"] > 0).astype(int)
    deliveries["is_other_extra"] = (deliveries["penalty"] > 0).astype(int)

    # Combined batsman-bowler view for each 20-ball phase.
    player_matchups = (
        deliveries.dropna(subset=["Batsman", "bowler"])
        .groupby(["Batsman", "bowler", "phase_number", "phase"], as_index=False)
        .agg(
            balls_faced=("balls_faced", "sum"),
            balls_bowled=("bowler_balls", "sum"),
            batsman_runs=("runs_scored_of_bat", "sum"),
            runs_conceded=("bowler_runs_conceded", "sum"),
            wickets=("bowler_wicket", "sum"),
            batter_dismissals=("batter_dismissal", "sum"),
            dots=("is_dot", "sum"),
            singles=("is_single", "sum"),
            twos=("is_two", "sum"),
            threes=("is_three", "sum"),
            fours=("is_four", "sum"),
            sixes=("is_six", "sum"),
            wides=("is_wide", "sum"),
            no_balls=("is_no_ball", "sum"),
            legbyes=("is_legbye", "sum"),
            byes=("is_bye", "sum"),
            other_extras=("is_other_extra", "sum"),
            extra_runs=("extras_total", "sum"),
            wide_runs=("wides", "sum"),
            no_ball_runs=("no ball", "sum"),
            legbye_runs=("legbyes", "sum"),
            bye_runs=("byes", "sum"),
            other_extra_runs=("penalty", "sum"),
        )
    )
    player_matchups["strike_rate"] = (
        player_matchups["batsman_runs"]
        / player_matchups["balls_faced"].replace(0, pd.NA)
        * 100
    )
    player_matchups["economy"] = (
        player_matchups["runs_conceded"]
        / player_matchups["balls_bowled"].replace(0, pd.NA)
        * 6
    )
    player_matchups["bowling_average"] = (
        player_matchups["runs_conceded"]
        / player_matchups["wickets"].replace(0, pd.NA)
    )

    # Batting city-vs-overall career table (2025–2026 matches only).
    city_batting = (
        deliveries.dropna(subset=["city", "Batsman"])
        .groupby(["Batsman", "city"], as_index=False)
        .agg(
            city_balls=("balls_faced", "sum"),
            city_runs=("runs_scored_of_bat", "sum"),
            city_dismissals=("batter_dismissal", "sum"),
            city_fours=("is_four", "sum"),
            city_sixes=("is_six", "sum"),
        )
    )
    overall_batting = (
        deliveries.dropna(subset=["Batsman"])
        .groupby("Batsman", as_index=False)
        .agg(
            overall_balls=("balls_faced", "sum"),
            overall_runs=("runs_scored_of_bat", "sum"),
            overall_dismissals=("batter_dismissal", "sum"),
            overall_fours=("is_four", "sum"),
            overall_sixes=("is_six", "sum"),
        )
    )
    batting_city_comparison = city_batting.merge(overall_batting, on="Batsman", how="left")
    batting_city_comparison["city_strike_rate"] = batting_city_comparison["city_runs"] / batting_city_comparison["city_balls"].replace(0, pd.NA) * 100
    batting_city_comparison["overall_strike_rate"] = batting_city_comparison["overall_runs"] / batting_city_comparison["overall_balls"].replace(0, pd.NA) * 100
    batting_city_comparison["city_average"] = batting_city_comparison["city_runs"] / batting_city_comparison["city_dismissals"].replace(0, pd.NA)
    batting_city_comparison["overall_average"] = batting_city_comparison["overall_runs"] / batting_city_comparison["overall_dismissals"].replace(0, pd.NA)

    # Bowling city-vs-overall career table (2025–2026 matches only).
    city_bowling = (
        deliveries.dropna(subset=["city", "bowler"])
        .groupby(["bowler", "city"], as_index=False)
        .agg(
            city_balls=("bowler_balls", "sum"),
            city_runs_conceded=("bowler_runs_conceded", "sum"),
            city_wickets=("bowler_wicket", "sum"),
        )
    )
    overall_bowling = (
        deliveries.dropna(subset=["bowler"])
        .groupby("bowler", as_index=False)
        .agg(
            overall_balls=("bowler_balls", "sum"),
            overall_runs_conceded=("bowler_runs_conceded", "sum"),
            overall_wickets=("bowler_wicket", "sum"),
        )
    )
    bowling_city_comparison = city_bowling.merge(overall_bowling, on="bowler", how="left")
    bowling_city_comparison["city_economy"] = bowling_city_comparison["city_runs_conceded"] / bowling_city_comparison["city_balls"].replace(0, pd.NA) * 6
    bowling_city_comparison["overall_economy"] = bowling_city_comparison["overall_runs_conceded"] / bowling_city_comparison["overall_balls"].replace(0, pd.NA) * 6
    bowling_city_comparison["city_average"] = bowling_city_comparison["city_runs_conceded"] / bowling_city_comparison["city_wickets"].replace(0, pd.NA)
    bowling_city_comparison["overall_average"] = bowling_city_comparison["overall_runs_conceded"] / bowling_city_comparison["overall_wickets"].replace(0, pd.NA)

    database_path.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(database_path) as database:
        database.execute("DROP TABLE IF EXISTS batting_bowler_phase")
        database.execute("DROP TABLE IF EXISTS bowling_batter_phase")
        deliveries.to_sql("deliveries", database, if_exists="replace", index=False)
        player_matchups.to_sql("player_phase_matchup", database, if_exists="replace", index=False)
        batting_city_comparison.to_sql("batsman_city_comparison", database, if_exists="replace", index=False)
        bowling_city_comparison.to_sql("bowler_city_comparison", database, if_exists="replace", index=False)

    print(f"Created SQLite database: {database_path}")
    print("Tables: deliveries, player_phase_matchup, "
          "batsman_city_comparison, bowler_city_comparison")
    return database_path


if __name__ == "__main__":
    process_ipl_deliveries(years=(2025, 2026))
    build_ipl_player_database()
