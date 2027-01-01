
import logging
import sys

from football.api_football import APIFootball
from football.team_mapper import TeamMapper


logging.basicConfig(
    level=logging.INFO,
    format="%(levelname)s: %(message)s",
)


def main():
    print("\nTIPSPESA AI - TEAM MAPPING TEST")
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

        print("\n2. Checking saved team mappings...")

        mapper = TeamMapper(api=api)

        test_teams = [
            "Manchester United",
            "Liverpool",
            "Arsenal",
        ]

        for team_name in test_teams:
            result = mapper.resolve(team_name)

            print(f"\nTeam: {team_name}")
            print(f"Status: {result.get('status')}")

            team = result.get("team")

            if team:
                print(f"Matched name: {team.get('name')}")
                print(f"API team ID: {team.get('id')}")
                print(f"Source: {team.get('source', 'API search')}")

            else:
                print("No verified mapping.")

                for candidate in result.get("candidates", [])[:3]:
                    print(
                        f"- {candidate.get('name')} "
                        f"(ID: {candidate.get('id')}, "
                        f"similarity: {candidate.get('similarity')})"
                    )

        print("\n" + "=" * 55)
        print("TEAM MAPPING TEST COMPLETED")

    finally:
        api.close()


if __name__ == "__main__":
    main()
