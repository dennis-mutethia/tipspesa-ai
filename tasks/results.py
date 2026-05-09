# tasks/results.py

import concurrent.futures
import logging
import time
from typing import List, Optional, Tuple

from utils.betika import Betika
from utils.db import Db
from utils.helper import Helper
from utils.one_signal import OneSignal
from utils.sportybet_client import SportybetClient

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

MAX_WORKERS = 20          # Cap thread pool — tune to your API rate-limit
FINALIZED   = {"WON", "LOST"}

# sub_type_id → set of outcome_ids that represent a LOSS for that market
_1X2_LOSS_MAP = {
    1: {2},   # Home win picked → draw or away wins = loss
    2: {1, 3},# Draw picked → any goal difference = loss
    3: {2},   # Away win picked → draw or home wins = loss
}

# Double-chance outcome_ids that mean LOST for each pick
_DC_LOSS_MAP = {
    9:  lambda h, a: h < a,   # 1X — away win = loss
    10: lambda h, a: h == a,  # 12 — draw = loss
    11: lambda h, a: h > a,   # X2 — home win = loss
}

# Over/under thresholds: bet_pick → (direction, threshold)
_OU_THRESHOLDS = {
    "over 0.5":  ("over",  0.5),
    "over 1.5":  ("over",  1.5),
    "over 2.5":  ("over",  2.5),
    "over 3.5":  ("over",  3.5),
    "under 2.5": ("under", 2.5),
    "under 3.5": ("under", 3.5),
    "under 4.5": ("under", 4.5),
    "under 5.5": ("under", 5.5),
}

_CORNER_THRESHOLDS = {
    "over 6.5":  ("over",  6.5),
    "over 7.5":  ("over",  7.5),
    "over 8.5":  ("over",  8.5),
    "under 9.5": ("under", 9.5),
    "under 10.5":("under", 10.5),
    "under 11.5":("under", 11.5),
}


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _ou_lost(total: int, pick: str, table: dict) -> bool:
    """Return True if an over/under bet is already lost."""
    entry = table.get(pick.lower())
    if not entry:
        return False
    direction, threshold = entry
    if direction == "over":
        return total < threshold
    return total > threshold


# ---------------------------------------------------------------------------
# Main class
# ---------------------------------------------------------------------------

class Results:
    def __init__(self):
        # Shared across threads — ensure Betika / Db are thread-safe
        # (use connection pools inside those classes, not per-call connections)
        self.betika   = Betika()
        self.helper   = Helper()
        self.db       = Db()
        self.onesignal = OneSignal()

  
    def _notify_won(self, match, home: int, away: int) -> None:
        """Fire-and-forget push notification for a newly won prediction."""
        try:
            self.onesignal.send_push_notification(
                heading="🎉 Predicted Match WON! 🎉",
                message=(
                    f"{match.home_team} vs {match.away_team} "
                    f":: {home}-{away} ({match.bet_pick})"
                ),
                image="https://tipspesa.vercel.app/static/prediction-won.jpg",
            )
        except Exception:
            logger.exception("Failed to send push notification for match %s", match.match_id)

    # ------------------------------------------------------------------
    # Batch execution
    # ------------------------------------------------------------------

    def execute(self, matches) -> List[Tuple]:
        """Process all matches concurrently; return settled results."""
        outcomes = SportybetClient().get_results(matches)  # ← fetch all results first to minimize API calls
        for match in outcomes:
            self.db.update_match_results(match.get("parent_match_id"), match.get("home"), match.get("away"), match.get("status"))
            logger.info(
                "Updated match: %s vs %s [%s] %s:%s → %s",
                match.get("home_team"), match.get("away_team"), match.get("bet_pick"), match.get("home"), match.get("away"), match.get("status"),
            )        

    # ------------------------------------------------------------------
    # Entry point (called by the async task scheduler)
    # ------------------------------------------------------------------

    def __call__(self) -> None:
        # Fetch only unsettled matches — avoids reprocessing WON/LOST rows
        matches = self.helper.fetch_matches(
            day='', 
            comparator='=',
            status="AND kickoff::date = CURRENT_DATE AND (status IS NULL OR status NOT IN ('WON', 'LOST'))", #only matches in play
            limit=1000,
        )
        logger.info("Fetched %d active matches to process", len(matches))
        
        if matches:
            self.execute(matches)
        else:
            logger.info("Sleeping for %d minutes", 60)
            time.sleep(60*60)