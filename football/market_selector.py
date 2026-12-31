
class MarketSelector:
    """
    Matches statistical probabilities to available bookmaker
    markets and identifies candidates for further evaluation.

    Only supports markets with an explicit probability mapping.
    Unknown markets are skipped rather than guessed.
    """

    def __init__(
        self,
        minimum_probability=0.80,
        minimum_edge=0.03,
        minimum_expected_value=0.02
    ):
        self.minimum_probability = minimum_probability
        self.minimum_edge = minimum_edge
        self.minimum_expected_value = minimum_expected_value

    @staticmethod
    def _normalise(value):
        return (
            str(value or "")
            .strip()
            .casefold()
            .replace("_", " ")
            .replace("-", " ")
        )

    @staticmethod
    def _market_probability(market, probabilities):
        name = MarketSelector._normalise(
            market.get("market_name")
        )

        selection = MarketSelector._normalise(
            market.get("display")
            or market.get("selection")
        )

        odd_key = MarketSelector._normalise(
            market.get("selection")
        )

        # 1X2 / Match Winner
        if name in ("1x2", "winner", "match winner", "1x2 / winner"):
            if selection in ("1", "home") or odd_key == "home":
                return probabilities.get("home_win")

            if selection in ("x", "draw") or odd_key == "draw":
                return probabilities.get("draw")

            if selection in ("2", "away") or odd_key == "away":
                return probabilities.get("away_win")

        # Double Chance
        if "double chance" in name:
            combined = selection.replace(" ", "")

            if combined in ("1x", "homeordraw"):
                return probabilities.get("home_or_draw")

            if combined in ("x2", "draworaway"):
                return probabilities.get("away_or_draw")

            if combined in ("12", "homeoraway"):
                return probabilities.get("home_or_away")

        # Both Teams To Score
        if "both teams to score" in name or name == "btts":
            if selection in ("yes", "y"):
                return probabilities.get("btts_yes")

            if selection in ("no", "n"):
                return probabilities.get("btts_no")

        # Goal totals
        if "over under" in name or "total goals" in name:
            if "1.5" in selection:
                if selection.startswith("over"):
                    return probabilities.get("over_1_5")

            if "2.5" in selection:
                if selection.startswith("over"):
                    return probabilities.get("over_2_5")

        return None

    def select(self, analysis):
        """
        Returns only candidates meeting all configured filters.
        """

        if not isinstance(analysis, dict):
            return []

        statistics = analysis.get("statistics") or {}

        if not statistics.get("available"):
            return []

        probabilities = statistics.get("markets") or {}
        available_markets = analysis.get("available_markets") or []

        candidates = []

        for market in available_markets:

            probability_percent = self._market_probability(
                market,
                probabilities
            )

            if probability_percent is None:
                continue

            try:
                odds = float(market.get("odd", 0))
            except (TypeError, ValueError):
                continue

            if odds <= 1:
                continue

            probability = probability_percent / 100

            implied_probability = 1 / odds
            edge = probability - implied_probability
            expected_value = (probability * odds) - 1

            if probability < self.minimum_probability:
                continue

            if edge < self.minimum_edge:
                continue

            if expected_value < self.minimum_expected_value:
                continue

            candidates.append({
                "fixture": analysis.get("fixture"),
                "market_name": market.get("market_name"),
                "selection": market.get("display"),
                "outcome_id": market.get("outcome_id"),
                "odds": odds,
                "model_probability": round(
                    probability * 100, 2
                ),
                "implied_probability": round(
                    implied_probability * 100, 2
                ),
                "estimated_edge": round(edge * 100, 2),
                "expected_value": round(
                    expected_value * 100, 2
                )
            })

        candidates.sort(
            key=lambda item: (
                item["expected_value"],
                item["model_probability"]
            ),
            reverse=True
        )

        return candidates
