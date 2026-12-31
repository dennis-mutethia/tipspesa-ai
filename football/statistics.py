
import math


class FootballStatistics:

    @staticmethod
    def poisson_probability(goals, expected_goals):
        if expected_goals < 0:
            return 0.0

        return (
            math.exp(-expected_goals)
            * (expected_goals ** goals)
            / math.factorial(goals)
        )

    @staticmethod
    def goal_distribution(expected_goals, max_goals=10):
        probabilities = []

        for goals in range(max_goals + 1):
            probabilities.append(
                FootballStatistics.poisson_probability(
                    goals,
                    expected_goals
                )
            )

        total = sum(probabilities)

        if total > 0:
            probabilities = [
                probability / total
                for probability in probabilities
            ]

        return probabilities

    @staticmethod
    def calculate_expected_goals(
        home_form,
        away_form
    ):
        """
        Calculates basic expected goals using recent overall
        and venue-specific scoring/conceding averages.

        This is a baseline model, not yet adjusted for league strength.
        """

        home_overall = home_form.get("overall") or {}
        home_venue = home_form.get("at_home") or {}

        away_overall = away_form.get("overall") or {}
        away_venue = away_form.get("away") or {}

        def average(values):
            valid = [
                float(value)
                for value in values
                if value is not None and float(value) > 0
            ]

            return sum(valid) / len(valid) if valid else None

        home_attack = average([
            home_overall.get("average_goals_scored"),
            home_venue.get("average_goals_scored")
        ])

        away_defence = average([
            away_overall.get("average_goals_conceded"),
            away_venue.get("average_goals_conceded")
        ])

        away_attack = average([
            away_overall.get("average_goals_scored"),
            away_venue.get("average_goals_scored")
        ])

        home_defence = average([
            home_overall.get("average_goals_conceded"),
            home_venue.get("average_goals_conceded")
        ])

        if home_attack is None or away_defence is None:
            expected_home = None
        else:
            expected_home = (
                home_attack + away_defence
            ) / 2

        if away_attack is None or home_defence is None:
            expected_away = None
        else:
            expected_away = (
                away_attack + home_defence
            ) / 2

        return expected_home, expected_away

    @staticmethod
    def analyse(home_form, away_form):
        expected_home, expected_away = (
            FootballStatistics.calculate_expected_goals(
                home_form,
                away_form
            )
        )

        if expected_home is None or expected_away is None:
            return {
                "available": False,
                "reason": (
                    "Insufficient historical scoring data "
                    "to estimate expected goals."
                )
            }

        home_distribution = (
            FootballStatistics.goal_distribution(expected_home)
        )

        away_distribution = (
            FootballStatistics.goal_distribution(expected_away)
        )

        home_win = 0.0
        draw = 0.0
        away_win = 0.0

        over_15 = 0.0
        over_25 = 0.0
        btts = 0.0

        for home_goals, home_probability in enumerate(
            home_distribution
        ):
            for away_goals, away_probability in enumerate(
                away_distribution
            ):
                probability = (
                    home_probability * away_probability
                )

                if home_goals > away_goals:
                    home_win += probability
                elif home_goals == away_goals:
                    draw += probability
                else:
                    away_win += probability

                total_goals = home_goals + away_goals

                if total_goals >= 2:
                    over_15 += probability

                if total_goals >= 3:
                    over_25 += probability

                if home_goals > 0 and away_goals > 0:
                    btts += probability

        return {
            "available": True,
            "expected_home_goals": round(expected_home, 3),
            "expected_away_goals": round(expected_away, 3),
            "expected_total_goals": round(
                expected_home + expected_away, 3
            ),
            "markets": {
                "home_win": round(home_win * 100, 2),
                "draw": round(draw * 100, 2),
                "away_win": round(away_win * 100, 2),
                "over_1_5": round(over_15 * 100, 2),
                "over_2_5": round(over_25 * 100, 2),
                "btts_yes": round(btts * 100, 2),
                "btts_no": round((1 - btts) * 100, 2),
                "home_or_draw": round(
                    (home_win + draw) * 100, 2
                ),
                "away_or_draw": round(
                    (away_win + draw) * 100, 2
                ),
                "home_or_away": round(
                    (home_win + away_win) * 100, 2
                )
            }
        }
