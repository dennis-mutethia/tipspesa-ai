# tasks/results.py

import concurrent.futures
import logging
import time
from typing import List, Optional, Tuple

from utils.betika import Betika
from utils.db import Db
from utils.helper import Helper
from utils.one_signal import OneSignal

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

    # ------------------------------------------------------------------
    # Status logic
    # ------------------------------------------------------------------

    def get_status(self, home: int, away: int, match) -> str:
        """
        Return 'LOST' if the bet is already settled as a loss, else 'WON'.
        All string comparisons are lower-cased once at the call site.
        """
        sub  = int(match.sub_type_id)
        pick = match.bet_pick.lower().strip()
        total = home + away

        # 1x2
        if sub == 1:
            outcome = int(match.outcome_id)
            if outcome == 1 and home <= away:   return "LOST"   # Home — draw/away
            if outcome == 2 and home != away:   return "LOST"   # Draw  — any GD
            if outcome == 3 and home >= away:   return "LOST"   # Away  — draw/home

        # Double chance
        elif sub == 10:
            outcome = int(match.outcome_id)
            checker = _DC_LOSS_MAP.get(outcome)
            if checker and checker(home, away):
                return "LOST"

        # Overs / Unders (goals)
        elif sub == 18:
            if _ou_lost(total, pick, _OU_THRESHOLDS):
                return "LOST"

        # Both teams to score
        elif sub == 29:
            if pick == "yes" and (home == 0 or away == 0):  return "LOST"
            if pick == "no"  and (home > 0  and away > 0):  return "LOST"

        # Corners
        elif sub == 166:
            if _ou_lost(total, pick, _CORNER_THRESHOLDS):
                return "LOST"

        return "WON"

    # ------------------------------------------------------------------
    # Per-match processing
    # ------------------------------------------------------------------

    def process_match(self, match) -> Optional[Tuple]:
        """
        Fetch live details for one match, derive status, persist, notify.
        Returns (match_id, home, away, status) or None when nothing changed.
        """
        # Skip matches already settled — no point re-fetching
        if match.status in FINALIZED:
            return None

        try:
            details = self.betika.get_match_details(match.parent_match_id, live=True)
            if not details:
                logger.debug("No details for match %s", match.match_id)
                return None

            meta         = details.get("meta", {})
            event_status = meta.get("event_status")
            match_time   = meta.get("match_time")      # e.g. "90:00"
            current_score = meta.get("current_score")  # e.g. "2:1"

            # Only process live halves with a valid score
            if not (match_time and current_score and event_status in ("1st half", "2nd half")):
                return None

            mins = int(match_time.split(":")[0])
            h_str, a_str = current_score.split(":")
            home, away = int(h_str), int(a_str)

            # Swap to corners when relevant
            if match.sub_type_id == 166:
                home = int(meta.get("home_corners", 0))
                away = int(meta.get("away_corners", 0))

            raw_status = self.get_status(home, away, match)
            pick = match.bet_pick.lower().strip()

            if mins >= 90:
                # Full time — result is final regardless of market
                status = raw_status
            elif raw_status == "LOST":
                # A loss before 90' is never final (score can't go backwards)
                status = f"{mins} mins"
            elif raw_status == "WON" and ("over" in pick or pick == "yes"):
                # Over/BTTS-yes already guaranteed — goals only increase
                status = "WON"
            else:
                # All other WONs (1x2, draw, under, no) must wait for FT
                status = f"{mins} mins"

            self.db.update_match_results(match.match_id, home, away, status)
            logger.info(
                "%s vs %s [%s] %d:%d → %s",
                match.home_team, match.away_team, match.bet_pick, home, away, status,
            )

            # Push notification — only once when a match transitions to WON
            # if status == "WON" and match.status != "WON":
            #     self._notify_won(match, home, away)

            return match.match_id, home, away, status

        except Exception:
            logger.exception("Error processing match %s", match.match_id)
            return None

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
        results = []
        with concurrent.futures.ThreadPoolExecutor(max_workers=MAX_WORKERS) as pool:
            future_to_match = {
                pool.submit(self.process_match, m): m for m in matches
            }
            for future in concurrent.futures.as_completed(future_to_match):
                try:
                    result = future.result()
                    if result is not None:
                        results.append(result)
                except Exception:
                    m = future_to_match[future]
                    logger.exception("Unhandled error for match %s", m.match_id)

        return results

    # ------------------------------------------------------------------
    # Entry point (called by the async task scheduler)
    # ------------------------------------------------------------------

    def __call__(self) -> None:
        # Fetch only unsettled matches — avoids reprocessing WON/LOST rows
        matches = self.helper.fetch_matches(
            day='', 
            comparator='=',
            status="AND kickoff BETWEEN CURRENT_TIMESTAMP - INTERVAL '2 HOURS' AND CURRENT_TIMESTAMP", #only matches in play
            limit=1000,
        )
        logger.info("Fetched %d active matches to process", len(matches))
        
        if matches:
            results = self.execute(matches)
            logger.info("Updated %d matches this run", len(results))
        else:
            logger.info("Sleeping for %d minutes", 60)
            time.sleep(60*60)