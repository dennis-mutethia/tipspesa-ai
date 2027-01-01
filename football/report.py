
import json
import logging
import os
from datetime import date, datetime
from decimal import Decimal


logger = logging.getLogger(__name__)


class FootballReport:

    @staticmethod
    def _json_serializer(value):
        if isinstance(value, (datetime, date)):
            return value.isoformat()

        if isinstance(value, Decimal):
            return float(value)

        if isinstance(value, set):
            return list(value)

        return str(value)

    @staticmethod
    def summary(result):
        if not isinstance(result, dict):
            print("Invalid analysis result.")
            return

        print("\n" + "=" * 65)
        print("              TIPSPESA AI - FOOTBALL ANALYSIS")
        print("=" * 65)

        print(f"Total fixtures: {result.get('total_fixtures', 0)}")
        print(f"Analysed:       {result.get('analysed_count', 0)}")
        print(f"Rejected:       {result.get('rejected_count', 0)}")
        print(f"Candidates:     {result.get('candidate_count', 0)}")

        print("\n" + "-" * 65)
        print("SELECTED MARKET CANDIDATES")
        print("-" * 65)

        candidates = result.get("candidates", [])

        if not candidates:
            print("No candidates met the selection requirements.")

        for index, candidate in enumerate(candidates, start=1):
            fixture = candidate.get("fixture", {})

            home = fixture.get("home_team", "Unknown")
            away = fixture.get("away_team", "Unknown")

            market = candidate.get(
                "market_name",
                candidate.get("market", "Unknown market"),
            )

            selection = candidate.get("selection", "Unknown")
            probability = candidate.get("probability")
            odds = candidate.get("odd")
            expected_value = candidate.get("expected_value")

            print(f"\n{index}. {home} vs {away}")
            print(f"   Market: {market}")
            print(f"   Selection: {selection}")

            if probability is not None:
                print(f"   Estimated probability: {probability}")

            if odds is not None:
                print(f"   Odds: {odds}")

            if expected_value is not None:
                print(f"   Expected value: {expected_value}")

        print("\n" + "-" * 65)
        print("REJECTED FIXTURES")
        print("-" * 65)

        rejected = result.get("rejected", [])

        if not rejected:
            print("No rejected fixtures.")

        for item in rejected:
            fixture = item.get("fixture", {})
            home = fixture.get("home_team", "Unknown")
            away = fixture.get("away_team", "Unknown")

            print(f"\n{home} vs {away}")
            print(f"Reason: {item.get('reason', 'Not specified')}")

            history = item.get("history", {})

            if history.get("status") == "manual_review":
                print("Team mapping requires manual review.")

                for team_key in ("home", "away"):
                    mapping = history.get(team_key, {})

                    if mapping:
                        print(
                            f"{team_key.title()} mapping: "
                            f"{mapping.get('status', 'unknown')}"
                        )

        print("\n" + "=" * 65)

    @staticmethod
    def save_json(result, filepath="data/football_analysis.json"):
        try:
            directory = os.path.dirname(filepath)

            if directory:
                os.makedirs(directory, exist_ok=True)

            with open(filepath, "w", encoding="utf-8") as file:
                json.dump(
                    result,
                    file,
                    indent=2,
                    ensure_ascii=False,
                    default=FootballReport._json_serializer,
                )

            logger.info("Football report saved to %s", filepath)
            return True

        except (OSError, TypeError, ValueError):
            logger.exception("Could not save football analysis report.")
            return False
