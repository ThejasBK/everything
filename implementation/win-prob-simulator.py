from pathlib import Path
import re
import sqlite3
import random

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

    output_directory = database_path.parent
    bowler_profiles = build_bowler_profiles(deliveries, output_directory)

    deliveries = deliveries.merge(
        bowler_profiles,
        on="bowler",
        how="left",
    )
    player_matchups = player_matchups.merge(
        bowler_profiles,
        on="bowler",
        how="left",
    )
    bowling_city_comparison = bowling_city_comparison.merge(
        bowler_profiles,
        on="bowler",
        how="left",
    )

    database_path.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(database_path) as database:
        database.execute("DROP TABLE IF EXISTS batting_bowler_phase")
        database.execute("DROP TABLE IF EXISTS bowling_batter_phase")
        deliveries.to_sql("deliveries", database, if_exists="replace", index=False)
        player_matchups.to_sql("player_phase_matchup", database, if_exists="replace", index=False)
        batting_city_comparison.to_sql("batsman_city_comparison", database, if_exists="replace", index=False)
        bowling_city_comparison.to_sql("bowler_city_comparison", database, if_exists="replace", index=False)
        bowler_profiles.to_sql("bowler_profiles", database, if_exists="replace", index=False)

    print(f"Created SQLite database: {database_path}")
    print("Tables: deliveries, player_phase_matchup, "
          "batsman_city_comparison, bowler_city_comparison, bowler_profiles")
    return database_path


