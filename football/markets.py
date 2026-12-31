
class MarketExtractor:
    """
    Extracts available betting markets and outcomes from Betika data.

    Supports:
    1. Fixture data, where markets are stored under "markets" or "odds".
    2. Match-details data, where markets are stored under "data".
    """

    @staticmethod
    def extract(match_details):
        if not isinstance(match_details, dict):
            return []

        raw_markets = (
            match_details.get("data")
            or match_details.get("markets")
            or match_details.get("odds")
            or []
        )

        if not isinstance(raw_markets, list):
            return []

        extracted = []

        for market in raw_markets:
            if not isinstance(market, dict):
                continue

            market_name = market.get("name", "Unknown market")
            subtype_id = market.get("sub_type_id")

            outcomes = market.get("odds") or []

            if not isinstance(outcomes, list):
                continue

            for outcome in outcomes:
                if not isinstance(outcome, dict):
                    continue

                try:
                    odd = float(outcome.get("odd_value") or 0)
                except (TypeError, ValueError):
                    continue

                # Valid decimal odds must be greater than 1.
                if odd <= 1:
                    continue

                extracted.append({
                    "market_name": market_name,
                    "sub_type_id": subtype_id,
                    "selection": outcome.get("odd_key"),
                    "display": outcome.get("display"),
                    "odd": odd,
                    "outcome_id": outcome.get("outcome_id"),
                    "special_bet_value": outcome.get(
                        "special_bet_value"
                    ),
                    "odd_def": outcome.get("odd_def"),
                    "parsed_special_bet_value": outcome.get(
                        "parsed_special_bet_value"
                    ),
                })

        return extracted

    @staticmethod
    def group_by_market(markets):
        grouped = {}

        for market in markets:
            name = market.get("market_name", "Unknown market")

            if name not in grouped:
                grouped[name] = []

            grouped[name].append(market)

        return grouped
