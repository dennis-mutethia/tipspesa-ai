
import logging
import os

import requests


logger = logging.getLogger(__name__)


class APIFootball:

    BASE_URL = "https://v3.football.api-sports.io"

    def __init__(self, api_key=None, timeout=30):

        self.api_key = (
            api_key
            or os.getenv("API_FOOTBALL_KEY")
        )

        if not self.api_key:
            raise ValueError(
                "API_FOOTBALL_KEY environment variable is missing."
            )

        self.timeout = timeout

        self.session = requests.Session()

        self.session.headers.update({
            "x-apisports-key": self.api_key
        })

    def _request(self, endpoint, params=None):

        url = f"{self.BASE_URL}/{endpoint.lstrip('/')}"

        try:
            response = self.session.get(
                url,
                params=params or {},
                timeout=self.timeout
            )

            response.raise_for_status()

            payload = response.json()

            errors = payload.get("errors")

            if errors:
                logger.error(
                    "API-Football returned errors: %s",
                    errors
                )
                return None

            return payload

        except requests.exceptions.Timeout:
            logger.error(
                "API-Football request timed out: %s",
                endpoint
            )

        except requests.exceptions.HTTPError as exc:
            logger.error(
                "API-Football HTTP error: %s",
                exc
            )

        except requests.exceptions.RequestException as exc:
            logger.error(
                "API-Football request failed: %s",
                exc
            )

        except ValueError as exc:
            logger.error(
                "Invalid API-Football response: %s",
                exc
            )

        return None

    def search_teams(self, team_name, country=None):

        if not team_name:
            return []

        params = {
            "search": team_name
        }

        if country:
            params["country"] = country

        response = self._request(
            "teams",
            params
        )

        if not response:
            return []

        return response.get("response", [])

    def get_team(self, team_id):

        if not team_id:
            return None

        response = self._request(
            "teams",
            {"id": team_id}
        )

        if not response:
            return None

        teams = response.get("response", [])

        return teams[0] if teams else None

    def get_fixtures(
        self,
        date=None,
        date_from=None,
        date_to=None,
        timezone="UTC",
        league=None,
        season=None,
        status=None,
        team=None,
        page=None
    ):
        """
        Fetch fixtures from API-Football.

        Supports:
        - One specific date.
        - A date range using date_from and date_to.
        - Optional competition, season, status and team filters.

        Dates must use YYYY-MM-DD format.
        """

        if date and (date_from or date_to):
            raise ValueError(
                "Use either date or date_from/date_to, not both."
            )

        if bool(date_from) != bool(date_to):
            raise ValueError(
                "Both date_from and date_to must be provided."
            )

        params = {
            "timezone": timezone
        }

        if date:
            params["date"] = date

        if date_from and date_to:
            params["from"] = date_from
            params["to"] = date_to

        if league:
            params["league"] = league

        if season:
            params["season"] = season

        if status:
            params["status"] = status

        if team:
            params["team"] = team

        if page:
            params["page"] = page

        response = self._request(
            "fixtures",
            params
        )

        if not response:
            return []

        fixtures = response.get("response", [])

        logger.info(
            "API-Football returned %s fixtures.",
            len(fixtures)
        )

        return fixtures

    def get_completed_fixtures(
        self,
        team_id,
        last=20,
        season=None,
        league=None
    ):

        if not team_id:
            return []

        params = {
            "team": team_id,
            "last": last,
            "status": "FT"
        }

        if season:
            params["season"] = season

        if league:
            params["league"] = league

        response = self._request(
            "fixtures",
            params
        )

        if not response:
            return []

        return response.get("response", [])

    def get_head_to_head(
        self,
        first_team_id,
        second_team_id,
        last=10
    ):

        if not first_team_id or not second_team_id:
            return []

        params = {
            "h2h": f"{first_team_id}-{second_team_id}",
            "last": last
        }

        response = self._request(
            "fixtures",
            params
        )

        if not response:
            return []

        return response.get("response", [])

    def get_fixture_statistics(self, fixture_id):

        if not fixture_id:
            return []

        response = self._request(
            "fixtures/statistics",
            {"fixture": fixture_id}
        )

        if not response:
            return []

        return response.get("response", [])

    def get_usage(self):

        response = self._request("status")

        if not response:
            return None

        return response.get("response")

    def close(self):
        self.session.close()
