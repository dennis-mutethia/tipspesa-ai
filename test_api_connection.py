
import logging
import sys

from football.api_football import APIFootball
from football.team_mapper import TeamMapper


logging.basicConfig(
    level=logging.INFO,
    format="%(levelname)s: %(message)s",
)


def extract_fixtures(payload):
    if isinstance(payload, list):
        return payload

    if isinstance(payload, dict):
        response = payload.get("response")

        if isinstance(response, list):
            return response

        data = payload.get("data")

        if isinstance(data, list):
            return data

    return []


def main():
    print("\nTIPSPESA AI - HISTORICAL DATA TEST")
    print("=" * 55)

    try:
        api = APIFootball()
    except ValueError as exc:
        print(f"Configuration error: {exc}")
        sys.exit(1)

    try:
        print("\n1. Checking API-Football connection...")

        usage = api.get_usage()

        if usage is None:
            print("API connection failed.")
            sys.exit(1)

        print("API connection successful.")

        mapper = TeamMapper(api=api)

        teams_to_test = [
            "Manchester United",
            "Liverpool",
        ]

        print("\n2. Retrieving historical fixtures...")

        for team_name in teams_to_test:
            print("\n" + "-" * 55)
            print(f"Team: {team_name}")

            mapping = mapper.resolve(team_name)

            if mapping.get("status") != "matched":
                print("Team mapping not verified. Skipping.")
                continue

            team = mapping["team"]
            team_id = team["id"]

            print(f"Verified API team ID: {team_id}")

            try:
                payload = api.get_completed_fixtures(
                    team_id=team_id,
                    last=5,
                )

                fixtures = extract_fixtures(payload)

                print(f"Fixtures returned: {len(fixtures)}")

                if not fixtures:
                    print("No completed fixtures returned.")
                    print("Raw response:")
                    print(payload)
                    continue

                for fixture in fixtures[:5]:
                    if not isinstance(fixture, dict):
                        continue

                    teams = fixture.get("teams") or {}
                    goals = fixture.get("goals") or {}
                    fixture_info = fixture.get("fixture") or {}

                    home = teams.get("home") or {}
                    away = teams.get("away") or {}

                    status = fixture_info.get("status") or {}

                    print(
                        f"- {home.get('name', 'Unknown')} "
                        f"{goals.get('home')} - "
                        f"{goals.get('away')} "
                        f"{away.get('name', 'Unknown')}"
                    )

                    print(
                        f"  Date: {fixture_info.get('date')}"
                        f" | Status: {status.get('short')}"
                    )

            except Exception as exc:
                print(f"Historical retrieval failed: {exc}")

        print("\n" + "=" * 55)
        print("HISTORICAL DATA TEST COMPLETED")

    finally:
        api.close()


if __name__ == "__main__":
    main()
