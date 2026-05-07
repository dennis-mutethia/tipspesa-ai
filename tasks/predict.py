# tasks/predict.py

from datetime import datetime
import math
import os
import json
import logging
import random
import re
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from dotenv import load_dotenv
    
from utils.betika import Betika
from utils.db import Db
from utils.gemini import Gemini
from utils.performance_tracker import PerformanceTracker, get_region

from utils.league_config import (
    get_league_tier, 
    BLACKLISTED_LEAGUES, 
    BET_TYPE_CONFIG,
    is_blacklisted
)

logger = logging.getLogger(__name__)

MIN_PROB = int(os.getenv('MIN_PROB', '80'))
MIN_ODD = float(os.getenv('MIN_ODD', '1.15'))
MAX_ODD = float(os.getenv('MAX_ODD', '1.75'))
GEMINI_CLIENTS = [Gemini(api_key) for api_key in os.getenv("GEMINI_API_KEYS").split(",")]

class Predict:
    def __init__(self):
        load_dotenv()        
        self.betika = Betika()
        self.db = Db()        
        self.dynamic_cfg = PerformanceTracker().generate_dynamic_config()
        self.new_match_ids = []

    # ------------------------------------------------------------------ #
    #  PROMPT                                                              #
    # ------------------------------------------------------------------ #

    def prepare_prompt(self, parent_match_id):
        logger.info("Preparing prompt for match: %s", parent_match_id)
        url = f'https://api.betika.com/v1/uo/match?parent_match_id={parent_match_id}'
        match_details = self.betika.get_data(url)
        if not match_details:
            return None, None

        meta = match_details.get('meta')
        if not meta:
            return None, None

        # --- Skip blacklisted leagues early ---
        league = meta.get('category', '')
        if any(b.lower() in league.lower() for b in BLACKLISTED_LEAGUES):
            logger.info("Skipping blacklisted league: %s", league)
            return None, None

        markets = []
        for datum in match_details.get('data', []):
            if int(datum.get('sub_type_id')) in [1, 18, 29]:
                market = {
                    "sub_type_id": datum.get('sub_type_id'),
                    "prediction": datum.get('name'),
                    "odds": [
                        {
                            "odd_key": odd.get('odd_key'),
                            "odd_value": odd.get('odd_value'),
                            "special_bet_value": odd.get('special_bet_value'),
                            "outcome_id": odd.get('outcome_id')
                        } for odd in datum.get('odds', [])
                    ]
                }
                markets.append(market)

        if not markets:
            logger.warning("No markets found for: %s", parent_match_id)
            return None, None
        
        league = meta.get('category', '')
        competition = meta.get('competition_name', '')
        tier_config = get_league_tier(league, competition)

        def calc_prob(odd_value):
            try:
                return round((1 / float(odd_value)) * 100 * 0.92, 1)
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
            "outcome_id": "<outcome_id from chosen outcome>"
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
League Tier : {tier_config['tier'].upper()} (data reliability indicator)

═══════════════════════════════════════
STEP 1 — DATA GATHERING (Search the web)
═══════════════════════════════════════
Run ALL searches. Do not skip any:

1. "{meta.get('home_team')} vs {meta.get('away_team')} preview 2026"
2. "{meta.get('home_team')} last 5 matches 2026 {meta.get('competition_name')}"
3. "{meta.get('away_team')} last 5 matches 2026 {meta.get('competition_name')}"
4. "{meta.get('home_team')} {meta.get('away_team')} head to head H2H"
5. "{meta.get('home_team')} {meta.get('away_team')} injuries suspensions 2026"
6. "{meta.get('category')} {meta.get('competition_name')} standings 2025-26"
7. "{meta.get('home_team')} {meta.get('away_team')} goals stats average"
8. "{meta.get('home_team')} {meta.get('away_team')} betting tips prediction"

Extract per team:
- Last 5 results (W/D/L + goals each game)
- Home/away record this season
- Avg goals scored AND conceded per game
- Key injuries/suspensions
- League position and pressure (title/relegation)
- H2H last 5: scorelines + avg total goals

