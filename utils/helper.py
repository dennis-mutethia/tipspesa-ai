
import json
import logging
from datetime import datetime

import pytz
import requests

from utils.betika import Betika
from utils.db import Db
from utils.entities import Match


logger = logging.getLogger(__name__)
LEGS_PER_SLIP = 2  # default number of legs per bet slip
MIN_ODD = 1.3  # minimum odd threshold to consider a bet (can be adjusted based on strategy)

class Helper():   
    def __init__(self, phone=None, password=None, profile_id=None, token=None, user_id=None):
        self.betika = Betika()
        self.db = Db()
        self.betika.user_id = user_id

        if profile_id and token:
            self.betika.phone = phone
            self.betika.profile_id = profile_id
            self.betika.token = token
            self.betika.balance, self.betika.bonus = self.betika.get_balance()
        
        if phone and (not profile_id or not token or self.betika.balance == -1):  # If token is invalid or expired, re-login
            profile_id, token = self.betika.login(phone, password)
            self.db.update_token(phone, profile_id, token)
            
    def fetch_data(self, url, timeout=10):
        """
        Fetch data from the given URL.

        Args:
            url (str): The URL to fetch data from.
            timeout (int, optional): The timeout for the HTTP request.

        Returns:
            dict or None: The JSON data if successful, otherwise None.
        """
        headers = {
            'User-Agent': 'PostmanRuntime/7.36.3',
        }

        response = requests.get(url, headers=headers, timeout=timeout)
        if response.status_code == 200:
            json_data = response.json()
            if json_data:
                return json_data
            logger.warning("Invalid JSON data format")
        else:
            logger.warning(response)

        return None
    
    def post_data(self, url, body, timeout=10):
        """
        Fetch data from the given URL with POST method.

        Args:
            url (str): The URL to fetch data from.
            body (dict): The body of the POST request.
            timeout (int, optional): The timeout for the HTTP request.

        Returns:
            dict or None: The JSON data if successful, otherwise None.
        """

        body_dict = json.loads(body)

        response = requests.post(url, json=body_dict, timeout=timeout)
        return response.json()

    def fetch_matches(self, day, comparator='=', status="AND status IS NOT NULL", limit=16):
        matches = []
        for open_match in self.db.fetch_matches(day, comparator, status, limit):
            match = Match()
            match.match_id = open_match[0]
            match.kickoff = open_match[1]
            match.home_team = open_match[2]
            match.away_team = open_match[3]
            match.prediction = open_match[4]    
            match.odd = open_match[5]    
            match.home_results = open_match[6] 
            match.status = open_match[7] 
            match.away_results = open_match[8] 
            match.overall_prob = int(open_match[9])   
            match.sub_type_id = int(open_match[10])  
            match.parent_match_id = open_match[11]
            match.bet_pick = open_match[12]
            match.outcome_id = int(open_match[13])
            match.special_bet_value = open_match[14]
            match.league = open_match[15] #''.join(word[0] for word in open_match[15].split())
            matches.append(match)
            
        return matches
    
    def get_upcoming_match_ids(self, live=False):    
        total = 1001
        limit = 1000
        page = 1
        matches_ids = set()
        while limit*page < total:
            total, page, events = self.betika.get_events(limit, page, live)
            
            for event in events:
                parent_match_id = event.get('parent_match_id')
                matches_ids.add(parent_match_id)
        
        return matches_ids
    
    def auto_bet(self, matches, stake):
        try:
            betslips = []
            total_odd = 1
            
            for match in matches:  
                if not any(betslip["parent_match_id"] == match.parent_match_id for betslip in betslips):
                    betslip = {
                        "sub_type_id": match.sub_type_id,
                        "bet_pick": match.bet_pick,
                        "odd_value": match.odd,
                        "outcome_id": match.outcome_id,
                        "sport_id": 14,
                        "special_bet_value": match.special_bet_value,
                        "parent_match_id": match.parent_match_id,
                        "bet_type": 7
                    }
                    betslips.append(betslip)
                    total_odd *= float(betslip.get('odd_value'))                     
                
            if len(betslips) >= LEGS_PER_SLIP or total_odd >= MIN_ODD:    #only multi bets
                logger.info("Betslips: %s, Total Odds: %s, Stake: %s", betslips, total_odd, stake)
                code, ticket_id = self.betika.place_bet(betslips, total_odd, stake)
                if code:
                    self.db.add_bet(code, ticket_id, self.betika.profile_id, self.betika.user_id)
                    self.db.add_bet_slip(self.betika.profile_id, betslips, code)
                
            else:
                logger.warning("No Betslips Generated")
                            
        except Exception as e:
            logger.error("Error in auto_bet: %s", e)

    
    def get_share_code(self, matches):
        link = ''
        # Get current time in Nairobi (EAT, UTC+3)
        nairobi_tz = pytz.timezone('Africa/Nairobi')
        current_time = datetime.now(nairobi_tz)
        try:
            betslips = []
            for match in matches:   
                kickoff_aware = nairobi_tz.localize(match.kickoff)
                if not any(betslip["parent_match_id"] == match.parent_match_id for betslip in betslips) and kickoff_aware > current_time:
                    betslip = {
                        "odd_key": match.bet_pick,
                        "outcome_id": match.outcome_id,
                        "special_bet_value": match.special_bet_value,
                        "parent_match_id": match.parent_match_id,
                        "sub_type_id": match.sub_type_id,
                    }
                    betslips.append(betslip)
                       
            if betslips:
                link = self.betika.share_bet(betslips)

            return link if link else ''              
        except Exception as e:
            logger.error("Error in get share code: %s", e)
        

