
import logging

from football.analyzer import FootballAnalyzer
from football.api_historical_provider import APIHistoricalProvider
from football.data_quality import DataQualityChecker
from football.market_selector import MarketSelector


logger = logging.getLogger(__name__)


class FootballPipeline:

    def __init__(
        self,
        historical_provider=None,
        analyzer=None,
        market_selector=None,
        quality_checker=None,
    ):
        self.historical_provider = (
            historical_provider or APIHistoricalProvider()
        )

        self.analyzer = analyzer or FootballAnalyzer()

        self.market_selector = (
            market_selector or MarketSelector()
        )

        self.quality_checker = (
            quality_checker or DataQualityChecker()
        )

    def analyse_fixture(self, fixture, historical_matches=None):
        """
        Analyse one fixture using its own historical data.
        """

        home_team = fixture.get("home_team")
        away_team = fixture.get("away_team")

        if not home_team or not away_team:
            return {
                "status": "rejected",
                "reason": "Missing team names",
                "fixture": fixture,
            }

        try:
            history = self.historical_provider.get_fixture_history(
                home_team=home_team,
                away_team=away_team,
                last=20,
                head_to_head_last=10,
            )

        except Exception as exc:
            logger.exception(
                "Historical data retrieval failed for %s vs %s",
                home_team,
                away_team,
            )

            return {
                "status": "rejected",
                "reason": "Historical data retrieval failed",
                "error": str(exc),
                "fixture": fixture,
            }

        if not isinstance(history, dict):
            return {
                "status": "rejected",
                "reason": "Invalid historical provider response",
                "fixture": fixture,
            }

        if history.get("status") != "success":
            return {
                "status": "rejected",
                "reason": history.get(
                    "status",
                    "Historical data unavailable",
                ),
                "history": history,
                "fixture": fixture,
            }

        matches = history.get("matches") or []

        if not matches:
            return {
                "status": "rejected",
                "reason": "No completed historical matches found",
                "history": history,
                "fixture": fixture,
            }

        try:
            analysis = self.analyzer.analyse_fixture(
                fixture=fixture,
                historical_matches=matches,
            )

            quality = self.quality_checker.check(analysis)

            analysis["historical_source"] = "API-Football"
            analysis["historical_matches_count"] = len(matches)
            analysis["data_quality"] = quality

            if not quality.get("passed", False):
                return {
                    "status": "rejected",
                    "reason": "Historical data quality requirements not met",
                    "quality": quality,
                    "analysis": analysis,
                }

            candidates = self.market_selector.select(analysis)

            return {
                "status": "analysed",
                "fixture": fixture,
                "history": {
                    "matches_count": len(matches),
                    "home_team_id": history.get("home_team_id"),
                    "away_team_id": history.get("away_team_id"),
                },
                "analysis": analysis,
                "candidates": candidates,
            }

        except Exception as exc:
            logger.exception(
                "Fixture analysis failed for %s vs %s",
                home_team,
                away_team,
            )

            return {
                "status": "rejected",
                "reason": "Fixture analysis failed",
                "error": str(exc),
                "fixture": fixture,
            }

    def analyse(self, fixtures, historical_days=None):
        """
        Analyse a list of upcoming fixtures.

        Each fixture gets its own historical data lookup.
        """

        results = {
            "total_fixtures": len(fixtures or []),
            "analysed": [],
            "rejected": [],
            "candidates": [],
        }

        for fixture in fixtures or []:

            result = self.analyse_fixture(fixture)

            if result.get("status") == "analysed":
                results["analysed"].append(result)

                for candidate in result.get("candidates", []):
                    candidate["fixture"] = fixture
                    results["candidates"].append(candidate)

            else:
                results["rejected"].append(result)

        results["analysed_count"] = len(results["analysed"])
        results["rejected_count"] = len(results["rejected"])
        results["candidate_count"] = len(results["candidates"])

        return results
