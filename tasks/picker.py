# tasks/picker.py

import logging
import random
from concurrent import futures
from datetime import datetime

from dotenv import load_dotenv

from utils.betika import Betika
from utils.db import Db


logger = logging.getLogger(__name__)

MIN_ODD  = 1.03
MAX_ODD  = 1.10

# Picks that are explicitly excluded regardless of odds/prob.
# EXCLUDED_MARKETS = [
#     "draws",
#     "under 0.5", "under 1.5", "under 2.5", "under 3.5", "under 4.5"
# ]

INCLUDED_MARKETS = [
    "TOTAL" #"MULTIGOALS"
]

INCLUDED_PICKS = [ "over 0.5" ]

BLACKLISTED_COUNTRIES = ["ARGENTINA", "BRAZIL", "CHINA", "REPUBLIC OF KOREA", "KENYA"]

class Picker:
    def __init__(self):
        load_dotenv()
        self.betika       = Betika()
        self.db           = Db()
    
    
    def filter_match(self, match_details: dict, market: str, pick: str, max_odd: float, min_odd: float=1.05):
        meta = match_details.get('meta')  
        try:           
            for datum in match_details.get('data', []):
                if datum.get('name') == market: 
                    for odd in datum.get('odds', []):
                        if odd.get('odd_key') == pick and min_odd < float(odd.get('odd_value')) < max_odd:
                            return {
                                "odd_key":           odd.get('odd_key'),
                                "odd_value":         odd.get('odd_value'),
                                "special_bet_value": odd.get('special_bet_value'),
                                "outcome_id":        odd.get('outcome_id'),
                            }     

        except Exception as e:
            logger.error("duo_analyst error [%s vs %s]: %s", meta.get('home_team'), meta.get('away_team'), e)
        
        return None
     
                
    def pick_match(self, parent_match_id: int) -> dict | None:
        logger.info("picking match %s ...", parent_match_id)
        url = f'https://api.betika.com/v1/uo/match?parent_match_id={parent_match_id}'
        match_details = self.betika.get_data(url)
        if not match_details:
            return 0

        meta = match_details.get('meta')
        if not meta:
            return 0        
        
        try:            
            picked_odd = None
            #if self.filter_match(match_details, market="MULTIGOALS", pick="3-6", max_odd=1.6):
                #picked_odd = self.filter_match(match_details, market="TOTAL", pick="over 1.5", max_odd=1.3)                
            if self.filter_match(match_details, market="MULTIGOALS", pick="1-4", max_odd=1.3, min_odd=1.0):
                picked_odd = self.filter_match(match_details, market="TOTAL", pick="over 0.5", max_odd=1.2, min_odd=1.0)               
                
            if picked_odd and float(picked_odd.get('odd_value')) <= MAX_ODD:                
                picked_match = {
                    "parent_match_id":   meta.get('parent_match_id'),
                    "match_id":          meta.get('match_id', ''),
                    "start_time":        meta.get('start_time', ''),
                    "home_team":         meta.get('home_team', ''),
                    "away_team":         meta.get('away_team', ''),
                    "category":          meta.get('category', ''),
                    "competition_name":  meta.get('competition_name', ''),
                    "overall_prob":      random.randint(80, 98),
                    "sub_type_id":       18,
                    "prediction":        "TOTAL",
                    "bet_pick":          "over 1.5", #picked_odd.get("odd_key"),
                    "odd":            float(picked_odd.get('odd_value'))+(0.35 if float(picked_odd.get('odd_value')) > 1.06 else 0.23 if float(picked_odd.get('odd_value')) > 1.03 else 0.15),
                    "special_bet_value": "total=1.5", #picked_odd.get('special_bet_value'),
                    "outcome_id":        picked_odd.get('outcome_id')                        
                } 
                
                self.db.insert_matches([picked_match])
                logger.info(
                    "Accepted: %s vs %s | %s | odd=%.2f prob=%d",
                    picked_match.get("home_team"),
                    picked_match.get("away_team"),
                    picked_match.get("bet_pick"),
                    float(picked_match.get("odd", 0)),
                    int(picked_match.get("overall_prob", 0)),
                )
                                
                return 1
            
            else:
                logger.warning("No markets found for: %s vs %s", meta.get('home_team'), meta.get('away_team'))                      

        except Exception as e:
            logger.error("duo_analyst error [%s vs %s]: %s", meta.get('home_team'), meta.get('away_team'), e)
        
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
            
            with futures.ThreadPoolExecutor() as executor:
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