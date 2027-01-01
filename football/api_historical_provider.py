
import logging

from football.api_football import APIFootball
from football.team_mapper import TeamMapper


logger = logging.getLogger(__name__)


class APIHistoricalProvider:

    def __init__(self, api=None, mapper=None):

        self.api = api or APIFootball()

        self.mapper = mapper or TeamMapper(
            api=self.api
        )

    @staticmethod
    def _normalise_fixture(fixture):

        if not isinstance(fixture, dict):
            return None

        teams = fixture.get("teams") or {}
        goals = fixture.get("goals") or {}
        league = fixture.get("league") or {}
        fixture_info = fixture.get("fixture") or {}

        home = teams.get("home") or {}
        away = teams.get("away") or {}

        if not home.get("name") or not away.get("name"):
            return None

        # Only use completed matches with a valid full-time score.
        status = (
            fixture_info.get("status") or {}
        ).get("short")

        if status != "FT":
            return None

        home_score = goals.get("home")
        away_score = goals.get("away")

        if home_score is None or away_score is None:
            return None

        try:
            home_score = int(home_score)
            away_score = int(away_score)
        except (TypeError, ValueError):
            return None

        if home_score < 0 or away_score < 0:
            return None

        return {
            "home_team": home["name"],
            "away_team": away["name"],
            "home_score": home_score,
            "away_score": away_score,
            "date": fixture_info.get("date"),
            "competition": league.get("name"),
            "competition_id": league.get("id"),
            "season": league.get("season"),
            "api_fixture_id": fixture_info.get("id"),
            "source": "API-Football"
        }

    def get_team_history(
        self,
        team_name,
        country=None,
        last=20
    ):

        mapping = self.mapper.resolve(
            team_name,
            country=country
        )

        if mapping.get("status") != "matched":
            logger.warning(
                "Team needs mapping review: %s",
                team_name
            )

            return {
                "status": mapping.get("status"),
                "team": team_name,
                "matches": [],
                "candidates": mapping.get("candidates", [])
            }

        team_id = mapping["team"]["api_football_id"]

        fixtures = self.api.get_completed_fixtures(
            team_id=team_id,
            last=last
        )

        matches = []

        for fixture in fixtures:

            normalised = self._normalise_fixture(
                fixture
            )

            if normalised:
                matches.append(normalised)

        return {
            "status": "success",
            "team": team_name,
            "api_team_id": team_id,
            "matches": matches
        }

    def get_fixture_history(
        self,
        home_team,
        away_team,
        country=None,
        last=20,
        head_to_head_last=10
    ):

        home_history = self.get_team_history(
            home_team,
            country=country,
            last=last
        )

        away_history = self.get_team_history(
            away_team,
            country=country,
            last=last
        )

        if (
            home_history["status"] != "success"
            or away_history["status"] != "success"
        ):
            return {
                "status": "mapping_required",
                "home_history": home_history,
                "away_history": away_history,
                "matches": []
            }

        home_id = home_history["api_team_id"]
        away_id = away_history["api_team_id"]

        h2h_fixtures = self.api.get_head_to_head(
            home_id,
            away_id,
            last=head_to_head_last
        )

        combined = {}

        for match in (
            home_history["matches"]
            + away_history["matches"]
        ):

            fixture_id = match.get("api_fixture_id")

            if fixture_id is not None:
                combined[fixture_id] = match

        for fixture in h2h_fixtures:

            match = self._normalise_fixture(fixture)

            if not match:
                continue

            fixture_id = match.get("api_fixture_id")

            if fixture_id is not None:
                combined[fixture_id] = match

        matches = list(combined.values())

        matches.sort(
            key=lambda item: item.get("date") or "",
            reverse=True
        )

        return {
            "status": "success",
            "home_team": home_team,
            "away_team": away_team,
            "home_api_team_id": home_id,
            "away_api_team_id": away_id,
            "matches": matches,
            "home_matches_loaded": len(
                home_history["matches"]
            ),
            "away_matches_loaded": len(
                away_history["matches"]
            ),
            "head_to_head_matches_loaded": len(
                h2h_fixtures
            )
        }