IMPORTANT: If this is a lower-league or obscure match with very limited 
web data available, you MUST reflect low confidence in your overall_prob 
score (cap at 70 if data is sparse). Do not fabricate stats.

═══════════════════════════════════════
STEP 2 — ODDS & IMPLIED PROBABILITY
═══════════════════════════════════════
Formula: adjusted_prob = (1 / decimal_odd) × 100 × 0.92

{markets_section}

═══════════════════════════════════════
STEP 3 — ANALYSIS FRAMEWORK
═══════════════════════════════════════
Score each factor 1–10:

1. Home advantage     – {meta.get('home_team')} home record
2. Away form          – {meta.get('away_team')} away record
3. H2H goal trend     – high or low scoring history?
4. Motivation/stakes  – who needs points more?
5. Squad availability – injury/suspension impact
6. Combined avg goals – both teams avg goals per game summed
7. Data confidence    – how much reliable data did you find? (1=none, 10=lots)
8. Expert consensus   – majority tip from searches

IMPORTANT: overall_prob must reflect your TRUE calculated probability 
based on all evidence found. Do NOT apply arbitrary caps or penalties.
If data is sparse, widen your confidence interval but still report the 
central estimate. A match with little data might still have a 85% true 
probability for OVER 0.5 goals — report it accurately.

Value gap = your true prob − adjusted implied prob.
Flag outcomes where gap ≥ +5%.

═══════════════════════════════════════
STEP 4 — SELECTION RULES
═══════════════════════════════════════
- Pick the HIGHEST true probability outcome
- Minimum: {tier_config['min_prob']}% true probability for this league tier
- Odd must be between {tier_config['min_odd']} and {tier_config['max_odd']}
- Prefer value gap ≥ +5%
- If data is sparse (factor 7 < 6), only pick OVER 0.5 or OVER 1.5 markets
- NEVER pick based on odds alone

═══════════════════════════════════════
STEP 5 — OUTPUT
═══════════════════════════════════════
Return ONLY the JSON. No prose, no markdown fences, no explanation.

