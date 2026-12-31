
import json

from utils.betika import Betika

betika = Betika()

total, next_page, events = betika.get_events(
    limit=5,
    page=1,
    live=False
)

if not events:
    print("No upcoming fixtures found.")
else:

    event = events[0]

    details = betika.get_match_details(
        event["parent_match_id"],
        live=False
    )

    print(json.dumps(details, indent=2))
