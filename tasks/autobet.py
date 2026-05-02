
import concurrent.futures
import logging
import time

from utils.betika import Betika
from utils.helper import Helper
from utils.db import Db


logger = logging.getLogger(__name__)

class Autobet:
    """
        main class
    """
    def __init__(self):
        self.betika = Betika()
        self.db = Db()
    
    def is_market_available(self, match):
        try:
            url = f'https://api.betika.com/v1/uo/match?parent_match_id={match.get("parent_match_id")}'
            match_details = self.betika.get_data(url)
            if not match_details:
                return None     
            
            for datum in match_details.get('data', []):
                if int(datum.get('sub_type_id')) == match.get("sub_type_id"):
                    for odd in datum.get('odds', []):
                        if odd.get('odd_key').lower() ==  match.get("bet_pick").lower():
                            match["odd"] = odd.get('odd_value')
                            return match
                        
        except Exception as e:
            logger.error(e)
            
        return None
        
    
    def bet(self, profile, min_total_odd=3.0):
        try:
            helper = Helper(phone=profile[0], password=profile[1])
            
            #max_stake = min(profile[2], helper.betika.balance)
            max_stake = helper.betika.balance / 2
            
            if max_stake >= 0:
                unplaced_matches = self.db.fetch_unplaced_matches(helper.betika.profile_id)
                
                available_matches = []
                for match in unplaced_matches:
                    match = self.is_market_available(match)
                    if match:
                        available_matches.append(match)
                
                if available_matches:
                    available_matches.sort(
                        key=lambda x: float(x.get("odd", 1.0)), 
                        reverse=True
                    )
                    
                    # ── Group matches into slips where total odd > min_total_odd ──
                    grouped_matches = self._group_by_min_odd(available_matches, min_total_odd)
                    
                    if grouped_matches:
                        stake = int(max_stake / len(grouped_matches))
                        
                        for matches in grouped_matches:
                            total_odd = self._calc_total_odd(matches)
                            logger.info(
                                "Placing bet slip: %d matches | total odd=%.2f | stake=%d",
                                len(matches), total_odd, max(1, stake)
                            )
                            helper.auto_bet(matches, max(1, stake), max(1, max_stake))
                            time.sleep(2)
                    else:
                        logger.info(
                            "No slip reached min_total_odd=%.2f for profile: %s",
                            min_total_odd, helper.betika.phone
                        )
                else:
                    logger.info("No available matches for profile: %s", helper.betika.phone)
            else:
                logger.info(
                    "Betika Balance too low: %s - profile: %s",
                    helper.betika.balance, helper.betika.phone
                )
        
        except Exception as e:
            logger.error(e)


    def _calc_total_odd(self, matches: list) -> float:
        """Multiply all odds together to get combined slip odd."""
        total = 1.0
        for match in matches:
            try:
                total *= float(match.get("odd", 1.0))
            except (ValueError, TypeError):
                pass
        return round(total, 2)


    def _group_by_min_odd(self, matches: list, min_total_odd: float) -> list[list]:
        """
        Greedily group matches into slips where combined odd >= min_total_odd.
        
        Strategy:
        - Walk through matches accumulating odds
        - When total odd crosses min_total_odd, close the slip and start a new one
        - Discard any trailing slip that didn't reach min_total_odd
        """
        grouped = []
        current_slip = []
        current_odd = 1.0

        for match in matches:
            try:
                odd = float(match.get("odd", 1.0))
            except (ValueError, TypeError):
                odd = 1.0

            current_slip.append(match)
            current_odd *= odd

            if current_odd >= min_total_odd:
                grouped.append(current_slip)
                logger.info(
                    "Slip closed: %d matches, total odd=%.2f",
                    len(current_slip), round(current_odd, 2)
                )
                # Reset for next slip
                current_slip = []
                current_odd = 1.0

        # Trailing matches that didn't reach min_total_odd — discard
        if current_slip:
            logger.info(
                "Discarded %d matches (total odd=%.2f < min=%.2f)",
                len(current_slip), round(current_odd, 2), min_total_odd
            )

        return grouped
                
                    
    def __call__(self):
        # Use ThreadPoolExecutor to spawn a thread for each profile
        with concurrent.futures.ThreadPoolExecutor() as executor:
            threads = [
                executor.submit(self.bet, profile, min_total_odd=2) 
                for profile in self.db.get_active_profiles()
            ]

            # Wait for all threads to finish
            concurrent.futures.wait(threads)
        