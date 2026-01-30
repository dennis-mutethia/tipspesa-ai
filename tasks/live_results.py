
import concurrent.futures
import logging
from typing import Tuple
from utils.betika import Betika
from utils.db import Db


logger = logging.getLogger(__name__)

class LiveResults():
    def __init__(self):
        self.betika = Betika()
        self.db = Db()

    def process_match(self, match: object) -> Tuple[int, int, int, str, str]:
        """
        Process a single match: fetch details, calculate status, and update DB.
        Returns (match_id, home_score, away_score, bet_pick, status) for logging.
        """
        match_id = match['id']
        bet_pick = match['bet_pick']
        
        try:            
            match_details = self.betika.get_match_details(match_id, live=True)
            if not match_details:
                logger.info('No match details for match %s', match_id)
                return match_id, None, None, 'No match details'

            meta = match_details.get("meta", {}) 
            scores = meta.get('set_score', [])
            if scores:
                ht_score = scores[0].get('score').split(':')
                home_score, away_score = int(ht_score[0]), int(ht_score[1])  
                minutes = int(meta.get("match_time").split(':')[0])
                status = None
                
                if meta.get("event_status") == "Halftime" or minutes>45:
                    goals = home_score + away_score
                    status = 'WON' if bet_pick == 'under 0.5' and goals < 1 else 'WON' if bet_pick == 'under 1.5' and goals < 2 else 'LOST'
                    
                logger.info("%s vs %s :: %s' :: %s-%s :: %s :: %s",meta.get("home_team"), meta.get("away_team"), minutes, home_score, away_score, bet_pick, status)
                                                
                self.db.update_event_results(match_id, home_score, away_score, status)
            
        except Exception as e:
            logger.error('Error processing match %s: %s', match_id, e)
        
    
    def __call__(self):      
        open_matches = self.db.get_open_events()
          
        # Parallel process matches
        with concurrent.futures.ThreadPoolExecutor() as executor:
            threads = [
                executor.submit(self.process_match, match) for match in open_matches
            ]

            # Wait for all threads to finish
            concurrent.futures.wait(threads)
        
        
                