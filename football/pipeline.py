
import logging

from football.analyzer import FootballAnalyzer
from football.market_selector import MarketSelector
from football.historical_provider import HistoricalDataProvider
from football.data_quality import DataQualityChecker


logger = logging.getLogger(__name__)


class FootballPipeline:

    def __init__(
        self,
        historical_provider=None,
        minimum_probability=0.80,
        minimum_edge=0.03,
        minimum_expected_value=0.02
    ):
        self.historical_provider = (
            historical_provider or HistoricalDataProvider()
        )

        self.analyzer = FootballAnalyzer()

        self.selector = MarketSelector(
            minimum_probability=minimum_probability,
            minimum_edge=minimum_edge,
            minimum_expected_value=minimum_expected_value
        )

        self.quality_checker = DataQualityChecker()

    def analyse(self, fixtures, historical_days=365):

        if not isinstance(fixtures, list):
            raise ValueError("fixtures must be a list")

        historical_matches = (
            self.historical_provider.get_completed_matches(
                days=historical_days
            )
        )

        if not historical_matches:
            logger.warning(
                "No historical results available. "
                "No betting selections will be generated."
            )

            return {
                "status": "insufficient_historical_data",
                "fixtures_analysed": 0,
                "selections": [],
                "rejected": [],
                "historical_matches_loaded": 0
            }

        selections = []
        rejected = []
        analysed_count = 0

        analyses = self.analyzer.analyse_fixtures(
            fixtures,
            historical_matches
        )

        for analysis in analyses:

            analysed_count += 1

            quality = self.quality_checker.check(
                analysis
            )

            fixture = analysis.get("fixture", {})

            if not quality["approved"]:
                rejected.append({
                    "fixture": fixture,
                    "reason": quality["reasons"],
                    "sample_sizes": quality["sample_sizes"]
                })
                continue

            candidates = self.selector.select(
                analysis
            )

            if not candidates:
                rejected.append({
                    "fixture": fixture,
                    "reason": [
                        "No available market met the selection criteria."
                    ],
                    "sample_sizes": quality["sample_sizes"]
                })
                continue

            for candidate in candidates:
                candidate["data_quality"] = quality
                selections.append(candidate)

        selections.sort(
            key=lambda item: (
                item["expected_value"],
                item["model_probability"]
            ),
            reverse=True
        )

        return {
            "status": "completed",
            "fixtures_analysed": analysed_count,
            "historical_matches_loaded": len(
                historical_matches
            ),
            "selections": selections,
            "rejected": rejected
        }
