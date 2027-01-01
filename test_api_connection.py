
import logging
import sys

from football.api_football import APIFootball
from football.team_mapper import TeamMapper


logging.basicConfig(
    level=logging.INFO,
    format="%(levelname)s: %(message)s",
)


def main():
    print("\nTIPSPESA AI - API-FOOTBALL CONNECTION TEST")
    print("=" * 50)

    try:
        api = APIFootball()
    except ValueError as exc:
        print(f"Configuration error: {exc}")
        sys.exit(1)

    try:
        print("\n1. Checking API-Football account...")

        usage = api.get_usage()

        if not usage:
            print("Could not retrieve API account information.")
            sys.exit(1)

        print("API connection successful.")
        print("Account information:")

        response = usage.get("response", [])

        if isinstance(response, list):
            for item in response:
                if isinstance(item, dict):
                    account = item.get("account", {})
                    subscription = item.get("subscription", {})
                    requests = item.get("requests", {})

                    print(
                        "Account:",
                        account.get("firstname", "Available"),
                    )
                    print(
                        "Plan:",
                        subscription.get("plan", "Not specified"),
                    )
                    print(
                        "Requests used:",
                        requests.get("current", "Unknown"),
                    )
                    print(
                        "Request limit:",
                        requests.get("limit_day", "Unknown"),
                    )

        print("\n2. Testing team search...")

        mapper = TeamMapper(api=api)

        test_teams = [
            "Manchester United",
            "Arsenal",
            "Liverpool",
        ]

        for team_name in test_teams:
            result = mapper.resolve(team_name)

            print(f"\nTeam: {team_name}")
            print(f"Status: {result.get('status')}")

            if result.get("team"):
                print(
                    "Matched:",
                    result["team"].get("name"),
                )
                print(
                    "Team ID:",
                    result["team"].get("id"),
                )

            elif result.get("candidates"):
                print("Possible matches:")

                for candidate in result["candidates"][:3]:
                    print(
                        f"- {candidate.get('name')} "
                        f"(similarity: "
                        f"{candidate.get('similarity')})"
                    )

        print("\n" + "=" * 50)
        print("API CONNECTION TEST COMPLETED")

    finally:
        api.close()


if __name__ == "__main__":
    main()
