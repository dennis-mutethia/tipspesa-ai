
# football/data_collector.py

import logging
from datetime import datetime, timezone

from utils.betika import Betika

logger = logging.getLogger(__name__)


class FootballDataCollector:

    def __init__(self):
        self.betika = Betika()

    def get_upcoming_fixtures(self, limit=100, max_pages=100):

        fixtures = []
        seen = set()
        page = 1

        while page <= max_pages:

            try:
                result = self.betika.get_events(
                    limit=limit,
                    page=page,
                    live=False
                )

                if not result:
                    break

                total, next_page, events = result

                if not events:
                    break

                for event in events:

                    match_id = event.get("parent_match_id")

                    if not match_id:
                        continue

                    match_id = int(match_id)

                    if match_id in seen:
                        continue

                    seen.add(match_id)

                    fixtures.append({
                        "parent_match_id": match_id,
                        "home_team": event.get("home_team"),
                        "away_team": event.get("away_team"),
                        "competition_name": event.get(
                            "competition_name"
                        ),
                        "category": event.get("category"),
                        "start_time": event.get("start_time"),
                        "source": "betika"
                    })

                if not next_page or next_page <= page:
                    break

                page = next_page

            except Exception:
                logger.exception(
                    "Fixture collection failed on page %s",
                    page
                )
                break

        fixtures.sort(
            key=lambda x: x.get("start_time") or ""
        )

        logger.info(
            "Collected %d fixtures from Betika",
            len(fixtures)
        )

        return fixtures

    def get_fixture_details(self, parent_match_id):

        try:
            response = self.betika.get_match_details(
                parent_match_id=parent_match_id,
                live=False
            )

            if not response:
                return None

            meta = response.get("meta")

            if not meta:
                return None

            return {
                "parent_match_id": int(parent_match_id),
                "home_team": meta.get("home_team"),
                "away_team": meta.get("away_team"),
                "competition_name": meta.get(
                    "competition_name"
                ),
                "category": meta.get("category"),
                "start_time": meta.get("start_time"),

                # Preserve original Betika market structure.
                "data": response.get("data", []),

                "source": "betika",
                "collected_at": datetime.now(
                    timezone.utc
                ).isoformat()
            }

        except Exception:
            logger.exception(
                "Failed retrieving match %s",
                parent_match_id
            )
            return None

    def collect_all(self, limit=100, max_pages=100):

        fixtures = self.get_upcoming_fixtures(
            limit=limit,
            max_pages=max_pages
        )

        collected = []

        for fixture in fixtures:

            details = self.get_fixture_details(
                fixture["parent_match_id"]
            )

            if details:
                collected.append(details)

        logger.info(
            "Collected details for %d of %d fixtures",
            len(collected),
            len(fixtures)
        )

        return collected