def build_bowler_profiles(deliveries, output_directory):
    """Create a bowler profile table and CSV.

    Profiles are broadly classified as pace, seam/medium pace, off-spin,
    leg-spin, or left-arm orthodox spin. Players not confidently classified
    are marked unknown so the data is not presented as certain.
    """
    profiles = {
        "A Kamboj": ("right", "fast", "right_arm_fast"),
        "A Nortje": ("right", "fast", "right_arm_fast"),
        "A Zampa": ("right", "leg-spin", "right_arm_leg_spin"),
        "AD Russell": ("right", "pace", "right_arm_fast_medium"),
        "AF Milne": ("right", "fast", "right_arm_fast"),
        "AJ Hosein": ("left", "orthodox spin", "left_arm_orthodox"),
        "AK Markram": ("right", "off-spin", "right_arm_off_spin"),
        "AM Ghazanfar": ("right", "off-spin", "right_arm_off_spin"),
        "AR Patel": ("left", "orthodox spin", "left_arm_orthodox"),
        "Abdul Samad": ("right", "leg-spin", "right_arm_leg_spin"),
        "Akash Deep": ("right", "fast-medium", "right_arm_fast_medium"),
        "Akash Madhwal": ("right", "medium", "right_arm_fast_medium"),
        "Akash Singh": ("left", "fast-medium", "left_arm_fast_medium"),
        "Arjun Tendulkar": ("left", "fast-medium", "left_arm_fast_medium"),
        "Arshdeep Singh": ("left", "fast-medium", "left_arm_fast_medium"),
        "Ashok Sharma": ("right", "pace", "right_arm_fast_medium"),
        "Ashwani Kumar": ("left", "medium-fast", "left_arm_fast_medium"),
        "Auqib Nabi": ("right", "fast-medium", "right_arm_fast_medium"),
        "Avesh Khan": ("right", "fast", "right_arm_fast"),
        "Azmatullah Omarzai": ("right", "medium-fast", "right_arm_fast_medium"),
        "B Kumar": ("right", "fast-medium", "right_arm_fast_medium"),
        "B Muzarabani": ("right", "fast", "right_arm_fast"),
        "BJ Dwarshuis": ("left", "fast-medium", "left_arm_fast_medium"),
        "C Bosch": ("right", "fast-medium", "right_arm_fast_medium"),
        "C Green": ("right", "fast-medium", "right_arm_fast_medium"),
        "C Sakariya": ("left", "fast-medium", "left_arm_fast_medium"),
        "CV Varun": ("right", "mystery spin", "right_arm_leg_spin"),
        "D Ferreira": ("right", "off-spin", "right_arm_off_spin"),
        "DA Payne": ("left", "fast-medium", "left_arm_fast_medium"),
        "DJ Hooda": ("right", "off-spin", "right_arm_off_spin"),
        "DL Chahar": ("right", "medium", "right_arm_fast_medium"),
        "DS Rathi": ("left", "leg-spin", "left_arm_wrist_spin"),
        "E Malinga": ("right", "fast", "right_arm_fast"),
        "Fazalhaq Farooqi": ("left", "fast-medium", "left_arm_fast_medium"),
        "G Coetzee": ("right", "fast", "right_arm_fast"),
        "GF Linde": ("left", "orthodox spin", "left_arm_orthodox"),
        "GJ Maxwell": ("right", "off-spin", "right_arm_off_spin"),
        "HH Pandya": ("right", "medium-fast", "right_arm_fast_medium"),
        "HV Patel": ("right", "medium-fast", "right_arm_fast_medium"),
        "Harpreet Brar": ("left", "orthodox spin", "left_arm_orthodox"),
        "Harsh Dubey": ("left", "orthodox spin", "left_arm_orthodox"),
        "Harshit Rana": ("right", "fast", "right_arm_fast"),
        "I Sharma": ("right", "fast-medium", "right_arm_fast_medium"),
        "J Overton": ("right", "fast-medium", "right_arm_fast_medium"),
        "JA Duffy": ("right", "fast", "right_arm_fast"),
        "JC Archer": ("right", "fast", "right_arm_fast"),
        "JD Unadkat": ("left", "fast-medium", "left_arm_fast_medium"),
        "JJ Bumrah": ("right", "fast", "right_arm_fast"),
        "JO Holder": ("right", "fast-medium", "right_arm_fast_medium"),
        "JR Hazlewood": ("right", "fast-medium", "right_arm_fast_medium"),
        "K Kartikeya": ("left", "orthodox spin", "left_arm_orthodox"),
        "K Rabada": ("right", "fast", "right_arm_fast"),
        "KA Jamieson": ("right", "fast-medium", "right_arm_fast_medium"),
        "KH Pandya": ("left", "orthodox spin", "left_arm_orthodox"),
        "KK Ahmed": ("left", "fast-medium", "left_arm_fast_medium"),
        "KT Maphaka": ("left", "fast", "left_arm_fast"),
        "KV Sharma": ("left", "leg-spin", "left_arm_wrist_spin"),
        "Kuldeep Yadav": ("left", "wrist-spin", "left_arm_wrist_spin"),
        "L Ngidi": ("right", "fast", "right_arm_fast"),
        "LH Ferguson": ("right", "fast", "right_arm_fast"),
        "LS Livingstone": ("right", "leg-spin", "right_arm_leg_spin"),
        "M Jansen": ("left", "fast", "left_arm_fast"),
        "M Markande": ("right", "leg-spin", "right_arm_leg_spin"),
        "M Pathirana": ("right", "fast", "right_arm_fast"),
        "M Siddharth": ("left", "orthodox spin", "left_arm_orthodox"),
        "M Theekshana": ("right", "off-spin", "right_arm_off_spin"),
        "M Prasidh Krishna": ("right", "fast-medium", "right_arm_fast_medium"),
        "M Shahrukh Khan": ("right", "off-spin", "right_arm_off_spin"),
        "MA Starc": ("left", "fast", "left_arm_fast"),
        "MJ Henry": ("right", "fast-medium", "right_arm_fast_medium"),
        "MJ Santner": ("left", "orthodox spin", "left_arm_orthodox"),
        "MJ Suthar": ("left", "orthodox spin", "left_arm_orthodox"),
        "MM Ali": ("right", "off-spin", "right_arm_off_spin"),
        "MM Sharma": ("right", "medium", "right_arm_fast_medium"),
        "MP Stoinis": ("right", "medium-fast", "right_arm_fast_medium"),
        "MP Yadav": ("right", "medium", "right_arm_fast_medium"),
        "MW Short": ("right", "off-spin", "right_arm_off_spin"),
        "Mohammed Shami": ("right", "fast", "right_arm_fast"),
        "Mohammed Siraj": ("right", "fast", "right_arm_fast"),
        "Mohsin Khan": ("left", "fast-medium", "left_arm_fast_medium"),
        "Mujeeb Ur Rahman": ("right", "off-spin", "right_arm_off_spin"),
        "Mukesh Choudhary": ("left", "fast-medium", "left_arm_fast_medium"),
        "Mukesh Kumar": ("right", "medium-fast", "right_arm_fast_medium"),
        "Mustafizur Rahman": ("left", "fast-medium", "left_arm_fast_medium"),
        "N Burger": ("left", "fast-medium", "left_arm_fast_medium"),
        "N Thushara": ("right", "fast-medium", "right_arm_fast_medium"),
        "NT Ellis": ("right", "fast-medium", "right_arm_fast_medium"),
        "Navdeep Saini": ("right", "fast", "right_arm_fast"),
        "Noor Ahmad": ("left", "wrist-spin", "left_arm_wrist_spin"),
        "PVD Chameera": ("right", "fast", "right_arm_fast"),
        "PJ Cummins": ("right", "fast", "right_arm_fast"),
        "R Ashwin": ("right", "off-spin", "right_arm_off_spin"),
        "R Sai Kishore": ("left", "orthodox spin", "left_arm_orthodox"),
        "R Shepherd": ("right", "fast-medium", "right_arm_fast_medium"),
        "RD Chahar": ("right", "leg-spin", "right_arm_leg_spin"),
        "RJ Gleeson": ("right", "fast", "right_arm_fast"),
        "RJW Topley": ("left", "fast-medium", "left_arm_fast_medium"),
        "Ramandeep Singh": ("right", "medium", "right_arm_fast_medium"),
        "Rashid Khan": ("right", "leg-spin", "right_arm_leg_spin"),
        "Rasikh Salam": ("right", "fast-medium", "right_arm_fast_medium"),
        "Ravi Bishnoi": ("right", "leg-spin", "right_arm_leg_spin"),
        "S Dube": ("left", "medium", "left_arm_fast_medium"),
        "SH Johnson": ("right", "fast", "right_arm_fast"),
        "SM Curran": ("left", "fast-medium", "left_arm_fast_medium"),
        "SN Thakur": ("right", "medium-fast", "right_arm_fast_medium"),
        "Sakib Hussain": ("left", "fast-medium", "left_arm_fast_medium"),
        "Sandeep Sharma": ("right", "medium", "right_arm_fast_medium"),
        "Shahbaz Ahmed": ("left", "orthodox spin", "left_arm_orthodox"),
        "Shivang Kumar": ("left", "orthodox spin", "left_arm_orthodox"),
        "Simarjeet Singh": ("right", "fast-medium", "right_arm_fast_medium"),
        "SP Narine": ("right", "off-spin", "right_arm_off_spin"),
        "T Natarajan": ("left", "fast-medium", "left_arm_fast_medium"),
        "TA Boult": ("left", "fast", "left_arm_fast"),
        "TU Deshpande": ("right", "fast", "right_arm_fast"),
        "Washington Sundar": ("right", "off-spin", "right_arm_off_spin"),
        "XC Bartlett": ("right", "fast-medium", "right_arm_fast_medium"),
        "YS Chahal": ("right", "leg-spin", "right_arm_leg_spin"),
        "Yash Dayal": ("left", "fast-medium", "left_arm_fast_medium"),
        "Yash Thakur": ("right", "fast-medium", "right_arm_fast_medium"),
        "Yudhvir Singh": ("right", "medium-fast", "right_arm_fast_medium"),
        "Zeeshan Ansari": ("right", "leg-spin", "right_arm_leg_spin"),
    }

    bowlers = sorted(deliveries["bowler"].dropna().astype(str).unique())
    rows = []
    for bowler in bowlers:
        arm, style, bowling_type = profiles.get(
            bowler, (None, None, None)
        )
        rows.append({
            "bowler": bowler,
            "bowling_arm": arm,
            "bowling_style": style,
            "bowling_type": bowling_type,
            "profile_status": "curated" if bowler in profiles else "unknown",
        })

    profiles_frame = pd.DataFrame(rows)
    output_directory.mkdir(parents=True, exist_ok=True)
    csv_path = output_directory / "bowler_profiles.csv"
    profiles_frame.to_csv(csv_path, index=False)
    return profiles_frame


