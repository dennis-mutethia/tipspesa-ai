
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

            market_name = market.get("name")
            subtype_id = market.get("sub_type_id")

            # Betika's actual structure uses nested odds.
            outcomes = market.get("odds", [])

            if not isinstance(outcomes, list):
                continue

            for outcome in outcomes:

                if not isinstance(outcome, dict):
                    continue

                try:
                    odd = float(outcome.get("odd_value", 0))

                    if odd <= 1:
                        continue

                except (ValueError, TypeError):
                    continue

                markets.append({
                    "market_name": market_name,
                    "sub_type_id": subtype_id,
                    "selection": outcome.get("odd_key"),
                    "display": outcome.get("display"),
                    "odd": odd,
                    "outcome_id": outcome.get("outcome_id"),
                    "special_bet_value": outcome.get(
                        "special_bet_value", ""
                    ),
                    "odd_def": outcome.get("odd_def"),
                    "parsed_special_bet_value": outcome.get(
                        "parsed_special_bet_value"
                    )
                })

        return markets

    @staticmethod
    def group_by_market(markets):

        grouped = {}

        for market in markets:

            name = (
                market.get("market_name")
                or "Unknown"
            )

            grouped.setdefault(name, []).append(market)

        return grouped
