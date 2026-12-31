
from datetime import datetime


class HistoricalAnalyzer:
    """
    Analyses completed football matches.

    Expected match format:
    {
        "home_team": "Arsenal",
        "away_team": "Chelsea",
        "home_score": 2,
        "away_score": 1,
        "date": "2026-12-20"
    }

    Scores must be actual completed-match scores.
    """

    @staticmethod
    def _parse_date(value):
        if isinstance(value, datetime):
            return value

        if not value:
            return None

        try:
            return datetime.fromisoformat(
                str(value).replace("Z", "+00:00")
            )
        except (TypeError, ValueError):
            return None

    @staticmethod
    def _valid_match(match):
        if not isinstance(match, dict):
            return False

        if not match.get("home_team") or not match.get("away_team"):
            return False

        try:
            home_score = int(match["home_score"])
            away_score = int(match["away_score"])
        except (KeyError, TypeError, ValueError):
            return False

        return home_score >= 0 and away_score >= 0

    @staticmethod
    def _team_matches(team, matches):
        team_key = team.strip().casefold()
        selected = []

        for match in matches:
            if not HistoricalAnalyzer._valid_match(match):
                continue

            home = match["home_team"].strip().casefold()
            away = match["away_team"].strip().casefold()

            if team_key in (home, away):
                selected.append(match)

        selected.sort(
            key=lambda m: (
                HistoricalAnalyzer._parse_date(m.get("date"))
                or datetime.min
            ),
            reverse=True
        )

        return selected

    @staticmethod
    def _percentage(count, total):
        if total == 0:
            return 0.0

        return round((count / total) * 100, 2)

    @staticmethod
    def analyse_team(team, matches, last_n=10):
        """
        Calculates recent performance for one team.

        Returns actual results and percentages from supplied matches.
        """

        if not team or not isinstance(matches, list):
            return None

        if last_n < 1:
            return None

        selected = HistoricalAnalyzer._team_matches(
            team,
            matches
        )[:last_n]

        if not selected:
            return {
                "team": team,
                "matches_played": 0,
                "message": "No historical match data available."
            }

        played = 0
        wins = 0
        draws = 0
        losses = 0

        goals_for = 0
        goals_against = 0

        over_15 = 0
        over_25 = 0
        btts = 0
        clean_sheets = 0
        failed_to_score = 0

        form = []

        for match in selected:
            home_team = match["home_team"].strip().casefold()
            team_is_home = (
                home_team == team.strip().casefold()
            )

            home_score = int(match["home_score"])
            away_score = int(match["away_score"])

            if team_is_home:
                scored = home_score
                conceded = away_score
            else:
                scored = away_score
                conceded = home_score

            played += 1
            goals_for += scored
            goals_against += conceded

            if scored > conceded:
                wins += 1
                form.append("W")
            elif scored == conceded:
                draws += 1
                form.append("D")
            else:
                losses += 1
                form.append("L")

            total_goals = home_score + away_score

            if total_goals >= 2:
                over_15 += 1

            if total_goals >= 3:
                over_25 += 1

            if home_score > 0 and away_score > 0:
                btts += 1

            if conceded == 0:
                clean_sheets += 1

            if scored == 0:
                failed_to_score += 1

        return {
            "team": team,
            "matches_played": played,
            "wins": wins,
            "draws": draws,
            "losses": losses,
            "form": form,
            "form_string": "".join(form),
            "goals_scored": goals_for,
            "goals_conceded": goals_against,
            "average_goals_scored": round(
                goals_for / played, 2
            ),
            "average_goals_conceded": round(
                goals_against / played, 2
            ),
            "win_percentage": HistoricalAnalyzer._percentage(
                wins, played
            ),
            "over_1_5_percentage": HistoricalAnalyzer._percentage(
                over_15, played
            ),
            "over_2_5_percentage": HistoricalAnalyzer._percentage(
                over_25, played
            ),
            "btts_percentage": HistoricalAnalyzer._percentage(
                btts, played
            ),
            "clean_sheet_percentage": HistoricalAnalyzer._percentage(
                clean_sheets, played
            ),
            "failed_to_score_percentage": HistoricalAnalyzer._percentage(
                failed_to_score, played
            )
        }

    @staticmethod
    def head_to_head(home_team, away_team, matches, last_n=10):
        """
        Analyses previous meetings between two teams.
        """

        if not isinstance(matches, list):
            return None

        home_key = home_team.strip().casefold()
        away_key = away_team.strip().casefold()

        meetings = []

        for match in matches:
            if not HistoricalAnalyzer._valid_match(match):
                continue

            team_a = match["home_team"].strip().casefold()
            team_b = match["away_team"].strip().casefold()

            if (
                {team_a, team_b} == {home_key, away_key}
                and team_a != team_b
            ):
                meetings.append(match)

        meetings.sort(
            key=lambda m: (
                HistoricalAnalyzer._parse_date(m.get("date"))
                or datetime.min
            ),
            reverse=True
        )

        meetings = meetings[:last_n]

        home_wins = 0
        away_wins = 0
        draws = 0
        total_goals = 0
        btts_count = 0

        for match in meetings:
            actual_home = match["home_team"].strip().casefold()

            home_score = int(match["home_score"])
            away_score = int(match["away_score"])

            total_goals += home_score + away_score

            if home_score > 0 and away_score > 0:
                btts_count += 1

            if home_score == away_score:
                draws += 1
            elif (
                actual_home == home_key and home_score > away_score
            ) or (
                actual_home == away_key and away_score > home_score
            ):
                home_wins += 1
            else:
                away_wins += 1

        played = len(meetings)

        return {
            "home_team": home_team,
            "away_team": away_team,
            "matches_played": played,
            "home_team_wins": home_wins,
            "away_team_wins": away_wins,
            "draws": draws,
            "average_total_goals": (
                round(total_goals / played, 2)
                if played else 0.0
            ),
            "btts_percentage": HistoricalAnalyzer._percentage(
                btts_count, played
            )
        }
