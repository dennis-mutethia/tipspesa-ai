
# football/markets.py

import logging

logger = logging.getLogger(__name__)


class MarketExtractor:

    @staticmethod
    def extract(match_details):

        if not match_details:
            return []

        raw_markets = match_details.get("data", [])

        if not isinstance(raw_markets, list):
            return []

        markets = []

        for market in raw_markets:

            if not isinstance(market, dict):
                continue

            market_name = (
                market.get("name")
                or market.get("market_name")
                or market.get("market")
            )

            outcomes = (
                market.get("odds")
                or market.get("outcomes")
                or []
            )

            if not isinstance(outcomes, list):
                continue

            for outcome in outcomes:

                if not isinstance(outcome, dict):
                    continue

                odd_value = (
                    outcome.get("odd_value")
                    or outcome.get("odd")
                )

                try:
                    odd_value = float(odd_value)

                    if odd_value <= 1:
                        continue

                except (ValueError, TypeError):
                    continue

                markets.append({
                    "market_name": market_name,
                    "selection": (
                        outcome.get("odd_key")
                        or outcome.get("name")
                        or outcome.get("label")
                    ),
                    "odd": odd_value,
                    "outcome_id": outcome.get("outcome_id"),
                    "special_bet_value": outcome.get(
                        "special_bet_value"
                    ),
                    "raw_outcome": outcome
                })

        return markets

    @staticmethod
    def group_by_market(markets):

        grouped = {}

        for market in markets:

            name = market.get("market_name") or "Unknown"

            grouped.setdefault(name, []).append(market)

        return grouped
