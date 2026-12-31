
# football/data_collector.py

import logging
from datetime import datetime

from utils.betika import Betika

logger = logging.getLogger(__name__)


class FootballDataCollector:

    def __init__(self):
        self.betika = Betika()

    def get_upcoming_fixtures(self, limit=100, max_pages=100):

        fixtures = []
        seen = set()
        page = 1
        total = None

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

                    if not match_id or match_id in seen:
                        continue

                    seen.add(match_id)

                    fixtures.append({
                        "parent_match_id": int(match_id),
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

                if len(fixtures) >= total:
                    break

            except Exception:
                logger.exception(
                    "Failed collecting Betika fixtures on page %s",
                    page
                )
                break

        fixtures.sort(
            key=lambda x: x.get("start_time") or ""
        )

        logger.info(
            "Collected %d upcoming fixtures",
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
                "parent_match_id": parent_match_id,
                "home_team": meta.get("home_team"),
                "away_team": meta.get("away_team"),
                "competition_name": meta.get(
                    "competition_name"
                ),
                "category": meta.get("category"),
                "start_time": meta.get("start_time"),
                "markets": response.get("data", []),
                "source": "betika",
                "collected_at": datetime.utcnow().isoformat()
            }

        except Exception:
            logger.exception(
                "Failed collecting details for match %s",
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
            "Successfully collected details for %d/%d fixtures",
            len(collected),
            len(fixtures)
        )

        return collected
