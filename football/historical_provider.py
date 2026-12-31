
import logging
import json
import os
from datetime import datetime, timedelta, timezone


logger = logging.getLogger(__name__)


class HistoricalDataProvider:
    """
    Loads completed football matches from a JSON dataset.

    This is the initial provider adapter. It does not generate
    results or download data from an unverified source.

    Expected file:
        data/historical_matches.json
    """

    def __init__(self, file_path=None):
        self.file_path = file_path or os.path.join(
            "data",
            "historical_matches.json"
        )

    @staticmethod
    def _normalise_match(match):
        if not isinstance(match, dict):
            return None

        required = (
            "home_team",
            "away_team",
            "home_score",
            "away_score"
        )

        if any(match.get(field) is None for field in required):
            return None

        try:
            home_score = int(match["home_score"])
            away_score = int(match["away_score"])
        except (TypeError, ValueError):
            return None

        if home_score < 0 or away_score < 0:
            return None

        date_value = match.get("date")

        if not date_value:
            return None

        try:
            parsed_date = datetime.fromisoformat(
                str(date_value).replace("Z", "+00:00")
            )

            if parsed_date.tzinfo is None:
                parsed_date = parsed_date.replace(
                    tzinfo=timezone.utc
                )

        except (TypeError, ValueError):
            return None

        # Do not allow future fixtures into historical results.
        if parsed_date > datetime.now(timezone.utc):
            return None

        return {
            "home_team": str(match["home_team"]).strip(),
            "away_team": str(match["away_team"]).strip(),
            "home_score": home_score,
            "away_score": away_score,
            "date": parsed_date.isoformat(),
            "competition": match.get("competition"),
            "source": match.get("source")
        }

    def get_completed_matches(
        self,
        days=365,
        competition=None
    ):
        """
        Returns validated completed matches.

        Optional competition filtering uses the competition name
        supplied in the historical dataset.
        """

        if days < 1:
            raise ValueError("days must be greater than zero")

        if not os.path.exists(self.file_path):
            logger.warning(
                "Historical dataset not found: %s",
                self.file_path
            )
            return []

        try:
            with open(
                self.file_path,
                "r",
                encoding="utf-8"
            ) as file:
                raw_matches = json.load(file)

        except (OSError, json.JSONDecodeError) as exc:
            logger.error(
                "Could not load historical dataset: %s",
                exc
            )
            return []

        if not isinstance(raw_matches, list):
            logger.error(
                "Historical dataset must contain a JSON list."
            )
            return []

        cutoff = datetime.now(timezone.utc) - timedelta(
            days=days
        )

        matches = []

        for raw_match in raw_matches:
            match = self._normalise_match(raw_match)

            if not match:
                continue

            match_date = datetime.fromisoformat(
                match["date"]
            )

            if match_date < cutoff:
                continue

            if competition:
                actual = str(
                    match.get("competition") or ""
                ).casefold()

                if actual != competition.casefold():
                    continue

            matches.append(match)

        matches.sort(
            key=lambda item: item["date"],
            reverse=True
        )

        logger.info(
            "Loaded %s historical matches from %s",
            len(matches),
            self.file_path
        )

        return matches