{json_template}
"""
        return prompt.strip(), meta

    # ------------------------------------------------------------------ #
    #  VALIDATE — extended with learned config                              #
    # ------------------------------------------------------------------ #

    def validate_match(self, match: dict, league: str, competition: str = "") -> dict | None:
        if not match:
            return None

        odd         = float(match.get("odd", 0))
        prob        = int(match.get("overall_prob", 0))
        sub_type_id = int(match.get("sub_type_id", 0))
        bet_pick    = match.get("bet_pick", "")
        start_time  = match.get("start_time", "")
        
        # ── 0. Remove bad or out of scope predictions ─────────────────────────────────
        if sub_type_id not in [1, 18, 29] or "under" in bet_pick.lower():
            return None

        # ── 1. Learned auto-blacklist ─────────────────────────────────
        for pattern in self.dynamic_cfg["auto_blacklisted"]:
            if pattern.lower() in league.lower():
                logger.info(
                    "Skipped (learned blacklist) [%s] pattern='%s'",
                    league, pattern
                )
                return None

        # ── 2. Learned min_prob boost ─────────────────────────────────
        boost_key = f"{league}|{bet_pick}"
        boosted   = self.dynamic_cfg["boosted_min_prob"].get(boost_key)
        if boosted and prob < boosted:
            logger.info(
                "Rejected (learned boost) [%s] prob=%d < boosted=%d",
                boost_key, prob, boosted
            )
            return None

        # ── 3. Learned bad hour filter ────────────────────────────────
        if start_time:
            try:
                dt   = datetime.strptime(start_time, "%Y-%m-%d %H:%M:%S") \
                       if isinstance(start_time, str) else start_time
                hour = dt.hour
                for bad in self.dynamic_cfg["bad_hours"]:
                    if (bad["hour"] == hour
                            and bad["bet_pick"].upper() == bet_pick.upper()):
                        logger.info(
                            "Skipped (bad hour) %02d:00 EAT | pick=%s | "
                            "historical win_rate=%.1f%%",
                            hour, bet_pick, bad["win_rate"]
                        )
                        return None
            except Exception:
                pass

        # ── 4. Standard tier + bet-type validation (unchanged) ────────
        tier = get_league_tier(league, competition)
        logger.info(
            "Tier [%s] → %s | min_prob=%d odd=[%.2f-%.2f]",
            league, tier["tier"], tier["min_prob"],
            tier["min_odd"], tier["max_odd"]
        )

        type_cfg = BET_TYPE_CONFIG.get(sub_type_id, {})
        if sub_type_id == 18:
            line_key = next(
                (k for k in type_cfg if k in bet_pick.lower().replace(" ", "_")),
                None
            )
            type_cfg = type_cfg.get(line_key, {}) if line_key else {}

        min_prob = max(
            tier.get("min_prob", MIN_PROB),
            type_cfg.get("min_prob", MIN_PROB)
        )
        min_odd = max(
            tier.get("min_odd", MIN_ODD),
            type_cfg.get("min_odd", MIN_ODD)
        )
        max_odd = min(
            tier.get("max_odd", MAX_ODD),
            type_cfg.get("max_odd", MAX_ODD)
        )

        passes = min_odd <= odd <= max_odd and prob >= min_prob
        if not passes:
            logger.info(
                "Rejected [%s] odd=%.2f prob=%d | "
                "limits: prob>=%d odd=[%.2f-%.2f]",
                league, odd, prob, min_prob, min_odd, max_odd
            )
            
        return match if passes else None
    
    # ------------------------------------------------------------------ #
    #  NORMALIZE                                                           #
    # ------------------------------------------------------------------ #

    def extract_json_from_response(self, response):
        logger.info("Raw AI response:\n%s", response)
        
        pattern = r'```json\s*(.*?)\s*```'
        match = re.search(pattern, response, re.DOTALL)
        
        if match:
            json_str = match.group(1)
            return json.loads(json_str)
                
        return None

    def normalize_match(self, match: dict, meta: dict) -> dict | None:
        try:            
            sub_type_id = int(match.get("sub_type_id", 0))
            prediction = str(match.get("prediction", "")).strip()
            
            # Normalize bet_pick
            bet_pick = prediction[:prediction.index('[')].strip() if '[' in prediction else prediction

            # Fix special_bet_value
            special_bet_value = f'total={bet_pick.lower().replace("over", "").replace("under", "").strip()}' if sub_type_id == 18 else ""

            # Fix outcome_id
            home = meta.get("home_team", "").upper()
            away = meta.get("away_team", "").upper()
            match["bet_pick"] = bet_pick.upper()
            match["special_bet_value"] = special_bet_value.lower()
            
            if match["bet_pick"].strip() == "OVER":                
                match["bet_pick"] = "OVER 1.5" 
                match["special_bet_value"] ="total=1.5" 
                
            pick = match["bet_pick"]
            
            match["outcome_id"] = (
                1  if pick == home else
                2  if pick == "DRAW" else
                3  if pick == away else
                12 if "OVER" in pick else
                13 if "UNDER" in pick else
                74 if pick in ("YES", "GG") else
                76 if pick in ("NO", "NG") else 
                0
            )

            # Fix prediction label
            prediction_map = {1: "1X2", 18: "TOTAL", 29: "BTTS"}
            match["prediction"] = prediction_map.get(sub_type_id, prediction)

            # Validate with league awareness
            league = meta.get("category", "")
            return match, league

        except (json.JSONDecodeError, KeyError, ValueError) as e:
            logger.error("normalize_response failed: %s", e)
            return None, None

    # ------------------------------------------------------------------ #
    #  PREDICT SINGLE MATCH                                                #
    # ------------------------------------------------------------------ #

    def predict_match(self, parent_match_id: int, gemini: Gemini) -> dict | None:
        predicted_match = None
        try:
            prompt, meta = self.prepare_prompt(parent_match_id)
            if not prompt:
                logger.info("Skipped match: %s", parent_match_id)
                return None

            logger.info("Predicting match %s — invoking AI...", parent_match_id)
            response, model = gemini.get_response(prompt)

            if response and '```json' in response:
                match = self.extract_json_from_response(response)                
                if match:
                    match, league = self.normalize_match(match, meta)
                    self.db.update_source_model(
                        parent_match_id, model, match["start_time"]
                    )
                    predicted_match = self.validate_match(match, league)

                if predicted_match:
                    self.db.insert_matches([predicted_match])
                    logger.info("Predicted: %s", predicted_match)                
                
                self.new_match_ids.remove(parent_match_id)
                time.sleep(10)
            
        except Exception as e:
            logger.error("predict_match error [%s]: %s", parent_match_id, e)

        return predicted_match

    # ------------------------------------------------------------------ #
    #  FETCH UPCOMING                                                      #
    # ------------------------------------------------------------------ #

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

    def chunk_list(self, lst, n):
        """Split list into n roughly equal chunks."""
        size = math.ceil(len(lst) / n)
        return [lst[i:i + size] for i in range(0, len(lst), size)]

    def predict_batch(self, match_id, gemini):
        """Process a batch of match IDs using a specific API key."""
        
        if not gemini.models:
            GEMINI_CLIENTS.remove(gemini) 
        
        result = self.predict_match(match_id, gemini=gemini)
        if result:
            return 1
                
        return 0
    
    # ------------------------------------------------------------------ #
    #  MAIN                                                                #
    # ------------------------------------------------------------------ #

    def __call__(self):
        predictions = 0

        try:
            last_prediction = None
            upcoming_ids = self.get_upcoming_match_ids(live=False, last_prediction=last_prediction)
            predicted_ids = self.db.fetch_predicted_match_ids()
            self.new_match_ids = [i for i in upcoming_ids if i not in predicted_ids]

            logger.info("Found %d unpredicted matches", len(self.new_match_ids))
            
            while self.new_match_ids and GEMINI_CLIENTS:
                match_ids = self.new_match_ids[0:len(GEMINI_CLIENTS)]

                with ThreadPoolExecutor(max_workers=len(GEMINI_CLIENTS)) as executor:
                    futures = {
                        executor.submit(self.predict_batch, match_id, gemini): gemini
                        for match_id, gemini in zip(match_ids, GEMINI_CLIENTS)
                    }

                    for future in as_completed(futures):
                        gemini = futures[future]
                        try:
                            count = future.result()
                            predictions += count
                            logger.info("Gemini client: %s completed with %d predictions", gemini.client.get("key"), count)
                        except Exception as e:
                            logger.error("Batch failed for key ...%s: %s", gemini, e)

                logger.info("Total predictions made: %d", predictions)

        except Exception as e:
            logger.error("Main loop error: %s", e)
            
            
            
        
    # def __call__(self):
    #     predictions = 0
    #     GEMINI_API_KEYS = os.getenv("GEMINI_API_KEYS").split(",")
    #     try:
    #         last_prediction = None
    #         upcoming_ids = self.get_upcoming_match_ids(live=False, last_prediction=last_prediction)
    #         predicted_ids = self.db.fetch_predicted_match_ids()
    #         self.new_match_ids = [i for i in upcoming_ids if i not in predicted_ids]

    #         logger.info("Found %d unpredicted matches", len(self.new_match_ids))

    #         for match_id in self.new_match_ids:
    #             result = self.predict_match(match_id)
    #             if result:                    
    #                 predictions += 1

    #     except Exception as e:
    #         logger.error("Main loop error: %s", e)

    #     if predictions > 0:
    #         logger.info("Sending push notification for %d predictions", predictions)
    #         OneSignal().send_push_notification(
    #             heading="🔥 New Predictions Just Dropped! 🔥",
    #             message=f"{predictions} New Predictions posted! Open App & Refresh!",
    #             image="https://tipspesa.vercel.app/static/puh-notification-image.JPG"
    #         )
    #     else:
    #         logger.warning("No matches predicted this run")