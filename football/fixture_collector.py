
import json
import logging
from datetime import datetime, timedelta, timezone

from sqlalchemy import text

from football.api_football import APIFootball


logger = logging.getLogger(__name__)


class FixtureCollector:

    PROVIDER = "api_football"
    CUTOFF_HOURS = 6

    def __init__(self, db, api=None, cutoff_hours=6):
        self.db = db
        self.api = api or APIFootball()
        self.cutoff_hours = cutoff_hours

    @staticmethod
    def utc_datetime(value):
        if isinstance(value, datetime):
            if value.tzinfo is None:
                return value.replace(tzinfo=timezone.utc)
            return value.astimezone(timezone.utc)

        if isinstance(value, str):
            parsed = datetime.fromisoformat(
                value.replace("Z", "+00:00")
            )

            if parsed.tzinfo is None:
                return parsed.replace(tzinfo=timezone.utc)

            return parsed.astimezone(timezone.utc)

        raise ValueError("Invalid datetime value")

    def normalize_fixture(self, raw):
        fixture_data = raw.get("fixture") or {}
        league_data = raw.get("league") or {}
        teams_data = raw.get("teams") or {}

        home = teams_data.get("home") or {}
        away = teams_data.get("away") or {}

        kickoff_value = fixture_data.get("date")

        if not kickoff_value:
            return None

        kickoff = self.utc_datetime(kickoff_value)

        fixture_id = fixture_data.get("id")
        competition_id = league_data.get("id")
        home_id = home.get("id")
        away_id = away.get("id")

        if not fixture_id or not competition_id:
            return None

        if not home_id or not away_id:
            return None

        if home_id == away_id:
            return None

        return {
            "provider_fixture_id": fixture_id,
            "competition_provider_id": competition_id,
            "competition_name": league_data.get("name")
            or "Unknown Competition",
            "competition_country": league_data.get("country"),
            "competition_logo": league_data.get("logo"),
            "competition_type": league_data.get("type"),
            "season": league_data.get("season"),

            "home_provider_id": home_id,
            "home_name": home.get("name") or "Unknown Home Team",
            "home_country": None,
            "home_code": home.get("code"),
            "home_logo": home.get("logo"),

            "away_provider_id": away_id,
            "away_name": away.get("name") or "Unknown Away Team",
            "away_country": None,
            "away_code": away.get("code"),
            "away_logo": away.get("logo"),

            "kickoff_at": kickoff,
            "kickoff_timestamp": fixture_data.get("timestamp")
            or int(kickoff.timestamp()),

            "venue_name": (fixture_data.get("venue") or {}).get("name"),
            "venue_city": (fixture_data.get("venue") or {}).get("city"),

            "status": (fixture_data.get("status") or {}).get("short")
            or "NS",

            "round": league_data.get("round"),
            "raw_data": raw
        }

    def fetch_upcoming(self, date_from, date_to):
        response = self.api.get_fixtures(
            date_from=date_from,
            date_to=date_to,
            timezone="UTC"
        )

        return response or []

    def select_eligible(self, fixtures, now=None):
        now = self.utc_datetime(
            now or datetime.now(timezone.utc)
        )

        cutoff = now + timedelta(hours=self.cutoff_hours)

        eligible = []

        for raw in fixtures:
            fixture = self.normalize_fixture(raw)

            if not fixture:
                continue

            if fixture["status"] != "NS":
                continue

            if fixture["kickoff_at"] <= cutoff:
                continue

            eligible.append(fixture)

        eligible.sort(
            key=lambda item: item["kickoff_at"]
        )

        return eligible

    def save_competition(self, fixture):
        query = text("""
            INSERT INTO tp_competitions (
                provider,
                provider_competition_id,
                name,
                country,
                logo,
                competition_type,
                current_season,
                raw_data,
                updated_at
            )
            VALUES (
                :provider,
                :provider_competition_id,
                :name,
                :country,
                :logo,
                :competition_type,
                :current_season,
                CAST(:raw_data AS JSONB),
                NOW()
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
                raw_data = EXCLUDED.raw_data,
                updated_at = NOW()
            RETURNING id
        """)

        with self.db.engine.begin() as conn:
            result = conn.execute(query, {
                "provider": self.PROVIDER,
                "provider_competition_id":
                    fixture["competition_provider_id"],
                "name": fixture["competition_name"],
                "country": fixture["competition_country"],
                "logo": fixture["competition_logo"],
                "competition_type": fixture["competition_type"],
                "current_season": fixture["season"],
                "raw_data": json.dumps({
                    "id": fixture["competition_provider_id"],
                    "name": fixture["competition_name"],
                    "country": fixture["competition_country"],
                    "season": fixture["season"]
                })
            })

            return result.scalar_one()

    def save_team(
        self,
        provider_team_id,
        name,
        country=None,
        code=None,
        logo=None
    ):
        query = text("""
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
                :provider,
                :provider_team_id,
                :name,
                :country,
                :code,
                :logo,
                CAST(:raw_data AS JSONB)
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
                raw_data = EXCLUDED.raw_data
            RETURNING id
        """)

        with self.db.engine.begin() as conn:
            result = conn.execute(query, {
                "provider": self.PROVIDER,
                "provider_team_id": provider_team_id,
                "name": name,
                "country": country,
                "code": code,
                "logo": logo,
                "raw_data": json.dumps({
                    "id": provider_team_id,
                    "name": name,
                    "code": code,
                    "logo": logo
                })
            })

            return result.scalar_one()

    def save_fixture(self, fixture):
        competition_id = self.save_competition(fixture)

        home_team_id = self.save_team(
            fixture["home_provider_id"],
            fixture["home_name"],
            fixture["home_country"],
            fixture["home_code"],
            fixture["home_logo"]
        )

        away_team_id = self.save_team(
            fixture["away_provider_id"],
            fixture["away_name"],
            fixture["away_country"],
            fixture["away_code"],
            fixture["away_logo"]
        )

        query = text("""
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
                raw_data,
                updated_at
            )
            VALUES (
                :provider,
                :provider_fixture_id,
                :competition_id,
                :home_team_id,
                :away_team_id,
                :season,
                :round,
                :kickoff_at,
                :kickoff_timestamp,
                :venue_name,
                :venue_city,
                :status,
                CAST(:raw_data AS JSONB),
                NOW()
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
                raw_data = EXCLUDED.raw_data,
                updated_at = NOW()
            RETURNING id
        """)

        with self.db.engine.begin() as conn:
            result = conn.execute(query, {
                "provider": self.PROVIDER,
                "provider_fixture_id":
                    fixture["provider_fixture_id"],
                "competition_id": competition_id,
                "home_team_id": home_team_id,
                "away_team_id": away_team_id,
                "season": fixture["season"],
                "round": fixture["round"],
                "kickoff_at": fixture["kickoff_at"],
                "kickoff_timestamp": fixture["kickoff_timestamp"],
                "venue_name": fixture["venue_name"],
                "venue_city": fixture["venue_city"],
                "status": fixture["status"],
                "raw_data": json.dumps(fixture["raw_data"])
            })

            return result.scalar_one()

    def collect(self, days_ahead=7, now=None, save=True):
        now = self.utc_datetime(
            now or datetime.now(timezone.utc)
        )

        date_from = now.date().isoformat()

        date_to = (
            now.date() + timedelta(days=days_ahead)
        ).isoformat()

        logger.info(
            "Collecting API-Football fixtures from %s to %s",
            date_from,
            date_to
        )

        raw_fixtures = self.fetch_upcoming(
            date_from,
            date_to
        )

        eligible = self.select_eligible(
            raw_fixtures,
            now=now
        )

        saved = 0
        failed = 0

        if save:
            # Save all valid fixtures returned by the provider.
            # Only eligible fixtures are passed to prediction.
            for raw in raw_fixtures:
                fixture = self.normalize_fixture(raw)

                if not fixture:
                    continue

                try:
                    self.save_fixture(fixture)
                    saved += 1

                except Exception:
                    failed += 1
                    logger.exception(
                        "Failed saving fixture %s",
                        fixture["provider_fixture_id"]
                    )

        return {
            "fixtures_found": len(raw_fixtures),
            "fixtures_eligible": len(eligible),
            "fixtures_saved": saved,
            "fixtures_failed": failed,
            "fixtures": eligible
        }
