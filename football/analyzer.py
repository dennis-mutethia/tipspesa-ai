
from football.historical import HistoricalAnalyzer
from football.team_form import TeamFormAnalyzer
from football.statistics import FootballStatistics
from football.markets import MarketExtractor


class FootballAnalyzer:
    """
    Central football fixture analysis engine.

    Combines:
    - Historical team performance
    - Home and away form
    - Head-to-head records
    - Statistical market probabilities
    - Available bookmaker markets
    """

    def analyse_fixture(self, fixture, historical_matches):

        if not isinstance(fixture, dict):
            return None

        home_team = fixture.get("home_team")
        away_team = fixture.get("away_team")

        if not home_team or not away_team:
            return None

        # Compare recent team form.
        form = TeamFormAnalyzer.analyse_fixture(
            home_team,
            away_team,
            historical_matches
        )

        # Calculate statistical probabilities.
        statistics = FootballStatistics.analyse(
            form["home_form"],
            form["away_form"]
        )

        # Analyse previous meetings.
        head_to_head = HistoricalAnalyzer.head_to_head(
            home_team,
            away_team,
            historical_matches
        )

        # Extract the markets actually available for this fixture.
        available_markets = MarketExtractor.extract({
            "markets": fixture.get("markets", [])
        })

        return {
            "fixture": {
                "parent_match_id": fixture.get("parent_match_id"),
                "home_team": home_team,
                "away_team": away_team,
                "competition": fixture.get("competition_name"),
                "start_time": fixture.get("start_time")
            },
            "team_form": form,
            "head_to_head": head_to_head,
            "statistics": statistics,
            "available_markets": available_markets,
            "analysis_status": (
                "ready"
                if statistics.get("available")
                else "insufficient_data"
            )
        }

    def analyse_fixtures(self, fixtures, historical_matches):

        results = []

        for fixture in fixtures:

            analysis = self.analyse_fixture(
                fixture,
                historical_matches
            )

            if analysis:
                results.append(analysis)

        return results