def simulate_t20_match(
    database_path=None,
    team_a="Royal Challengers Bengaluru",
    team_b="Chennai Super Kings",
    toss_winner=None,
    simulations=1000,
    seed=42,
):
    """Run Monte Carlo T20 innings using aggregate SQLite player statistics.

    Each innings has 11 available batters and five bowlers, with four overs
    each. Outcome probabilities combine the batter's phase history, the
    bowler's phase history, and the batter-bowler matchup when available.
    """
    random.seed(seed)
    workspace_root = Path(__file__).resolve().parent.parent
    database_path = (
        Path(database_path)
        if database_path is not None
        else workspace_root / "data" / "processed" / "ipl_player_stats.sqlite"
    )

    with sqlite3.connect(database_path) as database:
        deliveries = pd.read_sql_query("SELECT * FROM deliveries", database)
        matchup_table = pd.read_sql_query("SELECT * FROM player_phase_matchup", database)

    for column in (
        "runs_scored_of_bat", "wides", "legbyes", "no ball",
        "byes", "penalty", "wicket", "bowler_wicket", "batter_dismissal",
    ):
        deliveries[column] = pd.to_numeric(deliveries[column], errors="coerce").fillna(0)

    def team_roster(team):
        team_deliveries = deliveries[deliveries["Batting team"] == team]
        counts = (
            team_deliveries.groupby("Batsman")["balls_faced"]
            .sum()
            .sort_values(ascending=False)
        )
        return counts.head(11).index.tolist()

    def team_bowlers(team):
        team_deliveries = deliveries[deliveries["Bowling team"] == team]
        counts = (
            team_deliveries.groupby("bowler")["bowler_balls"]
            .sum()
            .sort_values(ascending=False)
        )
        return counts.head(5).index.tolist()

    def phase_number(ball_number):
        return ((ball_number - 1) // 20) + 1

    def batter_phase_counts(batter, phase):
        subset = deliveries[
            (deliveries["Batsman"] == batter)
            & (deliveries["phase_number"] == phase)
        ]
        if subset.empty:
            subset = deliveries[deliveries["Batsman"] == batter]
        return subset

    def bowler_phase_counts(bowler, phase):
        subset = deliveries[
            (deliveries["bowler"] == bowler)
            & (deliveries["phase_number"] == phase)
        ]
        if subset.empty:
            subset = deliveries[deliveries["bowler"] == bowler]
        return subset

    def weighted_outcome(batter, bowler, phase):
        batter_rows = batter_phase_counts(batter, phase)
        bowler_rows = bowler_phase_counts(bowler, phase)

        matchup_rows = matchup_table[
            (matchup_table["Batsman"] == batter)
            & (matchup_table["bowler"] == bowler)
            & (matchup_table["phase_number"] == phase)
        ]

        outcome_weights = {}
        categories = {
            "dot": "is_dot",
            "1": "is_single",
            "2": "is_two",
            "3": "is_three",
            "4": "is_four",
            "6": "is_six",
            "wide": "is_wide",
            "no_ball": "is_no_ball",
            "legbye": "is_legbye",
            "bye": "is_bye",
        }

        for outcome, column in categories.items():
            batter_weight = float(batter_rows[column].sum()) if column in batter_rows else 0.0
            bowler_weight = float(bowler_rows[column].sum()) if column in bowler_rows else 0.0

            matchup_weight = 0.0
            if not matchup_rows.empty:
                batting_column = "dots" if outcome == "dot" else {
                    "1": "singles", "2": "twos", "3": "threes",
                    "4": "fours", "6": "sixes", "wide": "wides",
                    "no_ball": "no_balls", "legbye": "legbyes",
                    "bye": "byes",
                }.get(outcome)
                if batting_column and batting_column in matchup_rows:
                    matchup_weight = float(matchup_rows[batting_column].sum())

            outcome_weights[outcome] = (
                0.45 * batter_weight
                + 0.35 * bowler_weight
                + 0.20 * matchup_weight
            )

        # Add wicket probability from batter dismissals and bowler wickets.
        batter_legal_balls = max(float(batter_rows["balls_faced"].sum()), 1)
        batter_wickets = float(batter_rows["batter_dismissal"].sum())
        bowler_legal_balls = max(float(bowler_rows["bowler_balls"].sum()), 1)
        bowler_wickets = float(bowler_rows["bowler_wicket"].sum())

        matchup_wickets = 0.0
        matchup_balls = 0.0
        if not matchup_rows.empty:
            matchup_wickets = float(matchup_rows["wickets"].sum())
            matchup_balls = float(matchup_rows["balls_bowled"].sum())

        wicket_probability = (
            0.45 * (batter_wickets / batter_legal_balls)
            + 0.35 * (bowler_wickets / bowler_legal_balls)
            + 0.20 * (matchup_wickets / max(matchup_balls, 1))
        )

        other_mass = sum(outcome_weights.values())
        if other_mass <= 0:
            outcome_weights = {"dot": 700, "1": 140, "2": 55, "3": 5,
                               "4": 65, "6": 25, "wide": 6,
                               "no_ball": 2, "legbye": 1, "bye": 1}

        # Wicket probability is applied as a proportion of the remaining ball mass.
        scale = max(1.0 - wicket_probability, 0.02)
        outcome_weights = {key: value * scale for key, value in outcome_weights.items()}
        outcome_weights["wicket"] = max(wicket_probability, 0.01)

        total = sum(outcome_weights.values())
        outcome_weights = {key: value / total for key, value in outcome_weights.items()}
        return outcome_weights

    def choose(weights):
        return random.choices(list(weights), weights=list(weights.values()), k=1)[0]

    def simulate_innings(batting_team, bowling_team, target=None):
        batters = team_roster(batting_team)
        bowlers = team_bowlers(bowling_team)

        if len(batters) < 2 or len(bowlers) == 0:
            raise ValueError("Insufficient 2025–2026 delivery data for either team")

        striker_index = 0
        non_striker_index = 1
        next_batter_index = 2
        wickets = 0
        score = 0
        legal_balls = 0
        timeline = []

        bowler_overs = {bowler: 0 for bowler in bowlers}

        for over in range(20):
            eligible = [bowler for bowler in bowlers if bowler_overs[bowler] < 4]
            if not eligible:
                eligible = bowlers
            bowler = eligible[over % len(eligible)]
            bowler_overs[bowler] += 1

            for ball_in_over in range(1, 7):
                if wickets >= 10:
                    break
                if target is not None and score >= target:
                    break

                phase = ((legal_balls) // 20) + 1
                striker = batters[striker_index]
                bowler_name = bowler
                outcomes = weighted_outcome(striker, bowler_name, phase)

                # Redraw extras/outs until a legal-ball result is possible.
                outcome = choose(outcomes)
                while outcome in ("wide", "no_ball") and legal_balls >= 120:
                    outcome = choose(outcomes)

                if outcome == "wide":
                    score += 1
                    timeline.append({
                        "ball": legal_balls + 1, "phase": phase,
                        "batter": striker, "bowler": bowler_name,
                        "outcome": outcome, "runs": 1, "wickets": wickets,
                        "score": score,
                    })
                    continue

                if outcome == "no_ball":
                    score += 1
                    timeline.append({
                        "ball": legal_balls + 1, "phase": phase,
                        "batter": striker, "bowler": bowler_name,
                        "outcome": outcome, "runs": 1, "wickets": wickets,
                        "score": score,
                    })
                    continue

                legal_balls += 1

                if outcome == "wicket":
                    wickets += 1
                    runs = 0
                    if next_batter_index < len(batters):
                        striker_index = next_batter_index
                        next_batter_index += 1
                elif outcome in ("dot", "legbye", "bye"):
                    runs = 0
                else:
                    runs = int(outcome)
                    score += runs

                if outcome in ("1", "3"):
                    striker_index, non_striker_index = non_striker_index, striker_index

                timeline.append({
                    "ball": legal_balls, "phase": phase,
                    "batter": striker, "bowler": bowler_name,
                    "outcome": outcome, "runs": runs, "wickets": wickets,
                    "score": score,
                })

                if target is not None and score >= target:
                    break

            if legal_balls >= 120:
                break

            # Rotate ends after every completed over.
            striker_index, non_striker_index = non_striker_index, striker_index

        return {
            "batting_team": batting_team,
            "bowling_team": bowling_team,
            "score": score,
            "wickets": wickets,
            "timeline": timeline,
        }

    toss_winner = toss_winner or team_a
    if toss_winner == team_a:
        batting_order = (team_a, team_b)
    else:
        batting_order = (team_b, team_a)

    summary_rows = []
    timeline_rows = []

    for simulation_number in range(1, simulations + 1):
        first = simulate_innings(batting_order[0], batting_order[1])
        target = first["score"] + 1
        second = simulate_innings(batting_order[1], batting_order[0], target=target)

        if second["score"] >= target:
            winner = batting_order[1]
        else:
            winner = batting_order[0]

        summary_rows.append({
            "simulation": simulation_number,
            "winner": winner,
            f"{batting_order[0]} score": first["score"],
            f"{batting_order[0]} wickets": first["wickets"],
            f"{batting_order[1]} score": second["score"],
            f"{batting_order[1]} wickets": second["wickets"],
        })

        for inning_number, inning in enumerate((first, second), start=1):
            for row in inning["timeline"]:
                timeline_rows.append({
                    "simulation": simulation_number,
                    "innings": inning_number,
                    "batting_team": inning["batting_team"],
                    "bowling_team": inning["bowling_team"],
                    **row,
                })

    summary = pd.DataFrame(summary_rows)
    timeline = pd.DataFrame(timeline_rows)

    output_directory = database_path.parent
    output_directory.mkdir(parents=True, exist_ok=True)
    summary.to_csv(output_directory / "t20_simulation_summary.csv", index=False)
    timeline.to_csv(output_directory / "t20_simulation_timeline.csv", index=False)

    win_counts = summary["winner"].value_counts()
    print("T20 Monte Carlo result:")
    for team in (team_a, team_b):
        wins = int(win_counts.get(team, 0))
        print(f"{team}: {wins}/{simulations} ({wins / simulations:.1%})")
    print(f"Saved summary: {output_directory / 't20_simulation_summary.csv'}")
    print(f"Saved timelines: {output_directory / 't20_simulation_timeline.csv'}")

    return summary, timeline


if __name__ == "__main__":
    process_ipl_deliveries(years=(2025, 2026))
    build_ipl_player_database()
