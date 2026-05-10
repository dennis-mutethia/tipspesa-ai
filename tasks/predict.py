# tasks/predict.py
#
# Changes vs previous version:
#   • validate_match: UNDER 2.5 and UNDER 3.5 re-enabled (85-87 % win rates)
#   • validate_match: Over 2.5 country guard added
#   • validate_match: odd-conditional prob overrides applied per BET_TYPE_CONFIG
#   • validate_match: max_prob ceiling check added (blocks over-confident picks)
#   • validate_match: prob ceiling from dynamic_cfg["prob_ceilings"] applied
#   • validate_match: BTTS/YES/NO explicitly rejected until data improves
#   • normalize_match: bet_pick normalisation more robust (handles "YES"/"GG")
#   • prepare_prompt: prompt tightened — explicit sparse-data rules for Over 2.5
#   • predict_match: extract_json_from_response now also handles bare JSON
#     (no ```json fence) so missed-fence responses aren't silently dropped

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

from utils.league_config import (
    get_league_tier,
    BLACKLISTED_LEAGUES,
    BET_TYPE_CONFIG,
    OVER25_WEAK_COUNTRIES,
    is_blacklisted,
    is_over25_weak_country,
    STATIC_BAD_HOURS,
)

logger = logging.getLogger(__name__)

MIN_PROB = 80
MIN_ODD  = 1.15
MAX_ODD  = 1.75

# Picks that are explicitly excluded regardless of odds/prob.
# Under 4.5 stays blocked (68.4 % win rate).
# BTTS/YES/NO blocked until ≥30 samples.
EXCLUDED_PICKS = {"UNDER 4.5", "YES", "NO", "GG", "NG", "BOTH TEAMS TO SCORE"}


