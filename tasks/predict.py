# tasks/predict.py
from datetime import datetime
import math
import os
import json
import logging
import re
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from dotenv import load_dotenv
    
from utils.betika import Betika
from utils.db import Db
from utils.gemini import Gemini
from utils.performance_tracker import PerformanceTracker
from utils.league_config import get_league_tier, BLACKLISTED_LEAGUES, BET_TYPE_CONFIG, is_blacklisted

logger = logging.getLogger(__name__)

MIN_PROB = int(os.getenv('MIN_PROB', '80'))
MIN_ODD = float(os.getenv('MIN_ODD', '1.15'))
MAX_ODD = float(os.getenv('MAX_ODD', '1.75'))

class Predict:
    def __init__(self):
        load_dotenv()        
        self.betika = Betika()
        self.db = Db()        
        self.dynamic_cfg = PerformanceTracker().generate_dynamic_config()
        self.new_match_ids = []
        self.gemini_clients = [Gemini(api_key) for api_key in os.getenv("GEMINI_API_KEYS").split(",")]

    def prepare_prompt(self, parent_match_id):
        url = f'https://api.betika.com/v1/uo/match?parent_match_id={parent_match_id}'
        match_details = self.betika.get_data(url)
        if not match_details or not match_details.get('meta'):
            return None, None

        meta = match_details.get('meta')
        league = meta.get('category', '')
        competition = meta.get('competition_name', '')
        
        if is_blacklisted(league, competition):
            return None, None

        markets = []
        for datum in match_details.get('data', []):
            if int(datum.get('sub_type_id')) in [1, 18]:
                markets.append({
                    "sub_type_id": datum.get('sub_type_id'),
                    "prediction": datum.get('name'),
                    "odds": datum.get('odds', [])
                })

        if not markets: return None, None
        
        tier_config = get_league_tier(league, competition)
        markets_section = ""
        for m in markets:
            markets_section += f"\nMARKET (subtype_id={m['sub_type_id']}):\n"
            for o in m['odds']:
                prob = round((1 / float(o['odd_value'])) * 100 * 0.92, 1)
                markets_section += f"  {o['odd_key']}: {o['odd_value']} -> implied {prob}%\n"

        json_template = json.dumps({
            "parent_match_id": parent_match_id,
            "overall_prob": "<int 0-100>",
            "sub_type_id": "<int>",
            "prediction": "<string>",
            "bet_pick": "<string>",
            "odd": "<float>",
            "risk_factors": ["reason 1", "reason 2"]
        }, indent=2)

        prompt = f"""
You are an elite soccer betting analyst. Analyze {meta.get('home_team')} vs {meta.get('away_team')} ({league}).
League Tier: {tier_config['tier']}

STEP 1: Search for 2026 form, H2H, and injuries for both teams.
STEP 2: Review Odds:
{markets_section}

STEP 3: STRESS TEST (CRITICAL)
Identify 3 reasons why this bet might FAIL (e.g. key player missing, rain, heavy rotation). 
If you cannot find specific team data, set 'overall_prob' no higher than 70%.

STEP 4: RULES
- Minimum Prob: {tier_config['min_prob']}%
- Odd Range: {tier_config['min_odd']} to {tier_config['max_odd']}
- For lower tier leagues, strictly prefer OVER 1.5/2.5 over 1X2.

Return ONLY JSON:
{json_template}
"""
        return prompt.strip(), meta

    def validate_match(self, match: dict, league: str, competition: str = "") -> dict | None:
        if not match: return None
        
        odd, prob = float(match.get("odd", 0)), int(match.get("overall_prob", 0))
        sub_type_id, bet_pick = int(match.get("sub_type_id", 0)), str(match.get("bet_pick", ""))
        
        # Strategy: Reject ambiguous picks or 'Under' picks unless high confidence
        if sub_type_id not in [1, 18]: return None

        tier = get_league_tier(league, competition)
        type_cfg = BET_TYPE_CONFIG.get(sub_type_id, {})
        
        # Resolve specific sub-market config (e.g. over_1.5)
        if sub_type_id == 18:
            pick_clean = bet_pick.lower().replace(" ", "_")
            line_key = next((k for k in type_cfg if k in pick_clean), None)
            type_cfg = type_cfg.get(line_key, {}) if line_key else {}

        min_prob = max(tier.get("min_prob", MIN_PROB), type_cfg.get("min_prob", MIN_PROB))
        min_odd = max(tier.get("min_odd", MIN_ODD), type_cfg.get("min_odd", MIN_ODD))
        max_odd = min(tier.get("max_odd", MAX_ODD), type_cfg.get("max_odd", MAX_ODD))

        if min_odd <= odd <= max_odd and prob >= min_prob:
            return match
        
        logger.info(f"Match rejected: {league} | {bet_pick} | Odd: {odd} Prob: {prob} (Req: {min_prob})")
        return None

    def normalize_match(self, match: dict, meta: dict) -> tuple:
        try:
            # Standardizing IDs for Database
            pick = str(match.get("bet_pick", "")).upper()
            home, away = meta.get("home_team", "").upper(), meta.get("away_team", "").upper()
            
            match["outcome_id"] = (
                1 if pick == home else 2 if pick == "DRAW" else 3 if pick == away else
                12 if "OVER" in pick else 13 if "UNDER" in pick else 0
            )
            match["start_time"] = meta.get("start_time")
            return match, meta.get("category", "")
        except Exception: return None, None

    def extract_json_from_response(self, response):
        try:
            # Cleaner extraction that handles markdown blocks or raw text
            json_str = re.search(r'(\{.*\})', response, re.DOTALL).group(1)
            return json.loads(json_str)
        except Exception: return None

    def predict_match(self, parent_match_id: int, gemini: Gemini) -> dict | None:
        try:
            prompt, meta = self.prepare_prompt(parent_match_id)
            if not prompt: return None

            response, model = gemini.get_response(prompt)
            match_data = self.extract_json_from_response(response)
            
            if match_data:
                match_data, league = self.normalize_match(match_data, meta)
                valid_match = self.validate_match(match_data, league, meta.get("competition_name", ""))
                
                if valid_match:
                    self.db.insert_matches([valid_match])
                    return valid_match
            return None
        except Exception as e:
            logger.error("Error predicting %s: %s", parent_match_id, e)
            return None


    def get_upcoming_match_ids(self, live=False, last_prediction=None):
        total, limit, page = 1001, 1000, 1
        matches = []

        while limit * page < total:
            total, page, events = self.betika.get_events(limit, page, live)
            matches.extend(
                {
                    "start_time": datetime.strptime(
                        event.get('start_time'), '%Y-%m-%d %H:%M:%S'
                    ),
                    "parent_match_id": int(event.get('parent_match_id')),
                    # ← grab league info from event directly
                    "category": event.get('category', ''),
                    "competition_name": event.get('competition_name', ''),
                }
                for event in events
            )

        sorted_matches = sorted(matches, key=lambda m: m['start_time'])

        filtered = []
        skipped = 0
        for m in sorted_matches:
            if last_prediction and m['start_time'] < last_prediction:
                continue
            # ← blacklist check here before any Gemini/Betika detail call
            if is_blacklisted(m['category'], m['competition_name']):
                logger.info(
                    "Skipping blacklisted event: [%s] %s",
                    m['category'], m['competition_name']
                )
                
                skipped += 1
                continue
            filtered.append(m['parent_match_id'])

        logger.info("Filtered out %d blacklisted matches early", skipped)
        return filtered


    def __call__(self):
        upcoming_ids = self.get_upcoming_match_ids()
        predicted_ids = self.db.fetch_predicted_match_ids()
        self.new_match_ids = [i for i in upcoming_ids if i not in predicted_ids]

        with ThreadPoolExecutor(max_workers=len(self.gemini_clients)) as executor:
            futures = [executor.submit(self.predict_match, mid, self.gemini_clients[i % len(self.gemini_clients)]) 
                       for i, mid in enumerate(self.new_match_ids[:20])]
            for f in as_completed(futures):
                res = f.result()
                if res: logger.info("Successfully predicted: %s vs %s", res.get('home_team'), res.get('away_team'))