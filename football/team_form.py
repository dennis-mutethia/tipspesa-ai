
from football.historical import HistoricalAnalyzer


class TeamFormAnalyzer:
    """
    Compares the recent performance of two teams.

    Uses completed historical matches supplied by the caller.
    Does not generate predictions or artificial probabilities.
    """

    @staticmethod
    def _venue_matches(team, matches, venue):
        team_key = team.strip().casefold()
        selected = []

        for match in matches:
            if not HistoricalAnalyzer._valid_match(match):
                continue

            home = match["home_team"].strip().casefold()
            away = match["away_team"].strip().casefold()

            if venue == "home" and home == team_key:
                selected.append(match)

            elif venue == "away" and away == team_key:
                selected.append(match)

        selected.sort(
            key=lambda m: (
                HistoricalAnalyzer._parse_date(m.get("date"))
                or HistoricalAnalyzer._parse_date("1900-01-01")
            ),
            reverse=True
        )

        return selected

    @staticmethod
    def _venue_summary(team, matches, venue, last_n=10):
        selected = TeamFormAnalyzer._venue_matches(
            team,
            matches,
            venue
        )[:last_n]

        if not selected:
            return {
                "matches_played": 0,
                "wins": 0,
                "draws": 0,
                "losses": 0,
                "average_goals_scored": 0.0,
                "average_goals_conceded": 0.0,
                "win_percentage": 0.0
            }

        wins = 0
        draws = 0
        losses = 0
        goals_for = 0
        goals_against = 0

        for match in selected:
            if venue == "home":
                scored = int(match["home_score"])
                conceded = int(match["away_score"])
            else:
                scored = int(match["away_score"])
                conceded = int(match["home_score"])

            goals_for += scored
            goals_against += conceded

            if scored > conceded:
                wins += 1
            elif scored == conceded:
                draws += 1
            else:
                losses += 1

        played = len(selected)

        return {
            "matches_played": played,
            "wins": wins,
            "draws": draws,
            "losses": losses,
            "average_goals_scored": round(
                goals_for / played, 2
            ),
            "average_goals_conceded": round(
                goals_against / played, 2
            ),
            "win_percentage": round(
                wins / played * 100, 2
            )
        }

    @staticmethod
    def analyse_fixture(
        home_team,
        away_team,
        historical_matches,
        last_n=10
    ):
        """
        Produces a structured form comparison for an upcoming fixture.
        """

        if not isinstance(historical_matches, list):
            historical_matches = []

        home_overall = HistoricalAnalyzer.analyse_team(
            home_team,
            historical_matches,
            last_n
        )

        away_overall = HistoricalAnalyzer.analyse_team(
            away_team,
            historical_matches,
            last_n
        )

        home_at_home = TeamFormAnalyzer._venue_summary(
            home_team,
            historical_matches,
            "home",
            last_n
        )

        away_away = TeamFormAnalyzer._venue_summary(
            away_team,
            historical_matches,
            "away",
            last_n
        )

        return {
            "home_team": home_team,
            "away_team": away_team,
            "home_form": {
                "overall": home_overall,
                "at_home": home_at_home
            },
            "away_form": {
                "overall": away_overall,
                "away": away_away
            },
            "data_quality": {
                "home_overall_matches": (
                    home_overall.get("matches_played", 0)
                    if home_overall else 0
                ),
                "away_overall_matches": (
                    away_overall.get("matches_played", 0)
                    if away_overall else 0
                ),
                "home_venue_matches": home_at_home[
                    "matches_played"
                ],
                "away_venue_matches": away_away[
                    "matches_played"
                ]
            }
        }
