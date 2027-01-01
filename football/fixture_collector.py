
import logging
from datetime import datetime, timedelta, timezone

from football.api_football import APIFootball


logger = logging.getLogger(__name__)


class FixtureCollector:

    def __init__(
        self,
        db,
        api=None,
        cutoff_hours=6,
    ):
        self.db = db
        self.api = api or APIFootball()
        self.cutoff_hours = cutoff_hours

    @staticmethod
    def utc_now():
        return datetime.now(timezone.utc)

    @staticmethod
    def parse_datetime(value):
        if not value:
            return None

        try:
            parsed = datetime.fromisoformat(
                value.replace("Z", "+00:00")
            )

            if parsed.tzinfo is None:
                parsed = parsed.replace(
                    tzinfo=timezone.utc
                )

            return parsed.astimezone(timezone.utc)

        except (ValueError, TypeError):
            return None

    @staticmethod
    def extract_fixtures(payload):
        if isinstance(payload, list):
            return payload

        if isinstance(payload, dict):
            response = payload.get("response")

            if isinstance(response, list):
                return response

        return []

    def fetch_upcoming(self, date_from, date_to):
        """
        Fetch fixtures using API-Football's date filters.

        Dates are sent as UTC calendar dates.
        The returned timestamps are filtered independently.
        """

        fixtures = []
        current_date = date_from.date()
        final_date = date_to.date()

        while current_date <= final_date:
            date_string = current_date.isoformat()

            payload = self.api.get_fixtures(
                date=date_string,
                timezone="UTC",
            )

            daily_fixtures = self.extract_fixtures(
                payload
            )

            fixtures.extend(daily_fixtures)

            current_date += timedelta(days=1)

        return fixtures

    @staticmethod
    def normalize_fixture(item):
        if not isinstance(item, dict):
            return None

        fixture = item.get("fixture") or {}
        league = item.get("league") or {}
        teams = item.get("teams") or {}

        home = teams.get("home") or {}
        away = teams.get("away") or {}

        venue = fixture.get("venue") or {}
        status = fixture.get("status") or {}

        fixture_id = fixture.get("id")

        kickoff = FixtureCollector.parse_datetime(
            fixture.get("date")
        )

        if not fixture_id or not kickoff:
            return None

        if not home.get("id") or not away.get("id"):
            return None

        return {
            "provider": "api_football",
            "provider_fixture_id": int(fixture_id),

            "competition": {
                "provider_competition_id": league.get("id"),
                "name": league.get("name"),
                "country": league.get("country"),
                "logo": league.get("logo"),
                "competition_type": league.get("type"),
                "season": league.get("season"),
            },

            "home_team": {
                "provider_team_id": home.get("id"),
                "name": home.get("name"),
                "country": home.get("country"),
                "code": home.get("code"),
                "logo": home.get("logo"),
            },

            "away_team": {
                "provider_team_id": away.get("id"),
                "name": away.get("name"),
                "country": away.get("country"),
                "code": away.get("code"),
                "logo": away.get("logo"),
            },

            "kickoff_at": kickoff,
            "kickoff_timestamp": int(
                kickoff.timestamp()
            ),

            "venue_name": venue.get("name"),
            "venue_city": venue.get("city"),

            "round": league.get("round"),
            "season": league.get("season"),

            "status": status.get("short") or "NS",

            "is_neutral": item.get("fixture", {}).get(
                "status", {}
            ).get("neutral"),

            "raw_data": item,
        }

    def select_eligible(self, fixtures, now=None):
        """
        Keep only future fixtures starting strictly
        more than cutoff_hours from now.
        """

        now = now or self.utc_now()

        cutoff = now + timedelta(
            hours=self.cutoff_hours
        )

        eligible = []

        for item in fixtures:
            normalized = self.normalize_fixture(item)

            if not normalized:
                continue

            kickoff = normalized["kickoff_at"]

            if kickoff <= cutoff:
                continue

            if normalized["status"] != "NS":
                continue

            eligible.append(normalized)

        eligible.sort(
            key=lambda item: item["kickoff_at"]
        )

        return eligible

    def _execute(self, sql, params):
        """
        Use the existing application's database
        connection manager.
        """

        with self.db.conn.cursor() as cursor:
            cursor.execute(sql, params)

            row = cursor.fetchone()

            return row[0] if row else None

    def save_competition(self, competition):
        provider_id = competition.get(
            "provider_competition_id"
        )

        if not provider_id:
            return None

        return self._execute(
            """
            INSERT INTO tp_competitions (
                provider,
                provider_competition_id,
                name,
                country,
                logo,
                competition_type,
                current_season,
                raw_data
            )
            VALUES (
                'api_football',
                %s, %s, %s, %s, %s, %s, %s
            )
            ON CONFLICT (
                provider,
                provider_competition_id
            )
            DO UPDATE SET
                name = EXCLUDED.name,
                country = EXCLUDED.country,
                logo = EXCLUDED.logo,
                competition_type = EXCLUDED.competition_type,
                current_season = EXCLUDED.current_season,
                updated_at = NOW()
            RETURNING id
            """,
            (
                provider_id,
                competition.get("name") or "Unknown",
                competition.get("country"),
                competition.get("logo"),
                competition.get("competition_type"),
                competition.get("season"),
                competition,
            ),
        )

    def save_team(self, team):
        provider_id = team.get("provider_team_id")

        if not provider_id:
            return None

        return self._execute(
            """
            INSERT INTO tp_teams (
                provider,
                provider_team_id,
                name,
                country,
                code,
                logo,
                raw_data
            )
            VALUES (
                'api_football',
                %s, %s, %s, %s, %s, %s
            )
            ON CONFLICT (
                provider,
                provider_team_id
            )
            DO UPDATE SET
                name = EXCLUDED.name,
                country = EXCLUDED.country,
                code = EXCLUDED.code,
                logo = EXCLUDED.logo,
                updated_at = NOW()
            RETURNING id
            """,
            (
                provider_id,
                team.get("name") or "Unknown",
                team.get("country"),
                team.get("code"),
                team.get("logo"),
                team,
            ),
        )

    def save_fixture(self, fixture):
        competition_id = self.save_competition(
            fixture["competition"]
        )

        home_team_id = self.save_team(
            fixture["home_team"]
        )

        away_team_id = self.save_team(
            fixture["away_team"]
        )

        if not all([
            competition_id,
            home_team_id,
            away_team_id,
        ]):
            return None

        return self._execute(
            """
            INSERT INTO tp_fixtures (
                provider,
                provider_fixture_id,
                competition_id,
                home_team_id,
                away_team_id,
                season,
                round,
                kickoff_at,
                kickoff_timestamp,
                venue_name,
                venue_city,
                status,
                is_neutral,
                raw_data
            )
            VALUES (
                'api_football',
                %s, %s, %s, %s, %s, %s,
                %s, %s, %s, %s, %s, %s, %s
            )
            ON CONFLICT (
                provider,
                provider_fixture_id
            )
            DO UPDATE SET
                competition_id = EXCLUDED.competition_id,
                home_team_id = EXCLUDED.home_team_id,
                away_team_id = EXCLUDED.away_team_id,
                season = EXCLUDED.season,
                round = EXCLUDED.round,
                kickoff_at = EXCLUDED.kickoff_at,
                kickoff_timestamp = EXCLUDED.kickoff_timestamp,
                venue_name = EXCLUDED.venue_name,
                venue_city = EXCLUDED.venue_city,
                status = EXCLUDED.status,
                is_neutral = EXCLUDED.is_neutral,
                raw_data = EXCLUDED.raw_data,
                updated_at = NOW()
            RETURNING id
            """,
            (
                fixture["provider_fixture_id"],
                competition_id,
                home_team_id,
                away_team_id,
                fixture.get("season"),
                fixture.get("round"),
                fixture["kickoff_at"],
                fixture["kickoff_timestamp"],
                fixture.get("venue_name"),
                fixture.get("venue_city"),
                fixture.get("status", "NS"),
                fixture.get("is_neutral"),
                fixture["raw_data"],
            ),
        )

    def collect(
        self,
        days_ahead=7,
        now=None,
        save=True,
    ):
        now = now or self.utc_now()

        cutoff = now + timedelta(
            hours=self.cutoff_hours
        )

        end_date = now + timedelta(
            days=days_ahead
        )

        logger.info(
            "Collecting upcoming fixtures from API-Football"
        )

        logger.info("Current UTC time: %s", now.isoformat())
        logger.info("Minimum kickoff: %s", cutoff.isoformat())

        raw_fixtures = self.fetch_upcoming(
            now,
            end_date,
        )

        eligible = self.select_eligible(
            raw_fixtures,
            now=now,
        )

        saved = 0

        if save:
            for fixture in eligible:
                try:
                    if self.save_fixture(fixture):
                        saved += 1

                except Exception:
                    logger.exception(
                        "Failed to save fixture %s",
                        fixture["provider_fixture_id"],
                    )
                    raise

        return {
            "generated_at": now,
            "cutoff_at": cutoff,
            "fixtures_found": len(raw_fixtures),
            "fixtures_eligible": len(eligible),
            "fixtures_saved": saved,
            "fixtures": eligible,
        }
