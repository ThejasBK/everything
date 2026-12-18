from pathlib import Path
import random
import sqlite3

import pandas as pd


PROJECT_ROOT = Path(__file__).resolve().parent.parent
DATABASE_PATH = PROJECT_ROOT / "data" / "processed" / "ipl_player_stats.sqlite"
OUTPUT_DIRECTORY = DATABASE_PATH.parent


def simulate_t20_match(database_path=None, team_a="Royal Challengers Bengaluru",
                       team_b="Chennai Super Kings", toss_winner=None,
                       simulations=1000, seed=42):
    random.seed(seed)
    database_path = Path(database_path) if database_path else DATABASE_PATH

    with sqlite3.connect(database_path) as database:
        deliveries = pd.read_sql_query("SELECT * FROM deliveries", database)
        matchups = pd.read_sql_query("SELECT * FROM player_phase_matchup", database)

    for column in ("runs_scored_of_bat", "wides", "legbyes", "no ball", "byes",
                   "penalty", "wicket", "bowler_wicket", "batter_dismissal"):
        deliveries[column] = pd.to_numeric(deliveries[column], errors="coerce").fillna(0)

    def team_roster(team):
        team_rows = deliveries[deliveries["Batting team"] == team]
        return team_rows.groupby("Batsman")["balls_faced"].sum().sort_values(ascending=False).head(11).index.tolist()

    def team_bowlers(team):
        team_rows = deliveries[deliveries["Bowling team"] == team]
        return team_rows.groupby("bowler")["bowler_balls"].sum().sort_values(ascending=False).head(5).index.tolist()

    def phase_rows(frame, player_column, player, phase):
        subset = frame[(frame[player_column] == player) & (frame["phase_number"] == phase)]
        return subset if not subset.empty else frame[frame[player_column] == player]

    def weighted_outcome(batter, bowler, phase):
        batter_rows = phase_rows(deliveries, "Batsman", batter, phase)
        bowler_rows = phase_rows(deliveries, "bowler", bowler, phase)
        matchup_rows = deliveries[
            (deliveries["Batsman"] == batter)
            & (deliveries["bowler"] == bowler)
            & (deliveries["phase_number"] == phase)
        ]
        if matchup_rows.empty:
            matchup_rows = deliveries[
                (deliveries["Batsman"] == batter)
                & (deliveries["bowler"] == bowler)
            ]

        run_values = sorted(
            int(value)
            for value in pd.concat([
                batter_rows["runs_scored_of_bat"],
                bowler_rows["runs_scored_of_bat"],
                matchup_rows["runs_scored_of_bat"],
            ]).dropna().unique()
        )
        run_categories = {
            str(value): (lambda frame, value=value: frame["runs_scored_of_bat"].eq(value))
            for value in run_values
        }

        def distribution(frame, categories):
            legal_sample = frame[frame["wides"] == 0]
            counts = {name: float(test(legal_sample).sum()) for name, test in categories.items()}
            total = sum(counts.values())
            if total == 0:
                return None
            return {name: count / total for name, count in counts.items()}

        source_distributions = [
            (distribution(batter_rows, run_categories), 0.45),
            (distribution(bowler_rows, run_categories), 0.35),
            (distribution(matchup_rows, run_categories), 0.20),
        ]
        run_probabilities = {name: 0.0 for name in run_categories}
        effective_weight = 0.0
        for source, weight in source_distributions:
            if source is not None:
                effective_weight += weight
                for name, probability in source.items():
                    run_probabilities[name] += weight * probability
        if effective_weight == 0:
            run_probabilities = {"0": 0.70, "1": 0.14, "2": 0.055,
                                 "3": 0.005, "4": 0.065, "6": 0.035}
        else:
            run_probabilities = {
                name: probability / effective_weight
                for name, probability in run_probabilities.items()
            }

        def extra_category(frame):
            category = pd.Series("none", index=frame.index, dtype="object")
            for name, column in (
                ("other", "penalty"), ("bye", "byes"), ("legbye", "legbyes"),
                ("no_ball", "no ball"), ("wide", "wides"),
            ):
                category = category.mask((category == "none") & frame[column].gt(0), name)
            return category

        extra_category_names = ("none", "wide", "no_ball", "legbye", "bye", "other")
        extra_probabilities = {name: 0.0 for name in extra_category_names}
        extra_effective_weight = 0.0
        for frame, weight in ((batter_rows, 0.45), (bowler_rows, 0.35), (matchup_rows, 0.20)):
            if frame.empty:
                continue
            counts = extra_category(frame).value_counts()
            total = int(counts.sum())
            if total:
                extra_effective_weight += weight
                for name in extra_category_names:
                    extra_probabilities[name] += weight * float(counts.get(name, 0)) / total
        if extra_effective_weight:
            extra_probabilities = {
                name: probability / extra_effective_weight
                for name, probability in extra_probabilities.items()
            }
        else:
            extra_probabilities = {"none": 0.96, "wide": 0.025, "no_ball": 0.01,
                                   "legbye": 0.003, "bye": 0.002, "other": 0.0}

        def dismissal_rates(frame, exposure_column):
            balls = max(float(frame[exposure_column].sum()), 1.0)
            credited_wickets = float(frame["bowler_wicket"].sum())
            run_outs = float(frame["is_run_out"].sum())
            return credited_wickets / balls, run_outs / balls

        rates = [
            (*dismissal_rates(batter_rows, "balls_faced"), 0.45),
            (*dismissal_rates(bowler_rows, "bowler_balls"), 0.35),
            (*dismissal_rates(matchup_rows, "bowler_balls"), 0.20),
        ]
        total_weight = sum(weight for _, _, weight in rates)
        wicket_probability = sum(rate * weight for rate, _, weight in rates) / total_weight
        runout_probability = sum(rate * weight for _, rate, weight in rates) / total_weight
        wicket_probability = min(max(wicket_probability, 0.0), 0.95)
        runout_probability = min(runout_probability, wicket_probability)
        bowler_wicket_probability = wicket_probability - runout_probability
        run_prob_total = sum(run_probabilities.values())
        run_probabilities = {key: value / run_prob_total for key, value in run_probabilities.items()}
        extra_prob_total = sum(extra_probabilities.values())
        extra_probabilities = {key: value / extra_prob_total for key, value in extra_probabilities.items()}

        return (
            run_probabilities,
            extra_probabilities,
            bowler_wicket_probability,
            runout_probability,
        )

    def choose(weights):
        return random.choices(list(weights), weights=list(weights.values()), k=1)[0]

    def simulate_innings(batting_team, bowling_team, target=None):
        batters = team_roster(batting_team)
        bowlers = team_bowlers(bowling_team)
        if len(batters) < 2 or not bowlers:
            raise ValueError("Insufficient delivery data for one of the teams")

        striker, non_striker = 0, 1
        next_batter = 2
        wickets = score = legal_balls = 0
        timeline = []
        bowler_overs = {bowler: 0 for bowler in bowlers}

        for over in range(20):
            eligible = [bowler for bowler in bowlers if bowler_overs[bowler] < 4] or bowlers
            bowler = eligible[over % len(eligible)]
            bowler_overs[bowler] += 1

            legal_in_over = 0
            while legal_in_over < 6:
                if wickets >= 10 or legal_balls >= 120 or (target is not None and score >= target):
                    break

                phase = (legal_balls // 20) + 1
                batter_name = batters[striker]
                run_probabilities, extra_probabilities, bowler_wicket_probability, runout_probability = (
                    weighted_outcome(batter_name, bowler, phase)
                )
                runs_off_bat = int(choose(run_probabilities))
                extra_type = choose(extra_probabilities)
                extra_runs = 1 if extra_type != "none" else 0
                legal_delivery = extra_type not in ("wide", "no_ball")
                if legal_delivery:
                    legal_balls += 1
                    legal_in_over += 1

                score += runs_off_bat + extra_runs

                wicket_fell = False
                wicket_kind = None
                wicket_probability = runout_probability
                if legal_delivery:
                    wicket_probability += bowler_wicket_probability
                if random.random() < wicket_probability:
                    wicket_fell = True
                    if random.random() < runout_probability / max(wicket_probability, 1e-12):
                        wicket_kind = "run out"
                    else:
                        wicket_kind = "bowler-credited"

                if wicket_fell:
                    # A run-out may dismiss either batter; other modelled wickets
                    # dismiss the striker. Replace the dismissed end immediately.
                    dismissed_index = random.choice((striker, non_striker)) if wicket_kind == "run out" else striker
                    wickets += 1
                    if next_batter < len(batters):
                        if dismissed_index == striker:
                            striker = next_batter
                        else:
                            non_striker = next_batter
                        next_batter += 1

                if runs_off_bat % 2 == 1 or (extra_type in ("bye", "legbye") and extra_runs % 2 == 1):
                    striker, non_striker = non_striker, striker

                timeline.append({
                    "ball": legal_balls if legal_delivery else legal_balls + 1,
                    "phase": phase,
                    "batter": batter_name,
                    "bowler": bowler,
                    "outcome": extra_type if extra_type != "none" else str(runs_off_bat),
                    "runs_off_bat": runs_off_bat,
                    "extra_type": extra_type,
                    "extra_runs": extra_runs,
                    "wicket_type": wicket_kind,
                    "runs": runs_off_bat + extra_runs,
                    "wickets": wickets,
                    "score": score,
                })

            if legal_balls >= 120:
                break
            striker, non_striker = non_striker, striker

        return {"batting_team": batting_team, "bowling_team": bowling_team,
                "score": score, "wickets": wickets, "timeline": timeline}

    batting_order = (team_a, team_b) if (toss_winner or team_a) == team_a else (team_b, team_a)
    summary_rows = []
    timeline_rows = []

    for simulation_number in range(1, simulations + 1):
        first = simulate_innings(batting_order[0], batting_order[1])
        target = first["score"] + 1
        second = simulate_innings(batting_order[1], batting_order[0], target)
        winner = batting_order[1] if second["score"] >= target else batting_order[0]

        summary_rows.append({
            "simulation": simulation_number,
            "winner": winner,
            f"{batting_order[0]} score": first["score"],
            f"{batting_order[0]} wickets": first["wickets"],
            f"{batting_order[1]} score": second["score"],
            f"{batting_order[1]} wickets": second["wickets"],
        })
        for innings_number, inning in enumerate((first, second), start=1):
            timeline_rows.extend({"simulation": simulation_number, "innings": innings_number,
                                  "batting_team": inning["batting_team"],
                                  "bowling_team": inning["bowling_team"], **row}
                                 for row in inning["timeline"])

    summary = pd.DataFrame(summary_rows)
    timeline = pd.DataFrame(timeline_rows)
    OUTPUT_DIRECTORY.mkdir(parents=True, exist_ok=True)
    summary.to_csv(OUTPUT_DIRECTORY / "t20_simulation_summary.csv", index=False)
    timeline.to_csv(OUTPUT_DIRECTORY / "t20_simulation_timeline.csv", index=False)

    counts = summary["winner"].value_counts()
    for team in (team_a, team_b):
        wins = int(counts.get(team, 0))
        print(f"{team}: {wins}/{simulations} ({wins / simulations:.1%})")
    return summary, timeline


if __name__ == "__main__":
    simulate_t20_match()
