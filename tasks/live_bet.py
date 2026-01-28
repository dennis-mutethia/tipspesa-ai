
import concurrent.futures
import logging
from dotenv import load_dotenv

from utils.betika import Betika
from utils.db import Db
from utils.helper import Helper


logger = logging.getLogger(__name__)

class LiveBet():
    """
        main class
    """
    def __init__(self):
        load_dotenv()
        self.betika = Betika()
        self.db = Db()
    
    def get_live_matches(self, live=True, sport_id=14):    
        total = 1001
        limit = 1000
        page = 1
        matches = []
        while limit*page < total:
            total, page, events = self.betika.get_events(limit, page, live, sport_id=sport_id)

            matches.extend(event for event in events)

        sorted_matches = sorted(matches, key=lambda m: m['start_time'])  # Use key access
        
        return sorted_matches        
    
    
    def bet(self, profile, betslips):
        try:
            helper = Helper(phone=profile[0], password=profile[1])
            
            if helper.betika.balance>=0:
                stake = max(1, int(helper.betika.balance/2)//len(betslips))
                code = helper.betika.place_bet(betslips, sum(float(betslip['odd_value']) for betslip in betslips), stake=stake)

            else:
                logger.info("Betika Balance is too low: %s - for profile: %s", helper.betika.balance, helper.betika.phone)
                
        except Exception as e:
            logger.error(e)
    
    def extract_betslip(self, match):
        match_details = self.betika.get_match_details(match['parent_match_id'], live=True)
        for datum in match_details.get('data', []):
            if int(datum.get('sub_type_id', 0)) == 68:
                for odd in datum.get('odds', []):    
                    if 'UNDER' in odd.get('display', '') and 1.1 < float(odd.get('odd_value', 0)) < 1.25:
                        betslip = {
                            "sub_type_id": datum.get('sub_type_id'),
                            "bet_pick": odd.get('odd_key'),
                            "odd_value": odd.get('odd_value'),
                            "outcome_id": odd.get("outcome_id"),
                            "sport_id": odd.get('sport_id'),
                            "special_bet_value": odd.get('special_bet_value'),
                            "parent_match_id": match['parent_match_id'],
                            "bet_type": 8
                        }
                        
                        return betslip            
        return None  
    
    def process_match(self, match):
        betslips = []
        match_time = match['match_time']
        minutes = int(match_time.split(':')[0])
        
        if 30 < minutes < 45:            
            betslip = self.extract_betslip(match)
            if betslip:
                betslips.append(betslip)
                                    
        return betslips  # return list of betslips from this match

    def __call__(self):
        live_matches = self.get_live_matches(live=True, sport_id=14)
        
        # Parallel fetch and process matches
        with concurrent.futures.ThreadPoolExecutor() as executor:
            results = executor.map(self.process_match, live_matches)
        
        # Flatten all betslips
        all_betslips = [slip for sublist in results for slip in sublist if sublist]
        
        if all_betslips:
            # Then parallel bet across profiles
            with concurrent.futures.ThreadPoolExecutor() as executor:
                executor.map(lambda profile: self.bet(profile, all_betslips), self.db.get_active_profiles())        
         