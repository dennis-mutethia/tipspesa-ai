
import concurrent.futures
import logging

from utils.betika import Betika
from utils.db import Db


logger = logging.getLogger(__name__)

IGNORE_COUNTRIES = [
    "Argentina",
    "Bolivia",
    "Brazil",
    "Chile",
    "Colombia",
    "Ecuador",
    "Guyana",
    "Paraguay",
    "Peru",
    "Suriname",
    "Uruguay",
    "Venezuela",
    "Belize",
    "Costa Rica",
    "El Salvador",
    "Guatemala",
    "Honduras",
    "Nicaragua",
    "Panama"
]

class LiveBet():
    """
        main class
    """
    def __init__(self, profiles):        
        self.profiles = profiles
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
            balance, bonus = profile.betika.get_balance()   
            if balance>=1:
                usable = min(profile.betika.investment/2, profile.betika.balance/2)
                stake = int(max(1, usable))
                total_odd = sum(float(betslip['odd_value']) for betslip in betslips)
                code = profile.betika.place_bet(betslips, total_odd, stake=stake)

            else:
                logger.info("Betika Balance is too low: %s - for profile: %s", profile.betika.balance, profile.betika.phone)
                
        except Exception as e:
            logger.error(e)
    
    def extract_betslip(self, match, bet_picks=['under 0.5', 'under 1.5'], sub_type_id=68, max_odd=1.25):
        match_details = self.betika.get_match_details(match['parent_match_id'], live=True)
        meta = match_details.get('meta', {})
        
        if meta.get('category').lower() in IGNORE_COUNTRIES.lower():
            return None
        
        for datum in match_details.get('data', []):
            if int(datum.get('sub_type_id', 0)) == sub_type_id:
                for odd in datum.get('odds', []):    
                    if odd.get('odd_key') in bet_picks and 1.1 < float(odd.get('odd_value', 0)) < max_odd:
                        betslip = {
                            "sub_type_id": datum.get('sub_type_id'),
                            "bet_pick": odd.get('odd_key'),
                            "odd_value": odd.get('odd_value'),
                            "outcome_id": odd.get("outcome_id"),
                            "sport_id": odd.get('sport_id'),
                            "special_bet_value": odd.get('special_bet_value'),
                            "parent_match_id": str(meta.get('parent_match_id')),
                            "bet_type": 8
                        }
                        
                        self.db.insert_event(
                            {
                                'id': meta.get('parent_match_id'),
                                'start_time': meta.get('start_time'),
                                'home_team': meta.get('home_team'),
                                'away_team': meta.get('away_team'),
                                'bet_pick': odd.get('odd_key'),
                                'odd': odd.get('odd_value'),
                                'odd_change': 0,
                                'tournament': meta.get('competition'),
                                'category': meta.get('category'),
                                'sport': meta.get('sport_name')
                            }
                        ) 
                        
                        return betslip            
        return None  
    
    def process_match(self, match):
        betslips = []
        match_time = match['match_time']
        minutes = int(match_time.split(':')[0])
        
        betslip = betslip = (
            self.extract_betslip(match, bet_picks=['under 0.5', 'under 1.5'], sub_type_id=68, max_odd=1.25) if 30 < minutes < 45 
            
            else None
        )
        
        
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
            logger.info(all_betslips)
            
            # Then parallel bet across profiles
            with concurrent.futures.ThreadPoolExecutor() as executor:
                executor.map(lambda profile: self.bet(profile, all_betslips), self.profiles)        
         