
from datetime import datetime
import os
import json
import logging
import time
from dotenv import load_dotenv

from utils.azure_models import AzureModels
from utils.betika import Betika
from utils.db import Db
from utils.gemini import Gemini
from utils.github_models import GithubModels
from utils.one_signal import OneSignal


logger = logging.getLogger(__name__)

class Predict():
    """
        main class
    """
    def __init__(self):
        load_dotenv()
        self.betika = Betika()
        self.gemini = Gemini()
        self.github_models = GithubModels()
        self.azure_models = AzureModels()
        self.db = Db()
        self.min_prob = int(os.getenv('MIN_PROB', '75'))
        self.min_odd = float(os.getenv('MIN_ODD', '1.15'))
        self.max_odd = float(os.getenv('MAX_ODD', '1.30'))
            
    def prepare_prompt(self, parent_match_id):
        logger.info("Preparing prompt for match id: %s", parent_match_id)
        url = f'https://api.betika.com/v1/uo/match?parent_match_id={parent_match_id}'
        match_details = self.betika.get_data(url)
        if not match_details:
            return None            
        meta = match_details.get('meta')
        if not meta:
            return None
        # if meta['start_time'].split(' ')[1] > '12:00:00':
        #     return None

        markets = [] 
        for datum in match_details.get('data', []):
            if int(datum.get('sub_type_id')) in [1, 29, 18]:
                market = {
                    "sub_type_id": datum.get('sub_type_id'),
                    "prediction": datum.get('name'),
                    "odds": [
                        { 
                            "odd_key": odd.get('odd_key'),
                            "odd_value": odd.get('odd_value'),
                            "special_bet_value": odd.get('special_bet_value'),
                            "outcome_id": odd.get('outcome_id') 
                        } for odd in datum.get('odds', [])]
                }            
                markets.append(market)

        if not markets:
            logger.warning("No relevant markets found for match id: %s", parent_match_id)
            return None

        # --- Build dynamic odds section from actual market data ---
        def calc_prob(odd_value):
            try:
                raw = (1 / float(odd_value)) * 100
                return round(raw * 0.92, 1)  # adjust for ~8% vig
            except (ValueError, ZeroDivisionError):
                return 0.0

        markets_section = ""
        market_labels = {
            "1": "MARKET A — 1X2",
            "29": "MARKET B — BOTH TEAMS TO SCORE",
            "18": "MARKET C — TOTAL GOALS",
        }

        for market in markets:
            label = market_labels.get(str(market['sub_type_id']), f"MARKET {market['sub_type_id']}")
            markets_section += f"\n{label} (subtype_id={market['sub_type_id']}):\n"
            for odd in market['odds']:
                key = odd['odd_key']
                val = odd['odd_value']
                spv = f" [{odd['special_bet_value']}]" if odd['special_bet_value'] else ""
                prob = calc_prob(val)
                markets_section += f"  {key}{spv}: {val}  → adj. prob = {prob}%\n"

        # --- Build dynamic JSON template ---        
        json_template = json.dumps({
            "parent_match_id": meta.get('parent_match_id', parent_match_id),
            "match_id": meta.get('match_id', ''),
            "start_time": meta.get('start_time', ''),
            "home_team": meta.get('home_team', ''),
            "away_team": meta.get('away_team', ''),
            "category": meta.get('category', ''),
            "competition_name": meta.get('competition_name', ''),
            "overall_prob": "<integer 0-100>",
            "sub_type_id": "<sub_type_id from markets>",
            "prediction": "<prediction name from markets>",
            "bet_pick": "<odd_key from chosen outcome>",
            "odd": "<odd_value as float>",
            "special_bet_value": "<special_bet_value or empty string>",
            "outcome_id": "<outcome_id from chosen outcome> or 0"
        }, indent=2)

        prompt = f"""
You are an elite soccer betting analyst. Analyze the following match using live web data and predict the single highest-probability betting outcome.

═══════════════════════════════════════
MATCH DETAILS
═══════════════════════════════════════
Competition : {meta.get('category')} — {meta.get('competition_name')}
Home Team   : {meta.get('home_team')}
Away Team   : {meta.get('away_team')}
Kick-off    : {meta.get('start_time')} EAT

═══════════════════════════════════════
STEP 1 — DATA GATHERING (Search the web)
═══════════════════════════════════════
Run ALL of the following searches. Do not skip any:

1. "{meta.get('home_team')} vs {meta.get('away_team')} preview 2026"
2. "{meta.get('home_team')} last 5 matches form 2026 {meta.get('competition_name')}"
3. "{meta.get('away_team')} last 5 matches form 2026 {meta.get('competition_name')}"
4. "{meta.get('home_team')} {meta.get('away_team')} head to head H2H"
5. "{meta.get('home_team')} {meta.get('away_team')} injuries suspensions lineup 2026"
6. "{meta.get('category')} {meta.get('competition_name')} standings table 2025-26"
7. "{meta.get('home_team')} {meta.get('away_team')} goals stats average"
8. "{meta.get('home_team')} {meta.get('away_team')} betting tips prediction"

Extract for each team:
- Last 5 results (W/D/L + goals for/against each game)
- Home record (home team) / Away record (away team)
- Average goals scored and conceded per game
- Key injuries or suspensions
- League position and points pressure (title race / relegation fight)
- H2H last 5: results + total goals per game

═══════════════════════════════════════
STEP 2 — ODDS & IMPLIED PROBABILITY
═══════════════════════════════════════
Formula: adjusted_prob = (1 / decimal_odd) × 100 × 0.92  (removes ~8% vig)

{markets_section}

═══════════════════════════════════════
STEP 3 — ANALYSIS FRAMEWORK
═══════════════════════════════════════
Score each factor 1–10 and show your score:

1. Home advantage     – {meta.get('home_team')} home record this season
2. Away form          – {meta.get('away_team')} away record this season  
3. H2H goal trend     – historically high or low scoring?
4. Motivation/stakes  – who needs points more right now?
5. Squad availability – impact of any injuries/suspensions found
6. Combined avg goals – sum of both teams' avg goals per game
7. Expert consensus   – majority tip direction from searches above

After scoring, calculate your TRUE estimated probability for each market outcome.
Compare against the adjusted implied probabilities from Step 2.
The VALUE GAP = your true prob − adjusted implied prob.
Highlight any outcome where value gap ≥ +5%.

═══════════════════════════════════════
STEP 4 — SELECTION RULES
═══════════════════════════════════════
- Pick the outcome with the HIGHEST true probability
- Minimum threshold: 70% true probability (lower only if no market clears it)
- Prefer outcomes where value gap ≥ +5%
- Never pick solely on odds; base the pick on evidence from Step 1 & 3

═══════════════════════════════════════
STEP 5 — OUTPUT
═══════════════════════════════════════
Return ONLY the JSON below. No prose, no markdown fences, no explanation.
Fill every placeholder with real values from the markets data above.

{json_template}
"""
        return prompt.strip()
    
    def is_valid_match(self, filtered_match):
        
        filtered_match = (
            filtered_match
                if filtered_match
                    and self.min_odd <= filtered_match["odd"] <= self.max_odd
                    and filtered_match["overall_prob"] >= self.min_prob   
                    and int(filtered_match['outcome_id']) != 3              #remove away win
                    and filtered_match["bet_pick"].lower() != 'over 0.5'    #remove over 0.5 
                    and 'under' not in filtered_match["bet_pick"].lower()   #remove unders       
            else None
        )                   
        
        #apply condition for each bet pick
        # if filtered_match:
        #     filtered_match = (
        #         None 
        #         if (int(filtered_match['sub_type_id']) == 1  and int(filtered_match['outcome_id']) == 1 and filtered_match['odd'] >= 1.45)  #home win
        #         #or (int(filtered_match['sub_type_id']) == 1  and int(filtered_match['outcome_id']) == 3 and filtered_match['odd'] <= 1.3)   #away win
        #         or (filtered_match["bet_pick"].lower() == 'over 1.5' and (filtered_match['odd'] <= 1.2 or filtered_match['odd'] >= 1.28))   #OV1.5
        #         or (filtered_match["bet_pick"].lower() == 'yes' and (filtered_match['odd'] < 1.3 or filtered_match['odd'] > 1.4))           #GG
        #         else filtered_match
        #     )
        
        # #Map GG to OV1.5
        # if filtered_match:
        #     if int(filtered_match['outcome_id']) == 74: 
        #         filtered_match['sub_type_id'] = '18'
        #         filtered_match['outcome_id'] = '12'
        #         filtered_match["prediction"] = 'TOTAL'
        #         filtered_match["bet_pick"] = 'over 1.5'
        #         filtered_match["special_bet_value"] = 'total=1.5'
        #         filtered_match['odd'] = (float(filtered_match['odd']) - 1)/2 + 1
        
        return filtered_match  
    
    def normalize_response(self, response):
        marker = '```json'
        index = response.find(marker)
        clean_response = response[index + len(marker):].strip('```') if index != -1 else response.replace(marker, '').strip('```')
        filtered_match = json.loads(clean_response) 
        logger.info(filtered_match)
        
        filtered_match['special_bet_value'] = filtered_match["bet_pick"].replace(filtered_match["prediction"], '').replace('[', '').replace(']', '').strip() if filtered_match["sub_type_id"] == 18 else ''
        filtered_match["bet_pick"] = filtered_match["prediction"].upper() 
        filtered_match["outcome_id"] = 1 if filtered_match["bet_pick"] == filtered_match["home_team"] \
            else 12 if 'OVER' in filtered_match["bet_pick"] \
            else 13 if 'UNDER' in filtered_match["bet_pick"] \
            else 74 if filtered_match["bet_pick"] == 'YES' else 0
        prediction_map = {
            1: "1X2",
            18: "TOTAL",
            29: "BTTS"
        }
        filtered_match["prediction"] = prediction_map.get(filtered_match["sub_type_id"])
            
        return filtered_match
        
    def predict_match(self, parent_match_id):   
        try:     
            prompt = self.prepare_prompt(parent_match_id)
                
            if prompt:
                logger.info("Predicting match id: %s - Invoking AI Agents...", parent_match_id)
                response, model = self.github_models.get_response(prompt) 
                if response:
                    time.sleep(6) #10 requests per minute
                else:
                    response, model = self.gemini.get_response(prompt)   
                    if response:
                        time.sleep(30) #2 requests per minute
                    # else:
                    #     response, model = self.azure_models.get_response(prompt)   
                    #     time.sleep(6) #10 requests per minute
                    
                if response and '```json' in response:                 
                    predicted_match = self.normalize_response(response)
                              
                    if predicted_match:
                        self.db.insert_matches([predicted_match])    
                        self.db.update_source_model(parent_match_id, model, predicted_match["start_time"])    
                    
                    return predicted_match
            else:
                logger.info("Skipped match id: %s", parent_match_id)
            
        except Exception as e:
            logger.error(e)
        
        return None
    
    def get_upcoming_match_ids(self, live=False, last_prediction=None):    
        total = 1001
        limit = 1000
        page = 1
        matches = []
        while limit*page < total:
            total, page, events = self.betika.get_events(limit, page, live)
            
            matches.extend(
                {
                    "start_time": datetime.strptime(event.get('start_time'), '%Y-%m-%d %H:%M:%S'),
                    "parent_match_id": int(event.get('parent_match_id'))
                } for event in events
            ) 
            
        sorted_matches = sorted(matches, key=lambda m: m['start_time'])  # Use key access
        
        return [
            match['parent_match_id'] 
            for match in sorted_matches 
            if last_prediction is None or match['start_time'] >= last_prediction
        ]
              
    def __call__(self):
        predictions = 0
        try:
            last_prediction = None #self.db.fetch_last_prediction()
            upcoming_match_ids = self.get_upcoming_match_ids(live=False, last_prediction=last_prediction)
            predicted_match_ids = self.db.fetch_predicted_match_ids()
            
            un_predicted_match_ids = [
                match_id for match_id in upcoming_match_ids
                if match_id not in predicted_match_ids
            ]
            logger.info("Found %s new matches", len(un_predicted_match_ids))
            
            for parent_match_id in un_predicted_match_ids:
                predicted_match = self.predict_match(parent_match_id)
                if predicted_match:
                    logger.info(predicted_match)                    
                    predictions += 1
        
        except Exception as e:
            logger.error(e)
                
        if predictions>0:
            logger.info("Sending Notification to app users")
            OneSignal().send_push_notification(
                heading="🔥 New Predictions Just Dropped! 🔥",
                message=f"{predictions} New Predictions have Just been Posted! Open App & Refresh to see them (Pull to Refresh)!!!",
                image="https://tipspesa.vercel.app/static/puh-notification-image.JPG"
            )
        else:
            logger.warning("No matches predicted")
