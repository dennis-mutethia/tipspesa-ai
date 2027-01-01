
import logging
import re

from football.api_football import APIFootball


logger = logging.getLogger(__name__)


class PredictionEngine:

    MODEL_NAME = "api_football_provider"
    MODEL_VERSION = "1.0.0"

    def __init__(
        self,
        api=None,
        min_probability=60.0,
        min_probability_gap=10.0
    ):

        self.api = api or APIFootball()

        self.min_probability = float(
            min_probability
        )

        self.min_probability_gap = float(
            min_probability_gap
        )

    @staticmethod
    def parse_percentage(value):
        """
        Extract a percentage from values such as:
        'Home 45%', '45%', or 45.
        """

        if value is None:
            return None

        if isinstance(value, (int, float)):
            number = float(value)

        else:
            match = re.search(
                r"(\d+(?:\.\d+)?)\s*%",
                str(value)
            )

            if not match:
                return None

            number = float(match.group(1))

        if number < 0 or number > 100:
            return None

        return number

    @staticmethod
    def get_fixture_id(fixture):

        if not isinstance(fixture, dict):
            return None

        return (
            fixture.get("provider_fixture_id")
            or fixture.get("fixture_id")
            or fixture.get("id")
        )

    @staticmethod
    def get_team_names(fixture):

        if "home_name" in fixture:
            return (
                fixture.get("home_name") or "Home",
                fixture.get("away_name") or "Away"
            )

        teams = fixture.get("teams") or {}

        home = teams.get("home") or {}
        away = teams.get("away") or {}

        return (
            home.get("name") or "Home",
            away.get("name") or "Away"
        )

    def fetch_provider_prediction(self, fixture_id):

        if not fixture_id:
            return None

        response = self.api._request(
            "predictions",
            {"fixture": fixture_id}
        )

        if not response:
            return None

        results = response.get("response", [])

        if not results:
            return None

        return results[0]

    def extract_probabilities(self, prediction):

        percentages = (
            prediction.get("predictions") or {}
        ).get("percent") or {}

        return {
            "home": self.parse_percentage(
                percentages.get("home")
            ),
            "draw": self.parse_percentage(
                percentages.get("draw")
            ),
            "away": self.parse_percentage(
                percentages.get("away")
            )
        }

    def select_market(
        self,
        probabilities,
        home_name,
        away_name
    ):

        candidates = [
            {
                "market_key": "match_winner",
                "market_name": "Match Winner",
                "selection": "HOME",
                "probability": probabilities.get("home"),
                "selection_name": home_name
            },
            {
                "market_key": "match_winner",
                "market_name": "Match Winner",
                "selection": "DRAW",
                "probability": probabilities.get("draw"),
                "selection_name": "Draw"
            },
            {
                "market_key": "match_winner",
                "market_name": "Match Winner",
                "selection": "AWAY",
                "probability": probabilities.get("away"),
                "selection_name": away_name
            }
        ]

        available = [
            item for item in candidates
            if item["probability"] is not None
        ]

        if len(available) != 3:
            return {
                "recommended": False,
                "selection": "NO BET",
                "reason": (
                    "Incomplete provider probability data."
                ),
                "candidate": None
            }

        available.sort(
            key=lambda item: item["probability"],
            reverse=True
        )

        best = available[0]
        second = available[1]

        probability = best["probability"]
        probability_gap = (
            probability - second["probability"]
        )

        if probability < self.min_probability:
            return {
                "recommended": False,
                "selection": "NO BET",
                "reason": (
                    "Highest provider estimate is below "
                    f"{self.min_probability}%."
                ),
                "candidate": best
            }

        if probability_gap < self.min_probability_gap:
            return {
                "recommended": False,
                "selection": "NO BET",
                "reason": (
                    "The leading outcome does not have "
                    "a sufficient probability advantage."
                ),
                "candidate": best
            }

        return {
            "recommended": True,
            "selection": best["selection"],
            "reason": "Provider estimate passed selection thresholds.",
            "candidate": best
        }

    def predict_fixture(self, fixture):

        fixture_id = self.get_fixture_id(fixture)

        home_name, away_name = self.get_team_names(
            fixture
        )

        base_result = {
            "fixture_id": fixture_id,
            "home_team": home_name,
            "away_team": away_name,
            "model": self.MODEL_NAME,
            "model_version": self.MODEL_VERSION,
            "market_key": "match_winner",
            "market_name": "Match Winner",
            "selection": "NO BET",
            "probability": None,
            "recommended": False,
            "confidence": "LOW",
            "data_quality": "INSUFFICIENT",
            "rejection_reason": None,
            "rationale": None,
            "prediction_data": {}
        }

        if not fixture_id:

            base_result["rejection_reason"] = (
                "Missing fixture ID."
            )

            return base_result

        try:

            provider_data = (
                self.fetch_provider_prediction(
                    fixture_id
                )
            )

        except Exception:

            logger.exception(
                "Prediction request failed for fixture %s",
                fixture_id
            )

            provider_data = None

        if not provider_data:

            base_result["rejection_reason"] = (
                "No provider prediction available."
            )

            return base_result

        predictions = (
            provider_data.get("predictions") or {}
        )

        probabilities = self.extract_probabilities(
            provider_data
        )

        selection = self.select_market(
            probabilities,
            home_name,
            away_name
        )

        candidate = selection.get("candidate")

        base_result.update({
            "data_quality": "PROVIDER_DATA_AVAILABLE",
            "prediction_data": {
                "provider": "API-Football",
                "probabilities": probabilities,
                "advice": predictions.get("advice"),
                "winner": predictions.get("winner"),
                "under_over": predictions.get("under_over"),
                "goals": predictions.get("goals"),
                "comparison": provider_data.get("comparison"),
                "h2h": provider_data.get("h2h")
            }
        })

        if candidate:

            base_result["probability"] = (
                candidate["probability"] / 100.0
            )

        if selection["recommended"]:

            base_result.update({
                "selection": selection["selection"],
                "recommended": True,
                "confidence": "PROVIDER_HIGH",
                "rejection_reason": None,
                "rationale": (
                    f"{candidate['selection_name']} has a "
                    f"provider estimate of "
                    f"{candidate['probability']}%, with a "
                    "sufficient lead over the next outcome."
                )
            })

        else:

            base_result.update({
                "selection": "NO BET",
                "recommended": False,
                "confidence": "LOW",
                "rejection_reason": selection["reason"],
                "rationale": selection["reason"]
            })

        return base_result

    def predict_many(self, fixtures):

        results = []

        for fixture in fixtures:

            result = self.predict_fixture(
                fixture
            )

            results.append(result)

        recommended = [
            item for item in results
            if item["recommended"]
        ]

        no_bet = [
            item for item in results
            if not item["recommended"]
        ]

        return {
            "model": self.MODEL_NAME,
            "model_version": self.MODEL_VERSION,
            "fixtures_checked": len(results),
            "recommended_count": len(recommended),
            "no_bet_count": len(no_bet),
            "predictions": results
        }
