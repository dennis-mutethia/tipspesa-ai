
# football/markets.py

import logging

logger = logging.getLogger(__name__)


class MarketExtractor:

    @staticmethod
    def extract(match_details):

        if not match_details:
            return []

        markets = []

        for market in match_details.get("data", []):

            market_name = market.get("name")

            if not market_name:
                continue

            for outcome in market.get("odds", []):

                try:
                    odd_value = float(
                        outcome.get("odd_value")
                    )

                    if odd_value <= 1:
                        continue

                    markets.append({
                        "market_name": market_name,
                        "selection": outcome.get("odd_key"),
                        "odd": odd_value,
                        "outcome_id": outcome.get(
                            "outcome_id"
                        ),
                        "special_bet_value": outcome.get(
                            "special_bet_value"
                        )
                    })

                except (ValueError, TypeError):
                    logger.warning(
                        "Invalid odd in market %s",
                        market_name
                    )

        return markets

    @staticmethod
    def group_by_market(markets):

        grouped = {}

        for market in markets:

            name = market["market_name"]

            if name not in grouped:
                grouped[name] = []

            grouped[name].append(market)

        return grouped
