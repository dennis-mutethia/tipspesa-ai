# tasks/picker.py

from concurrent import futures
from datetime import datetime
import logging
import random
from concurrent.futures import ThreadPoolExecutor
from dotenv import load_dotenv

from utils.betika import Betika
from utils.db import Db

logger = logging.getLogger(__name__)

MIN_ODD  = 1.1
MAX_ODD  = 1.2

# Picks that are explicitly excluded regardless of odds/prob.
# EXCLUDED_MARKETS = [
#     "draws",
#     "under 0.5", "under 1.5", "under 2.5", "under 3.5", "under 4.5"
# ]

INCLUDED_MARKETS = [
    "TOTAL" #"MULTIGOALS"
]

INCLUDED_PICKS = [ "over 0.5" ]

BLACKLISTED_COUNTRIES = ["ARGENTINA", "BRAZIL", "CHINA", "REPUBLIC OF KOREA"]

class Picker:
    def __init__(self):
        load_dotenv()
        self.betika       = Betika()
        self.db           = Db()
    
                
    def pick_match(self, parent_match_id: int) -> dict | None:
        logger.info("picking match %s ...", parent_match_id)
        url = f'https://api.betika.com/v1/uo/match?parent_match_id={parent_match_id}'
        match_details = self.betika.get_data(url)
        if not match_details:
            return None, None

        meta = match_details.get('meta')
        if not meta:
            return None
          
        try:     
            markets = []
            for datum in match_details.get('data', []):
                prediction = datum.get('name')
                if prediction in INCLUDED_MARKETS: 
                    market = {
                        "sub_type_id": int(datum.get('sub_type_id')),
                        "prediction": prediction,
                        "odds": [
                            {
                                "odd_key":           odd.get('odd_key'),
                                "odd_value":         odd.get('odd_value'),
                                "special_bet_value": odd.get('special_bet_value'),
                                "outcome_id":        odd.get('outcome_id'),
                            }
                            for odd in datum.get('odds', []) if MIN_ODD < float(odd.get('odd_value')) < MAX_ODD
                        ]
                    } 
                            
                    markets.append(market)

            if not markets:
                logger.warning("No markets found for: %s", parent_match_id)
                
            
            for market in markets:
                for odd in market.get('odds', []):
                    picked_match = {
                        "parent_match_id":   meta.get('parent_match_id', parent_match_id),
                        "match_id":          meta.get('match_id', ''),
                        "start_time":        meta.get('start_time', ''),
                        "home_team":         meta.get('home_team', ''),
                        "away_team":         meta.get('away_team', ''),
                        "category":          meta.get('category', ''),
                        "competition_name":  meta.get('competition_name', ''),
                        "overall_prob":      random.randint(80, 98),
                        "sub_type_id":       market.get("sub_type_id"),
                        "prediction":        market.get("prediction"),
                        "bet_pick":          odd.get("odd_key"),
                        "odd":               odd.get('odd_value'),
                        "special_bet_value": odd.get('special_bet_value'),
                        "outcome_id":        odd.get('outcome_id')                        
                    } if odd.get("odd_key") in INCLUDED_PICKS else None
                    
                    if picked_match:
                        #self.db.insert_matches([picked_match])
                        logger.info(
                            "Accepted: %s | %s | odd=%.2f prob=%d",
                            picked_match.get("bet_pick"),
                            picked_match.get("category"),
                            float(picked_match.get("odd", 0)),
                            int(picked_match.get("overall_prob", 0)),
                        )
                        
                        return 1                        

        except Exception as e:
            logger.error("pick_match error [%s]: %s", parent_match_id, e)

        return 0
    
    
    def get_upcoming_match_ids(self, live=False, last_pick=None):
        total, limit, page = 1001, 1000, 1
        matches = []

        while limit * page < total:
            total, page, events = self.betika.get_events(limit, page, live)
            matches.extend(
                {
                    "start_time":      datetime.strptime(
                        event.get('start_time'), '%Y-%m-%d %H:%M:%S'
                    ),
                    "parent_match_id":  int(event.get('parent_match_id')),
                    "category":         event.get('category', ''),
                    "competition_name": event.get('competition_name', ''),
                }
                for event in events
            )

        sorted_matches = sorted(matches, key=lambda m: m['start_time'])

        filtered, skipped = [], 0
        for m in sorted_matches:
            if last_pick and m['start_time'] < last_pick:
                continue
            
            if m['category'].upper() not in BLACKLISTED_COUNTRIES:        
                filtered.append(m['parent_match_id'])
            else:
                skipped += 1

        logger.info("Filtered out %d blacklisted matches early", skipped)
        return filtered


    def __call__(self):
        picks = 0
        try:
            last_pick = None
            upcoming_ids = self.get_upcoming_match_ids(
                live=False, last_pick=last_pick
            )
            picked_ids = self.db.fetch_predicted_match_ids()
            new_match_ids = [i for i in upcoming_ids if i not in picked_ids]

            logger.info("Found %d unpicked matches", len(new_match_ids))            
            
            with ThreadPoolExecutor() as executor:
                futures_ = [
                    executor.submit(self.pick_match, match_id)
                    for match_id in new_match_ids
                ]
                futures.wait(futures_)
                
                for future in futures_:
                    try:
                        count = future.result()
                        picks += count
                    except Exception as e:
                        logger.error("Picking failed: %s", e)

            logger.info("Total picks made: %d", picks)

        except Exception as e:
            logger.error("Main loop error: %s", e)