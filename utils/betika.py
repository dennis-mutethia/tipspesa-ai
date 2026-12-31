
import json
import logging
import cloudscraper
from dotenv import load_dotenv
import requests

logger = logging.getLogger(__name__)

load_dotenv()   

class Betika():
    def __init__(self):
        self.base_url = "https://api.betika.com"
        self.live_url = "https://live.betika.com"
        self.headers = {
            "Content-Type": "application/json",
            "User-Agent": "PostmanRuntime/7.44.0",
            "Cache-Control": "no-cache",
            "Host": "api.betika.com"
        }
        self.src = "MOBILE_WEB"
        self.phone = None
        self.profile_id = None
        self.balance = 0.0
        self.bonus = 0.0
        self.token = None
        self.user_id = None
              
    
    def get_data(self, url):
        try:
            scraper = cloudscraper.create_scraper(
                browser={
                    "browser": "chrome",
                    "platform": "linux",
                    "mobile": False
                }
            )

            response = scraper.get(
                url,
                headers=self.headers,
                timeout=30
            )

            logger.info(
                "Betika GET %s returned HTTP %s",
                url,
                response.status_code
            )

            response.raise_for_status()

            try:
                return response.json()

            except ValueError:
                logger.error(
                    "Betika returned non-JSON response: %s",
                    response.text[:1000]
                )
                return None

        except requests.exceptions.RequestException as err:
            logger.error(
                "Betika request failed: %s",
                err
            )
            return None

        except Exception:
            logger.exception(
                "Unexpected Betika GET error"
            )
            return None

    def post_data(self, url, payload):
        try:
            # Sending the POST request
            response = requests.post(url, data=json.dumps(payload), headers=self.headers)
            return response.json()
            
        except requests.exceptions.HTTPError as http_err:
            logger.error("HTTP error occurred: %s", http_err)
        except requests.exceptions.ConnectionError as conn_err:
            logger.error("Connection error occurred: %s", conn_err)
        except requests.exceptions.Timeout as timeout_err:
            logger.error("Timeout error occurred: %s", timeout_err)
        except requests.exceptions.RequestException as req_err:
            logger.error("An error occurred: %s", req_err)
        except Exception as err:
            logger.error("Unexpected error: %s", err)
                
    def login(self, phone, password):
        url = f'{self.base_url}/v1/login'
        payload = {
            "mobile": phone,
            "password": password,
            "src": self.src
        }
        
        # Create a cloudscraper session
        scraper = cloudscraper.create_scraper()

        try:
            response = scraper.post(url, json=payload, headers=self.headers)
            response_json = response.json()
            if response_json.get("error"):
                logger.error(response_json)
                return
            
            self.phone = phone
            self.profile_id = response_json.get('data').get('user').get('id')
            self.balance = float(response_json.get('data').get('user').get('balance'))
            self.bonus = float(response_json.get('data').get('user').get('bonus'))
            self.token = response_json.get('token')  
            return int(self.profile_id), self.token              
            
        except requests.exceptions.RequestException as e:
            logger.error("Error: %s", e)
        except ValueError as e:
            logger.error("JSON Parsing Error: %s", e)
        
        return None, None
    
    def get_balance(self):
        url = f'{self.base_url}/v1/balance'
        payload = {
            "profile_id": str(self.profile_id),
            "token": self.token,
            "src": self.src
        }

        response = self.post_data(url, payload)
        if 'Unauthorized' in str(response):
            logger.warning("Unauthorized access - token may be invalid or expired.")
            return -1, -1

        data = response.get('data')
        if data:
            return data.get('balance'), data.get('bonus') 
        else:
            return 0, 0
      
    def get_events(self, limit, page, live=False):
        url = f'{self.live_url if live else self.base_url}/v1/uo/matches?tab=upcoming&period_id=-1&sport_id=14&sort_id=2&esports=false&is_srl=false&limit={limit}&page={page}'
        response = self.get_data(url)
        data = response.get('data')
        events = []

        for datum in data:
            home = datum.get('home_team')
            away = datum.get('away_team')
            parent_match_id = datum.get('parent_match_id')
            is_esport = datum.get("is_esport")
            is_srl = datum.get("is_srl")
            category = datum.get("category")
            competition_name = datum.get('competition_name')
            start_time = datum.get('start_time')
            
            if not is_esport and not is_srl and 'Simulated' not in category and 'International' not in category and 'Women' not in competition_name:
                event = {
                    "home_team": home,
                    "away_team": away,
                    "parent_match_id": parent_match_id,
                    "start_time": start_time,
                    "competition_name": competition_name,
                    "category": category
                }
                events.append(event)

        total = int(response.get('meta').get('total'))
        current_page = int(response.get('meta').get('current_page'))
        page = current_page + 1

        return total, page, events
     
    def place_bet(self, betslips, total_odd, stake):
        url = f'{self.base_url}/v2/bet'
        payload = {
            "betslip": betslips,
            "profile_id": str(self.profile_id),
            "src": self.src,
            "stake": str(stake),
            "token": self.token,
            "total_odd": str(total_odd),
        }

        response = self.post_data(url, payload)
        logger.info(response)
        if "params" in response:
            return response.get("params").get("short_bet_id"), response.get("ticketId")
        elif "ref" in response:
            return response.get("ref"), response.get("ticketId")
        else:
            return None, None
     
    def share_bet(self, betslips):
        url = f'{self.base_url}/v2/share/encode'
        payload = {
            "betslip": betslips,
            "product_type": "PREMATCH",
            "src": self.src,
            "profile_id": str(self.profile_id),
            "token": self.token
        }
        
        response = self.post_data(url, payload)
        #return response.get("link")
        return response.get("code")
    
    def get_bets(self):
        url = f'{self.base_url}/v1/uo/bethistory'
        payload = {
            "page": "1",
            "limit": "1000",
            "period": "WEEK",
            "product": "NORMAL",
            "profile_id": str(self.profile_id),
            "token": self.token
        }

        response = self.post_data(url, payload)

        return response.get('bets', [])
    
    def get_betslip(self, code):
        url = f'{self.base_url}/v1/mybet'
        payload = {
            "page": "1",
            "limit": "20",
            "profile_id": str(self.profile_id),
            "short_bet_id": code,
            "token": self.token,
            "category": "normal_bet"
        }

        response = self.post_data(url, payload)
        
        return response.get('data', [])
        
    def get_matches(self, limit, page, live=False):
        url = f'{self.live_url if live else self.base_url}/v1/uo/matches?sport_id=14&sort_id=1&esports=false&is_srl=false&limit={limit}&page={page}'
        response = self.get_data(url)
        total = int(response.get('meta').get('total'))
        current_page = int(response.get('meta').get('current_page'))
        page = current_page + 1

        return total, page, response.get('data')
    
    def get_match_details(self, parent_match_id, live=False):
        url = f'{self.live_url if live else self.base_url}/v1/uo/match?parent_match_id={parent_match_id}'
        response = self.get_data(url)
        return response 
    
    def get_match_ids(self, live=False):   
        limit = 100
        total = limit + 1
        page = 1
        matches_ids = set()
        while limit*page < total:
            total, page, matches = self.get_matches(limit, page, live)
        
        for match in matches:
            parent_match_id = match.get('parent_match_id')
            match_time = match.get('match_time')
            matches_ids.add((parent_match_id, match_time))
        
        return matches_ids 
    
    def withdraw(self, amount):
        url = f'{self.base_url}/v1/withdraw'
        payload = {
            "amount": amount,
            "app_name": self.src,
            "token": self.token
        }

        response = self.post_data(url, payload)
        logger.info(response)
        
        return response

    def get_jackpot_ids(self):
        url = f'{self.base_url}/v1/jackpot/events'
        jackpots = self.get_data(url)
        if jackpots:
            return [jackpot.get('id') for jackpot in jackpots if 'id' in jackpot]
        return []
    
    def get_jackpot_details(self, id):
        url = f'{self.base_url}/v1/jackpot/event?id={id}'
        response = self.get_data(url)
        event_name = response.get('meta').get('event_name')
        matches = response.get('data')
        return event_name, matches
    

    def search_match(self, event):
        keywords = f"{event['home_team']} {event['away_team']}".split()
        for keyword in keywords:
            url = f'{self.base_url}/v1/uo/matches?keyword={keyword}'
            response = self.get_data(url)
            
            for datum in response.get('data', []):
                if event['start_time'] == datum.get('start_time', '') and event['category']==datum.get('category') and event['tournament'] in datum.get('competition_name'):
                    #logger.info("Found match: %s", datum)    
                    home_odd = datum.get('home_odd', 0)
                    neutral_odd = datum.get('neutral_odd', 0)
                    away_odd = datum.get('away_odd', 0)    
                                    
                    return {
                        'match_id': event['id'],
                        'start_time': datum.get('start_time'),
                        'home_team': datum.get('home_team'),
                        'away_team': datum.get('away_team'),
                        'category': f"{datum.get('category')} - {datum.get('competition_name')}",
                        'prediction': '1X2',
                        'odd': home_odd if event['bet_pick'] == "1" else away_odd if event['bet_pick'] == "2" else neutral_odd,
                        'overall_prob': 80,
                        'parent_match_id': datum.get('parent_match_id'),
                        'sub_type_id': 1,
                        'bet_pick': datum.get('home_team') if event['bet_pick'] == "1" else datum.get('away_team') if event['bet_pick'] == "2" else 'draw', 
                        'special_bet_value': '',
                        'outcome_id': 1 if event['bet_pick'] == "1" else 3 if event['bet_pick'] == "2" else 2
                    }
        
        return None
        
    
    
    

    
