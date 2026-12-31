
import json
import logging
import os
from datetime import datetime, timezone


logger = logging.getLogger(__name__)


class FootballReport:

    @staticmethod
    def summary(result):
        """
        Creates a readable summary of pipeline results.
        """

        if not isinstance(result, dict):
            return "Invalid analysis result."

        lines = [
            "=" * 55,
            "TIPSPESA AI - FOOTBALL ANALYSIS REPORT",
            "=" * 55,
            f"Status: {result.get('status', 'unknown')}",
            (
                "Fixtures analysed: "
                f"{result.get('fixtures_analysed', 0)}"
            ),
            (
                "Historical matches loaded: "
                f"{result.get('historical_matches_loaded', 0)}"
            ),
            "",
            "POTENTIAL SELECTIONS",
            "-" * 55
        ]

        selections = result.get("selections") or []

        if not selections:
            lines.append("No selections passed the filters.")

        for index, selection in enumerate(selections, start=1):

            fixture = selection.get("fixture") or {}

            lines.extend([
                f"{index}. "
                f"{fixture.get('home_team', '?')} vs "
                f"{fixture.get('away_team', '?')}",
                (
                    f"   Market: {selection.get('market_name')}"
                ),
                (
                    f"   Selection: {selection.get('selection')}"
                ),
                f"   Odds: {selection.get('odds')}",
                (
                    "   Model probability: "
                    f"{selection.get('model_probability')}%"
                ),
                (
                    "   Estimated edge: "
                    f"{selection.get('estimated_edge')}%"
                ),
                (
                    "   Expected value: "
                    f"{selection.get('expected_value')}%"
                ),
                ""
            ])

        lines.extend([
            "",
            "REJECTED FIXTURES",
            "-" * 55
        ])

        rejected = result.get("rejected") or []

        if not rejected:
            lines.append("No rejected fixtures recorded.")

        for item in rejected:

            fixture = item.get("fixture") or {}

            lines.append(
                f"- {fixture.get('home_team', '?')} vs "
                f"{fixture.get('away_team', '?')}"
            )

            for reason in item.get("reason", []):
                lines.append(f"    Reason: {reason}")

            lines.append("")

        lines.extend([
            "=" * 55,
            "End of report",
            "=" * 55
        ])

        return "\n".join(lines)

    @staticmethod
    def save_json(result, directory="reports"):
        """
        Saves the complete analysis result as a JSON report.
        """

        if not isinstance(result, dict):
            raise ValueError("result must be a dictionary")

        os.makedirs(directory, exist_ok=True)

        timestamp = datetime.now(
            timezone.utc
        ).strftime("%Y%m%d_%H%M%S")

        filename = f"football_analysis_{timestamp}.json"

        path = os.path.join(directory, filename)

        try:
            with open(
                path,
                "w",
                encoding="utf-8"
            ) as file:
                json.dump(
                    result,
                    file,
                    indent=2,
                    ensure_ascii=False,
                    default=str
                )

            logger.info("Football report saved: %s", path)

            return path

        except OSError:
            logger.exception("Could not save football report.")
            raise
