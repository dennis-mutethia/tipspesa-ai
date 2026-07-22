# tasks/results.py

import logging
import time

from utils.betika import Betika
from utils.db import Db
from utils.helper import Helper
from utils.sportybet_client import SportybetClient

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Main class
# ---------------------------------------------------------------------------

class Results:
    def __init__(self):
        self.betika   = Betika()
        self.helper   = Helper()
        self.db       = Db()

    # ------------------------------------------------------------------
    # Entry point (called by the async task scheduler)
    # ------------------------------------------------------------------

    def __call__(self) -> None:
        # Fetch only unsettled matches — avoids reprocessing WON/LOST rows
        matches = self.helper.fetch_matches(
            day='-1', 
            comparator='>=',
            status="""
                AND kickoff > CURRENT_TIMESTAMP - INTERVAL '24 hour' 
                AND kickoff < CURRENT_TIMESTAMP
                AND (status NOT IN ('WON', 'LOST') OR status IS NULL)
            """, #only matches in play
            limit=1000,
        )
        logger.info("Fetched %d active matches to process", len(matches))
        
        if matches:         
            results = SportybetClient().get_results(matches)  # ← fetch all results first to minimize API calls
            for match in results:
                self.db.update_match_results(match.get("parent_match_id"), match.get("home"), match.get("away"), match.get("status"))
                logger.info(
                    "Updated match: %s vs %s [%s] %s:%s → %s",
                    match.get("home_team"), match.get("away_team"), match.get("bet_pick"), match.get("home"), match.get("away"), match.get("status"),
                )  
                
            self.db.update_match_results_multigoals()      
            
        else:
            logger.info("Sleeping for %d minutes", 60)
            time.sleep(60*60)