
import json
import logging

from datetime import datetime, timedelta, timezone

from football.api_football import APIFootball


logger = logging.getLogger(__name__)


class FixtureCollector:

    PROVIDER = "api_football"

    def __init__(
        self,
        db,
        api=None,
        cutoff_hours=6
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

        if isinstance(value, datetime):

            if value.tzinfo is None:
                return value.replace(
                    tzinfo=timezone.utc
                )

            return value.astimezone(timezone.utc)

        try:
            parsed = datetime.fromisoformat(
                str(value).replace("Z", "+00:00")
            )

            if parsed.tzinfo is None:
                parsed = parsed.replace(
                    tzinfo=timezone.utc
                )

            return parsed.astimezone(timezone.utc)

        except (ValueError, TypeError):
            return None

    @staticmethod
    def extract_fixtures(response):

        if isinstance(response, dict):
            return response.get("response", [])

        if isinstance(response, list):
            return response

        return []

    def normalize_fixture(self, item):

        fixture = item.get("fixture") or {}
        league = item.get("league") or {}
        teams = item.get("teams") or {}

        home = teams.get("home") or {}
        away = teams.get("away") or {}

        kickoff = self.parse_datetime(
            fixture.get("date")
        )

        if not kickoff:

            timestamp = fixture.get("timestamp")

            if timestamp:
                kickoff = datetime.fromtimestamp(
                    int(timestamp),
                    tz=timezone.utc
                )

        if not kickoff:
            return None

        fixture_id = fixture.get("id")
        competition_id = league.get("id")
        home_id = home.get("id")
        away_id = away.get("id")

        if not all([
            fixture_id,
            competition_id,
            home_id,
            away_id
        ]):
            return None

        status = fixture.get("status") or {}
        venue = fixture.get("venue") or {}
        goals = item.get("goals") or {}

        return {
            "provider_fixture_id": fixture_id,
            "provider_competition_id": competition_id,
            "provider_home_team_id": home_id,
            "provider_away_team_id": away_id,

            "competition_name": (
                league.get("name") or "Unknown Competition"
            ),
            "competition_country": league.get("country"),
            "competition_logo": league.get("logo"),
            "season": league.get("season"),
            "round": league.get("round"),

            "home_name": home.get("name") or "Unknown Home Team",
            "home_country": None,
            "home_code": home.get("code"),
            "home_logo": home.get("logo"),

            "away_name": away.get("name") or "Unknown Away Team",
            "away_country": None,
            "away_code": away.get("code"),
            "away_logo": away.get("logo"),

            "kickoff_at": kickoff,
            "kickoff_timestamp": int(
                kickoff.timestamp()
            ),

            "venue_name": venue.get("name"),
            "venue_city": venue.get("city"),

            "status": status.get("short") or "NS",

            "home_score": goals.get("home"),
            "away_score": goals.get("away"),

            "raw_data": item
        }

    def fetch_upcoming(
        self,
        date_from,
        date_to
    ):

        logger.info(
            "Fetching fixtures from %s to %s UTC",
            date_from,
            date_to
        )

        response = self.api.get_fixtures(
            date_from=date_from,
            date_to=date_to,
            timezone="UTC"
        )

        return self.extract_fixtures(response)

    def select_eligible(
        self,
        fixtures,
        now=None
    ):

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

        return eligible, cutoff

    def save_competition(self, fixture):

        with self.db.conn.cursor() as cursor:

            cursor.execute(
                """
                INSERT INTO tp_competitions (
                    provider,
                    provider_competition_id,
                    name,
                    country,
                    logo,
                    current_season,
                    raw_data
                )
                VALUES (
                    %s, %s, %s, %s, %s, %s, %s::jsonb
                )
                ON CONFLICT (
                    provider,
                    provider_competition_id
                )
                DO UPDATE SET
                    name = EXCLUDED.name,
                    country = EXCLUDED.country,
                    logo = EXCLUDED.logo,
                    current_season = EXCLUDED.current_season,
                    raw_data = EXCLUDED.raw_data,
                    updated_at = NOW()
                RETURNING id
                """,
                (
                    self.PROVIDER,
                    fixture["provider_competition_id"],
                    fixture["competition_name"],
                    fixture["competition_country"],
                    fixture["competition_logo"],
                    fixture["season"],
                    json.dumps({
                        "name": fixture["competition_name"],
                        "country": fixture["competition_country"],
                        "logo": fixture["competition_logo"],
                        "season": fixture["season"]
                    })
                )
            )

            return cursor.fetchone()[0]

    def save_team(
        self,
        provider_team_id,
        name,
        country,
        code,
        logo
    ):

        with self.db.conn.cursor() as cursor:

            cursor.execute(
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
                    %s, %s, %s, %s, %s, %s, %s::jsonb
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
                    raw_data = EXCLUDED.raw_data,
                    updated_at = NOW()
                RETURNING id
                """,
                (
                    self.PROVIDER,
                    provider_team_id,
                    name,
                    country,
                    code,
                    logo,
                    json.dumps({
                        "name": name,
                        "country": country,
                        "code": code,
                        "logo": logo
                    })
                )
            )

            return cursor.fetchone()[0]

    def save_fixture(self, fixture):

        competition_db_id = self.save_competition(
            fixture
        )

        home_db_id = self.save_team(
            fixture["provider_home_team_id"],
            fixture["home_name"],
            fixture["home_country"],
            fixture["home_code"],
            fixture["home_logo"]
        )

        away_db_id = self.save_team(
            fixture["provider_away_team_id"],
            fixture["away_name"],
            fixture["away_country"],
            fixture["away_code"],
            fixture["away_logo"]
        )

        with self.db.conn.cursor() as cursor:

            cursor.execute(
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
                    home_score,
                    away_score,
                    raw_data
                )
                VALUES (
                    %s, %s, %s, %s, %s, %s, %s,
                    %s, %s, %s, %s, %s, %s, %s, %s::jsonb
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
                    home_score = EXCLUDED.home_score,
                    away_score = EXCLUDED.away_score,
                    raw_data = EXCLUDED.raw_data,
                    updated_at = NOW()
                RETURNING id
                """,
                (
                    self.PROVIDER,
                    fixture["provider_fixture_id"],
                    competition_db_id,
                    home_db_id,
                    away_db_id,
                    fixture["season"],
                    fixture["round"],
                    fixture["kickoff_at"],
                    fixture["kickoff_timestamp"],
                    fixture["venue_name"],
                    fixture["venue_city"],
                    fixture["status"],
                    fixture["home_score"],
                    fixture["away_score"],
                    json.dumps(fixture["raw_data"])
                )
            )

            return cursor.fetchone()[0]

    def collect(
        self,
        days_ahead=7,
        now=None,
        save=True
    ):

        now = now or self.utc_now()

        if now.tzinfo is None:
            now = now.replace(
                tzinfo=timezone.utc
            )
        else:
            now = now.astimezone(
                timezone.utc
            )

        date_from = now.date()

        date_to = (
            now + timedelta(days=days_ahead)
        ).date()

        raw_fixtures = self.fetch_upcoming(
            date_from.isoformat(),
            date_to.isoformat()
        )

        eligible, cutoff = self.select_eligible(
            raw_fixtures,
            now=now
        )

        saved_count = 0
        failed_count = 0

        if save:

            for fixture in eligible:

                try:
                    self.save_fixture(fixture)
                    saved_count += 1

                except Exception:

                    failed_count += 1

                    logger.exception(
                        "Failed to save fixture %s",
                        fixture["provider_fixture_id"]
                    )

        result = {
            "provider": self.PROVIDER,
            "checked_at": now.isoformat(),
            "cutoff_at": cutoff.isoformat(),
            "cutoff_hours": self.cutoff_hours,
            "date_from": date_from.isoformat(),
            "date_to": date_to.isoformat(),
            "fetched_count": len(raw_fixtures),
            "eligible_count": len(eligible),
            "saved_count": saved_count,
            "failed_count": failed_count,
            "fixtures": eligible
        }

        logger.info(
            "Fixture collection complete: "
            "fetched=%s eligible=%s saved=%s failed=%s",
            result["fetched_count"],
            result["eligible_count"],
            saved_count,
            failed_count
        )

        return result
