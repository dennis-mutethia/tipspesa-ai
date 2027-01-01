
import logging
import re

from football.api_football import APIFootball


logger = logging.getLogger(__name__)


class PredictionEngine:

    MODEL_NAME = "tipspesa_multi_market"
    MODEL_VERSION = "2.0.0"

    def __init__(
        self,
        api=None,
        min_probability=60.0,
        min_probability_gap=10.0
    ):

        self.api = api or APIFootball()

        self.min_probability = float(min_probability)
        self.min_probability_gap = float(min_probability_gap)

    @staticmethod
    def parse_percentage(value):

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

        if not isinstance(fixture, dict):
            return "Home", "Away"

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

    def make_prediction(
        self,
        fixture_id,
        home_name,
        away_name,
        market_key,
        market_name,
        selection,
        probability=None,
        recommended=False,
        reason=None,
        data_quality="INSUFFICIENT",
        prediction_data=None
    ):

        probability_value = (
            probability / 100.0
            if probability is not None
            else None
        )

        return {
            "fixture_id": fixture_id,
            "home_team": home_name,
            "away_team": away_name,

            "model": self.MODEL_NAME,
            "model_version": self.MODEL_VERSION,

            "market_key": market_key,
            "market_name": market_name,
            "selection": selection,

            "probability": probability_value,
            "recommended": recommended,

            "confidence": (
                "PROVIDER_HIGH"
                if recommended
                else "LOW"
            ),

            "data_quality": data_quality,

            "rejection_reason": reason,

            "rationale": (
                "Provider probability passed the configured "
                "selection threshold."
                if recommended
                else reason
            ),

            "prediction_data": prediction_data or {}
        }

    def evaluate_double_chance(
        self,
        fixture_id,
        home_name,
        away_name,
        probabilities,
        provider_data
    ):

        home = probabilities.get("home")
        draw = probabilities.get("draw")
        away = probabilities.get("away")

        selections = []

        if None in (home, draw, away):

            for selection in ("1X", "X2", "12"):

                selections.append(
                    self.make_prediction(
                        fixture_id,
                        home_name,
                        away_name,
                        "double_chance",
                        "Double Chance",
                        selection,
                        reason=(
                            "Incomplete provider match-outcome "
                            "probabilities."
                        ),
                        prediction_data=provider_data
                    )
                )

            return selections

        candidates = {
            "1X": home + draw,
            "X2": draw + away,
            "12": home + away
        }

        for selection, probability in candidates.items():

            recommended = (
                probability >= self.min_probability
            )

            reason = None

            if not recommended:
                reason = (
                    f"Double Chance probability of "
                    f"{probability:.2f}% is below "
                    f"{self.min_probability}%."
                )

            selections.append(
                self.make_prediction(
                    fixture_id,
                    home_name,
                    away_name,
                    "double_chance",
                    "Double Chance",
                    selection,
                    probability=probability,
                    recommended=recommended,
                    reason=reason,
                    data_quality="PROVIDER_DATA_AVAILABLE",
                    prediction_data={
                        **provider_data,
                        "calculation": (
                            "Derived from provider Home/Draw/Away "
                            "probabilities."
                        )
                    }
                )
            )

        return selections

    def unsupported_goal_markets(
        self,
        fixture_id,
        home_name,
        away_name,
        provider_data
    ):

        results = []

        # Over/Under goals.

        for line in (1.5, 2.5, 3.5):

            market_key = (
                f"over_under_{str(line).replace('.', '_')}"
            )

            market_name = (
                f"Over/Under {line} Goals"
            )

            for selection in ("OVER", "UNDER"):

                results.append(
                    self.make_prediction(
                        fixture_id,
                        home_name,
                        away_name,
                        market_key,
                        market_name,
                        selection,
                        reason=(
                            "Reliable selection probability "
                            "is not available from the current "
                            "provider prediction data."
                        ),
                        prediction_data=provider_data
                    )
                )

        # Both Teams To Score.

        for selection in ("YES", "NO"):

            results.append(
                self.make_prediction(
                    fixture_id,
                    home_name,
                    away_name,
                    "btts",
                    "Both Teams To Score",
                    selection,
                    reason=(
                        "Reliable BTTS probability is not "
                        "available from the current provider "
                        "prediction data."
                    ),
                    prediction_data=provider_data
                )
            )

        return results

    def unsupported_corners(
        self,
        fixture_id,
        home_name,
        away_name,
        provider_data
    ):

        return [
            self.make_prediction(
                fixture_id,
                home_name,
                away_name,
                "corners_over_under",
                "Corners Over/Under",
                "NO BET",
                reason=(
                    "Sufficient pre-match corner statistics "
                    "are not currently available."
                ),
                prediction_data=provider_data
            )
        ]

    def predict_fixture(self, fixture):

        fixture_id = self.get_fixture_id(fixture)

        home_name, away_name = self.get_team_names(
            fixture
        )

        if not fixture_id:

            logger.warning(
                "Skipping fixture without a valid fixture ID."
            )

            return []

        try:

            provider_data = (
                self.fetch_provider_prediction(fixture_id)
            )

        except Exception:

            logger.exception(
                "Prediction request failed for fixture %s",
                fixture_id
            )

            provider_data = None

        if provider_data:

            probabilities = self.extract_probabilities(
                provider_data
            )

            provider_predictions = (
                provider_data.get("predictions") or {}
            )

            provider_information = {
                "provider": "API-Football",
                "probabilities": probabilities,
                "advice": provider_predictions.get("advice"),
                "winner": provider_predictions.get("winner"),
                "under_over": provider_predictions.get("under_over"),
                "goals": provider_predictions.get("goals"),
                "comparison": provider_data.get("comparison"),
                "h2h": provider_data.get("h2h")
            }

        else:

            probabilities = {
                "home": None,
                "draw": None,
                "away": None
            }

            provider_information = {
                "provider": "API-Football",
                "error": "No provider prediction available."
            }

        results = []

        # MARKET 1: OVER/UNDER GOALS AND BTTS.

        results.extend(
            self.unsupported_goal_markets(
                fixture_id,
                home_name,
                away_name,
                provider_information
            )
        )

        # MARKET 2: DOUBLE CHANCE.

        results.extend(
            self.evaluate_double_chance(
                fixture_id,
                home_name,
                away_name,
                probabilities,
                provider_information
            )
        )

        # MARKET 3: CORNERS.

        results.extend(
            self.unsupported_corners(
                fixture_id,
                home_name,
                away_name,
                provider_information
            )
        )

        return results

    def predict_many(self, fixtures):

        all_predictions = []

        fixtures_checked = 0

        for fixture in fixtures:

            predictions = self.predict_fixture(
                fixture
            )

            if predictions:
                fixtures_checked += 1

            all_predictions.extend(predictions)

        recommended = [
            item for item in all_predictions
            if item["recommended"]
        ]

        no_bet = [
            item for item in all_predictions
            if not item["recommended"]
        ]

        return {
            "model": self.MODEL_NAME,
            "model_version": self.MODEL_VERSION,

            "fixtures_checked": fixtures_checked,

            "recommended_count": len(recommended),
            "no_bet_count": len(no_bet),

            "predictions": all_predictions
        }