class Predict:
    def __init__(self):
        load_dotenv()
        self.betika       = Betika()
        self.db           = Db()
        self.dynamic_cfg  = PerformanceTracker().generate_dynamic_config()
        self.new_match_ids = []
        self.gemini_clients = [
            Gemini(api_key) for api_key in os.getenv("GEMINI_API_KEYS").split(",")
        ]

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

        league      = meta.get('category', '')
        competition = meta.get('competition_name', '')

        if any(b.lower() in league.lower() for b in BLACKLISTED_LEAGUES):
            logger.info("Skipping blacklisted league: %s", league)
            return None, None

        markets = []
        for datum in match_details.get('data', []):
            sub_type_id = int(datum.get('sub_type_id', 0))
            if sub_type_id in [1, 18]:
                market = {
                    "sub_type_id": sub_type_id,
                    "prediction": datum.get('name'),
                    "odds": [
                        {
                            "odd_key":           odd.get('odd_key'),
                            "odd_value":         odd.get('odd_value'),
                            "special_bet_value": odd.get('special_bet_value'),
                            "outcome_id":        odd.get('outcome_id'),
                        }
                        for odd in datum.get('odds', [])
                    ],
                }
                markets.append(market)

        if not markets:
            logger.warning("No markets found for: %s", parent_match_id)
            return None, None

        tier_config = get_league_tier(league, competition)

        def calc_prob(odd_value):
            try:
                return round((1 / float(odd_value)) * 100 * 0.92, 1)
            except (ValueError, ZeroDivisionError):
                return 0.0

        market_labels = {"1": "MARKET A — 1X2", "18": "MARKET B — TOTAL GOALS"}
        markets_section = ""
        for market in markets:
            label = market_labels.get(str(market['sub_type_id']),
                                      f"MARKET {market['sub_type_id']}")
            markets_section += f"\n{label} (subtype_id={market['sub_type_id']}):\n"
            for odd in market['odds']:
                key  = odd['odd_key']
                val  = odd['odd_value']
                spv  = f" [{odd['special_bet_value']}]" if odd['special_bet_value'] else ""
                prob = calc_prob(val)
                markets_section += f"  {key}{spv}: {val}  → adj. prob = {prob}%\n"

        # Determine if this is an Over 2.5 high-risk context
        is_weak_country = is_over25_weak_country(league)
        over25_warning  = (
            "\n⚠️  OVER 2.5 WARNING: This country/league has a poor Over 2.5 "
            "track record. Only recommend Over 2.5 if evidence is overwhelming "
            "(both teams avg ≥2.0 goals/game, H2H avg ≥3.0, no key absences). "
            "Otherwise default to Over 1.5.\n"
            if is_weak_country else ""
        )

        json_template = json.dumps({
            "parent_match_id":   meta.get('parent_match_id', parent_match_id),
            "match_id":          meta.get('match_id', ''),
            "start_time":        meta.get('start_time', ''),
            "home_team":         meta.get('home_team', ''),
            "away_team":         meta.get('away_team', ''),
            "category":          meta.get('category', ''),
            "competition_name":  meta.get('competition_name', ''),
            "overall_prob":      "<integer 0-100>",
            "sub_type_id":       "<sub_type_id from markets>",
            "prediction":        "<prediction name from markets>",
            "bet_pick":          "<odd_key from chosen outcome>",
            "odd":               "<odd_value as float>",
            "special_bet_value": "<special_bet_value or empty string>",
            "outcome_id":        "<outcome_id from chosen outcome>",
        }, indent=2)

        prompt = f"""
You are an elite soccer betting analyst. Analyse the match below using live web data and return the single highest-confidence betting outcome that passes all selection rules.

═══════════════════════════════════════
MATCH DETAILS
═══════════════════════════════════════
Competition : {meta.get('category')} — {meta.get('competition_name')}
Home Team   : {meta.get('home_team')}
Away Team   : {meta.get('away_team')}
Kick-off    : {meta.get('start_time')} EAT
League Tier : {tier_config['tier'].upper()} (data reliability indicator)
{over25_warning}
═══════════════════════════════════════
STEP 1 — DATA GATHERING (search the web for ALL of these)
═══════════════════════════════════════
Run every search below. Do not skip any.

1. "{meta.get('home_team')} vs {meta.get('away_team')} preview 2026"
2. "{meta.get('home_team')} last 5 matches 2026 {meta.get('competition_name')}"
3. "{meta.get('away_team')} last 5 matches 2026 {meta.get('competition_name')}"
4. "{meta.get('home_team')} {meta.get('away_team')} head to head H2H"
5. "{meta.get('home_team')} {meta.get('away_team')} injuries suspensions 2026"
6. "{meta.get('category')} {meta.get('competition_name')} standings 2025-26"
7. "{meta.get('home_team')} {meta.get('away_team')} average goals per game stats"
8. "{meta.get('home_team')} {meta.get('away_team')} betting tips prediction"

Extract per team:
- Last 5 results (W/D/L + goals each game)
- Home/away record this season
- Avg goals scored AND conceded per game
- Key injuries / suspensions
- League position and pressure (title/relegation)
- H2H last 5: scorelines + avg total goals

DATA QUALITY RULE: If fewer than 3 of the searches return usable stats,
set overall_prob ≤ 72 and only consider OVER 0.5 or OVER 1.5.
Do NOT fabricate statistics.

═══════════════════════════════════════
STEP 2 — ODDS & IMPLIED PROBABILITY
═══════════════════════════════════════
Formula: adjusted_prob = (1 / decimal_odd) × 100 × 0.92

{markets_section}

═══════════════════════════════════════
STEP 3 — ANALYSIS FRAMEWORK
═══════════════════════════════════════
Score each factor 1–10:

1. Home advantage     – {meta.get('home_team')} home record this season
2. Away form          – {meta.get('away_team')} away record this season
3. H2H goal trend     – high- or low-scoring history?
4. Motivation/stakes  – who needs points more?
5. Squad availability – injury/suspension impact (0 = many absences, 10 = full squad)
6. Combined avg goals – sum of both teams' avg goals/game (use 0 if unknown)
7. Data confidence    – how many of the 8 searches returned real stats? (1=none, 10=all 8)
8. Expert consensus   – majority tip direction from searches

overall_prob CALIBRATION RULES (strictly enforced):
• Must reflect your TRUE probability from evidence, not the implied prob.
• NEVER set overall_prob > 90 — historical data shows picks above 90 win
  only 76-82 % (the AI systematically over-estimates at the extremes).
• If data confidence (factor 7) < 5: cap overall_prob at 72.
• Over 2.5: only assign overall_prob ≥ 87 when BOTH avg goals/game > 1.6
  AND H2H avg total goals > 2.8. Otherwise cap at 84.
• Value gap = your prob − adjusted implied prob. Flag outcomes with gap ≥ +5 %.

═══════════════════════════════════════
STEP 4 — SELECTION RULES (all must pass)
═══════════════════════════════════════
ALLOWED picks: OVER 0.5, OVER 1.5, OVER 2.5, OVER 3.5,
               UNDER 2.5, UNDER 3.5, UNDER 5.5,
               1 (home win), DRAW, X (home/away code from odds list)

BLOCKED picks (never output): UNDER 4.5, YES, NO, GG, NG, BOTH TEAMS TO SCORE

Tier thresholds for this match:
  - Min true probability : {tier_config['min_prob']} %
  - Odd range            : {tier_config['min_odd']} – {tier_config['max_odd']}
  - Max overall_prob     : 90 (hard cap — see calibration rules)

Additional pick-specific guards:
  • Over 1.5: prefer odd range 1.15–1.30. If odd is 1.20–1.28, require prob ≥ 89.
  • Over 2.5: require odd ≥ 1.25. If odd is 1.35–1.40, require prob ≥ 90.
  • Under 2.5: require odd ≥ 1.25.
  • 1X2: min prob 78 %, max odd 1.55.

If no outcome passes all rules, return overall_prob = 0 and bet_pick = "NO_BET".

═══════════════════════════════════════
STEP 5 — OUTPUT
═══════════════════════════════════════
Return ONLY the JSON below. No prose, no markdown fences, no explanation.

{json_template}
"""
        return prompt.strip(), meta

    # ------------------------------------------------------------------ #
    #  VALIDATE                                                            #
    # ------------------------------------------------------------------ #

    def validate_match(self, match: dict, league: str, competition: str = "") -> dict | None:
        if not match:
            return None

        odd         = float(match.get("odd", 0))
        prob        = int(match.get("overall_prob", 0))
        sub_type_id = int(match.get("sub_type_id", 0))
        bet_pick    = match.get("bet_pick", "").upper().strip()
        start_time  = match.get("start_time", "")

        # ── 0. Scope check ────────────────────────────────────────────
        if sub_type_id not in [1, 18]:
            logger.info("Rejected — sub_type_id %d out of scope", sub_type_id)
            return None

        # ── 1. Explicitly excluded picks ─────────────────────────────
        if bet_pick in EXCLUDED_PICKS:
            logger.info("Rejected — excluded pick: %s", bet_pick)
            return None

        # ── 2. NO_BET signal from AI ─────────────────────────────────
        if bet_pick == "NO_BET" or prob == 0:
            logger.info("AI signalled NO_BET for this match")
            return None

        # ── 3. Learned auto-blacklist ─────────────────────────────────
        for pattern in self.dynamic_cfg["auto_blacklisted"]:
            if pattern.lower() in league.lower():
                logger.info(
                    "Skipped (learned blacklist) [%s] pattern='%s'",
                    league, pattern
                )
                return None

        # ── 4. Learned min_prob boost ─────────────────────────────────
        boost_key = f"{league}|{bet_pick}"
        boosted   = self.dynamic_cfg["boosted_min_prob"].get(boost_key)
        if boosted and prob < boosted:
            logger.info(
                "Rejected (learned boost) [%s] prob=%d < boosted=%d",
                boost_key, prob, boosted
            )
            return None

        # ── 5. Learned + static bad-hour filter ──────────────────────
        if start_time:
            try:
                dt = (
                    datetime.strptime(start_time, "%Y-%m-%d %H:%M:%S")
                    if isinstance(start_time, str)
                    else start_time
                )
                hour = dt.hour
                for bad in self.dynamic_cfg["bad_hours"]:
                    if bad["hour"] == hour and bad["bet_pick"].upper() == bet_pick:
                        logger.info(
                            "Skipped (bad hour) %02d:00 EAT | pick=%s | "
                            "historical win_rate=%.1f%%",
                            hour, bet_pick, bad["win_rate"]
                        )
                        return None
            except Exception:
                pass

        # ── 6. Over 2.5 country guard ─────────────────────────────────
        if "OVER 2.5" in bet_pick:
            # Merge static + dynamic weak country sets
            all_weak = OVER25_WEAK_COUNTRIES | self.dynamic_cfg.get(
                "weak_over25_countries", set()
            )
            if is_over25_weak_country(league) or any(
                w in league.lower() for w in all_weak
            ):
                logger.info(
                    "Skipped Over 2.5 — weak country pattern: [%s]", league
                )
                return None

        # ── 7. Prob ceiling check ─────────────────────────────────────
        # Static ceiling from BET_TYPE_CONFIG
        type_cfg    = BET_TYPE_CONFIG.get(sub_type_id, {})
        pick_lower  = bet_pick.lower().replace(" ", "_")
        if sub_type_id == 18:
            line_key    = next(
                (k for k in type_cfg if k in pick_lower), None
            )
            pick_cfg    = type_cfg.get(line_key, {}) if line_key else {}
        else:
            pick_cfg    = type_cfg

        static_max_prob = pick_cfg.get("max_prob", 98)

        # Dynamic ceiling from DB calibration
        dynamic_max_prob = self.dynamic_cfg.get("prob_ceilings", {}).get(bet_pick, 98)
        effective_max_prob = min(static_max_prob, dynamic_max_prob, 90)  # hard cap 90

        if prob > effective_max_prob:
            logger.info(
                "Rejected — prob %d > max_prob %d for %s",
                prob, effective_max_prob, bet_pick
            )
            return None

        # ── 8. Standard tier + bet-type thresholds ────────────────────
        tier = get_league_tier(league, competition)

        min_prob = max(
            tier.get("min_prob", MIN_PROB),
            pick_cfg.get("min_prob", MIN_PROB),
        )
        min_odd = max(
            tier.get("min_odd", MIN_ODD),
            pick_cfg.get("min_odd", MIN_ODD),
        )
        max_odd = min(
            tier.get("max_odd", MAX_ODD),
            pick_cfg.get("max_odd", MAX_ODD),
        )

        # ── 9. Odd-conditional prob overrides ─────────────────────────
        for override in pick_cfg.get("odd_prob_overrides", []):
            if override["odd_min"] <= odd < override["odd_max"]:
                min_prob = max(min_prob, override["min_prob"])
                logger.info(
                    "Odd-conditional override applied: odd=%.2f in [%.2f,%.2f) → "
                    "min_prob raised to %d",
                    odd, override["odd_min"], override["odd_max"], min_prob
                )

        passes = min_odd <= odd <= max_odd and prob >= min_prob
        logger.info(
            "[%s] %s | odd=%.2f prob=%d | limits: prob∈[%d,%d] odd∈[%.2f,%.2f] → %s",
            league, bet_pick, odd, prob,
            min_prob, effective_max_prob, min_odd, max_odd,
            "PASS" if passes else "REJECT",
        )
        return match if passes else None

    # ------------------------------------------------------------------ #
    #  NORMALIZE                                                           #
    # ------------------------------------------------------------------ #

    def extract_json_from_response(self, response: str) -> dict | None:
        logger.info("Raw AI response:\n%s", response)

        # Try fenced JSON first
        fence_match = re.search(r'```json\s*(.*?)\s*```', response, re.DOTALL)
        if fence_match:
            try:
                return json.loads(fence_match.group(1))
            except json.JSONDecodeError as e:
                logger.error("Fenced JSON parse error: %s", e)

        # Fallback: try to find a bare JSON object in the response
        bare_match = re.search(r'\{[\s\S]*\}', response)
        if bare_match:
            try:
                return json.loads(bare_match.group(0))
            except json.JSONDecodeError as e:
                logger.error("Bare JSON parse error: %s", e)

        logger.warning("No JSON found in AI response")
        return None

    def normalize_match(self, match: dict, meta: dict) -> tuple[dict | None, str | None]:
        try:
            sub_type_id = int(match.get("sub_type_id", 0))
            prediction  = str(match.get("prediction", "")).strip()
            bet_pick_raw = match.get("bet_pick", prediction)

            # Strip anything after '[' (e.g. "OVER 1.5 [total=1.5]" → "OVER 1.5")
            if '[' in str(bet_pick_raw):
                bet_pick_raw = bet_pick_raw[:bet_pick_raw.index('[')].strip()

            bet_pick = bet_pick_raw.upper().strip()

            # Common AI mis-outputs
            PICK_ALIASES = {
                "OVER":   "OVER 1.5",
                "UNDER":  "UNDER 3.5",
                "GG":     "YES",
                "NG":     "NO",
                "1": match.get("home_team"),
                "X": "DRAW",
                "2": match.get("away_team"),
                "OVER_1.5": "OVER 1.5",
                "OVER_2.5": "OVER 2.5",
                "OVER_3.5": "OVER 3.5",
                "UNDER_5.5": "UNDER 5.5",
                "UNDER_4.5": "UNDER 4.5",
                "UNDER_3.5": "UNDER 3.5",
                "UNDER_2.5": "UNDER 2.5",
            }
            bet_pick = PICK_ALIASES.get(bet_pick, bet_pick)

            # Fix special_bet_value for totals
            if sub_type_id == 18:
                number = (
                    bet_pick.replace("OVER", "")
                             .replace("UNDER", "")
                             .strip()
                )
                special_bet_value = f"total={number}" if number else ""
            else:
                special_bet_value = ""

            home = meta.get("home_team", "").upper()
            away = meta.get("away_team", "").upper()

            outcome_id = (
                1  if bet_pick.upper() == home      else
                2  if bet_pick.upper() == "DRAW"    else
                3  if bet_pick.upper() == away      else
                12 if "OVER"  in bet_pick.upper()   else
                13 if "UNDER" in bet_pick.upper()   else
                74 if bet_pick.upper() in ("YES", "GG") else
                76 if bet_pick.upper() in ("NO",  "NG") else
                0
            )

            prediction_map = {1: "1X2", 18: "TOTAL", 29: "BTTS"}
            match.update({
                "bet_pick":          bet_pick,
                "special_bet_value": special_bet_value.lower(),
                "outcome_id":        outcome_id,
                "prediction":        prediction_map.get(sub_type_id, prediction),
            })

            league = meta.get("category", "")
            return match, league

        except (json.JSONDecodeError, KeyError, ValueError) as e:
            logger.error("normalize_match failed: %s", e)
            return None, None

    # ------------------------------------------------------------------ #
    #  PREDICT SINGLE MATCH                                                #
    # ------------------------------------------------------------------ #

    def predict_match(self, parent_match_id: int, gemini: Gemini) -> dict | None:
        predicted_match = None
        try:
            prompt, meta = self.prepare_prompt(parent_match_id)
            if not prompt:
                if parent_match_id in self.new_match_ids:
                    self.new_match_ids.remove(parent_match_id)
                logger.info("Skipped match: %s", parent_match_id)
                return None

            logger.info("Predicting match %s — invoking AI...", parent_match_id)
            response, model = gemini.get_response(prompt)

            if response:
                match = self.extract_json_from_response(response)
                if match:
                    match, league = self.normalize_match(match, meta)
                    if match and league:
                        competition = meta.get("competition_name", "")
                        self.db.update_source_model(
                            parent_match_id, model, match["start_time"]
                        )
                        predicted_match = self.validate_match(match, league, competition)

                if predicted_match:
                    self.db.insert_matches([predicted_match])
                    logger.info("Accepted: %s | %s | odd=%.2f prob=%d",
                                predicted_match.get("bet_pick"),
                                predicted_match.get("category"),
                                float(predicted_match.get("odd", 0)),
                                int(predicted_match.get("overall_prob", 0)))
                else:
                    logger.info("Match %s did not pass validation", parent_match_id)

            if parent_match_id in self.new_match_ids:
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
                    "start_time":    datetime.strptime(
                        event.get('start_time'), '%Y-%m-%d %H:%M:%S'
                    ),
                    "parent_match_id": int(event.get('parent_match_id')),
                    "category":        event.get('category', ''),
                    "competition_name": event.get('competition_name', ''),
                }
                for event in events
            )

        sorted_matches = sorted(matches, key=lambda m: m['start_time'])

        filtered, skipped = [], 0
        for m in sorted_matches:
            if last_prediction and m['start_time'] < last_prediction:
                continue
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
        size = math.ceil(len(lst) / n)
        return [lst[i:i + size] for i in range(0, len(lst), size)]

    def predict_batch(self, match_id, gemini):
        if not gemini.models:
            if gemini in self.gemini_clients:
                self.gemini_clients.remove(gemini)
        result = self.predict_match(match_id, gemini=gemini)
        return 1 if result else 0

    # ------------------------------------------------------------------ #
    #  MAIN                                                                #
    # ------------------------------------------------------------------ #

    def __call__(self):
        predictions = 0
        try:
            last_prediction = None
            upcoming_ids    = self.get_upcoming_match_ids(
                live=False, last_prediction=last_prediction
            )
            predicted_ids   = self.db.fetch_predicted_match_ids()
            self.new_match_ids = [i for i in upcoming_ids if i not in predicted_ids]

            logger.info("Found %d unpredicted matches", len(self.new_match_ids))

            while self.new_match_ids and self.gemini_clients:
                match_ids = self.new_match_ids[: len(self.gemini_clients)]

                with ThreadPoolExecutor() as executor:
                    futures = {
                        executor.submit(self.predict_batch, match_id, gemini): gemini
                        for match_id, gemini in zip(match_ids, self.gemini_clients)
                    }
                    for future in as_completed(futures):
                        gemini = futures[future]
                        try:
                            count = future.result()
                            predictions += count
                            logger.info(
                                "Gemini client %s: +%d predictions",
                                gemini.client.get("key"), count
                            )
                        except Exception as e:
                            logger.error("Batch failed for %s: %s", gemini, e)

            logger.info("Total predictions made: %d", predictions)

        except Exception as e:
            logger.error("Main loop error: %s", e)