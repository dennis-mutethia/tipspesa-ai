import concurrent.futures
import logging
import math

from utils.betika import Betika
from utils.helper import Helper
from utils.db import Db

logger = logging.getLogger(__name__)

MAX_BANKROLL = 10000  # cap bankroll for Kelly calculations to prevent overbetting

USABLE_BANKROLL_PERC = 0.7 #use 70% of bankroll

MIN_ODD = 1.33  # minimum odd threshold for a slip (single or combined) to be considered for betting

class Autobet:
    def __init__(self):
        self.betika       = Betika()
        self.db = Db()

              
    def is_odd_available(self, parent_match_id: int, sub_type_id: int, odd_key: str) -> bool | None:
        logger.info("picking match %s ...", parent_match_id)
        url = f'https://api.betika.com/v1/uo/match?parent_match_id={parent_match_id}'
        match_details = self.betika.get_data(url)
        if not match_details:
            return False

        meta = match_details.get('meta')
        if not meta:
            return False        
        
        try:     
            for datum in match_details.get('data', []):
                if int(datum.get('sub_type_id')) == sub_type_id: 
                    for odd in datum.get('odds', []):
                        if odd.get('odd_key') == odd_key:
                            return True            

        except Exception as e:
            logger.error("duo_analyst error [%s vs %s]: %s", meta.get('home_team'), meta.get('away_team'), e)
        
        return False         
                
    # =========================================================
    # 1. CORRELATION FILTER
    # =========================================================
    def correlation_filter(self, matches):
        """
        Removes highly correlated bets:
        - same league
        - same kickoff window (hour)
        """
        filtered = []
        used_leagues = set()
        used_time_blocks = set()

        for m in matches:
            time_block = m.kickoff.hour if m.kickoff else None

            if m.league in used_leagues:
                logger.info(
                    "Correlation filter — skipping %s (league '%s' already used)",
                    m.match_id, m.league
                )
                continue

            if time_block in used_time_blocks:
                logger.info(
                    "Correlation filter — skipping %s (time block %s already used)",
                    m.match_id, time_block
                )
                continue

            filtered.append(m)
            used_leagues.add(m.league)
            used_time_blocks.add(time_block)

        logger.info(
            "Correlation filter: %d → %d matches (removed %d)",
            len(matches), len(filtered), len(matches) - len(filtered)
        )
        return filtered

    # =========================================================
    # 2. EXPECTED VALUE CALC
    # =========================================================
    def ev(self, match):
        prob = match.overall_prob / 100
        ev_score = (prob * match.odd) - 1
        logger.info(
            "EV [%s] prob=%.2f odd=%.2f → EV=%.4f",
            getattr(match, 'match_id', '?'), prob, match.odd, ev_score
        )
        return ev_score

    # =========================================================
    # 3. KELLY FRACTION (RISK MANAGER)
    # =========================================================
    def kelly_fraction(self, prob, odd):
        b = odd - 1
        q = 1 - prob
        kelly = max((b * prob - q) / b, 0)
        logger.info(
            "Kelly: prob=%.2f odd=%.2f → fraction=%.4f",
            prob, odd, kelly
        )
        return kelly

    # =========================================================
    # 4. KICKOFF-ORDERED SLIP BUILDER
    # =========================================================
    def build_kickoff_slips(self, matches):
        """
        Simple slip builder ordered by kickoff time:
        - Sorts all matches by kickoff time ascending (earliest games first).
        - Skips any match whose market is unavailable (odd is None/0).

        Args:
            matches:       list of match objects with .kickoff, .odd, .match_id

        Returns:
            list of slips, where each slip is a list of match objects
        """
        logger.info(
            "Building kickoff-ordered slips: %d matches | MIN_ODD=%s",
            len(matches), MIN_ODD
        )        
        
        slips = []        
        current_slip = []
        current_total_odd = 1.0
        for match in matches:
            current_slip.append(match)
            current_total_odd *= match.odd

            # Check if we've hit the target odd
            if current_total_odd >= MIN_ODD:
                slips.append(current_slip)
                
                # Logging for the completed slip
                logger.info(
                    "Slip %d: %d legs | total_odd=%.2f | kickoffs=%s | matches=%s",
                    len(slips),
                    len(current_slip),
                    current_total_odd,
                    [str(m.kickoff) for m in current_slip],
                    [getattr(m, 'match_id', '?') for m in current_slip]
                )
                
                # Reset for the next slip
                current_slip = []
                current_total_odd = 1.0

        logger.info(
            "Slip builder complete: %d slips built from %d available matches. Total Odd: %s",
            len(slips), len(matches), current_total_odd
        )
        
        return slips

    # =========================================================
    # 5. BANKROLL RISK MANAGER
    # =========================================================
    def calculate_stake(self, bankroll, slips):
        """Kelly + drawdown control hybrid."""
        bankrup = min(bankroll, MAX_BANKROLL)  # cap bankroll for Kelly to prevent overbetting
        
        logger.info(
            "Calculating stakes: bankroll=%.2f | %d slips",
            bankroll, len(slips)
        )

        base_exposure = 0.5  # max 50% bankroll at risk total
        kelly_adjusted = []

        for i, slip in enumerate(slips):
            probs    = [m.overall_prob / 100 for m in slip]
            odds     = [m.odd for m in slip]
            slip_prob = math.prod(probs)
            slip_odd  = math.prod(odds)
            kelly     = self.kelly_fraction(slip_prob, slip_odd)
            kelly_adjusted.append(max(kelly, 0))

            logger.info(
                "Slip %d: slip_prob=%.4f slip_odd=%.2f kelly=%.4f",
                i + 1, slip_prob, slip_odd, kelly
            )

        total_kelly = sum(kelly_adjusted)
        logger.info("Total kelly across all slips: %.4f", total_kelly)

        stakes = []
        for i, k in enumerate(kelly_adjusted):
            if total_kelly == 0:
                stake = bankroll * base_exposure / len(slips)
            else:
                stake = bankroll * base_exposure * (k / total_kelly)

            stake = max(1, stake)
            stakes.append(stake)

            logger.info(
                "Slip %d stake: %.2f (kelly_share=%.4f of bankroll=%.2f)",
                i + 1, stake, k, bankroll
            )

        logger.info(
            "Total exposure: %.2f / %.2f (%.1f%%)",
            sum(stakes), bankroll, (sum(stakes) / bankroll * 100) if bankroll else 0
        )
        return stakes

    # =========================================================
    # 6. MAIN BETTING ENGINE
    # =========================================================
    def bet(self, profile):
        """
        Args:
            profile:      (phone, password) tuple
        """
        phone = profile[0]
        user_id=profile[4]
        user = self.db.get_user_by_id(user_id=user_id)
        
        try:
            logger.info("── Starting bet cycle for user: %s ──", user.phone)

            helper = Helper(phone=phone, password=profile[1], profile_id=profile[2], token=profile[3], user_id=user_id)
            
            bankroll = self.db.fetch_user_summary(user_id=user_id)[4]
            logger.info("User %s | balance=%.2f", user.phone, bankroll)

            if bankroll < 1:
                logger.warning(
                    "Skipping %s — balance %.2f too low", user.phone, bankroll
                )
                return
                        
            matches = self.db.fetch_unplaced_matches(user_id=user_id)
            logger.info(
                "User %s | %d unplaced matches fetched",
                user.phone, len(matches) if matches else 0
            )

            if not matches:
                logger.info("No unplaced matches for user: %s", user.phone)
                return
            

            # Filter out matches with unavailable markets (no valid odd)
            available = []
            for m in matches:
                if not self.is_odd_available(m.parent_match_id, m.sub_type_id, m.bet_pick):
                    logger.info(
                        "Market unavailable — skipping match %s (odd=%s)",
                        getattr(m, 'match_id', '?'), m.odd
                    )
                    continue
                available.append(m)

            logger.info(
                "Market check: %d/%d matches have valid odds",
                len(available), len(matches)
            )

            if not available:
                logger.warning("No matches with available markets.")
                return []

            # Sort by kickoff time ascending (None kickoffs go to the end)
            available.sort(key=lambda m: m.kickoff if m.kickoff else float('inf'))
            

            # STEP 1: correlation filter (uncomment to enable)
            # matches = self.correlation_filter(matches)

            # STEP 2: build kickoff-ordered slips
            slips = self.build_kickoff_slips(available)

            if not slips:
                logger.info(
                    "No valid slips found for user: %s", user.phone
                )
                return

            logger.info(
                "User %s | %d slips ready to place", user.phone, len(slips)
            )

            # STEP 3: bankroll allocation (Kelly)
            usable = bankroll * USABLE_BANKROLL_PERC
            stakes = self.calculate_stake(usable, slips)

            # STEP 4: execute bets
            for i, (slip, stake) in enumerate(zip(slips, stakes)):
                total_odd = math.prod([m.odd for m in slip])
                leg_picks = [
                    f"{getattr(m, 'bet_pick', '?')} @ {m.odd}"
                    for m in slip
                ]
                logger.info(
                    "Placing slip %d/%d | legs=%d | total_odd=%.2f | stake=%d | picks=%s",
                    i + 1, len(slips),
                    len(slip),
                    total_odd,
                    max(1, int(stake)),
                    leg_picks
                )
                
                if usable >= stake:
                    helper.auto_bet(slip, max(1, int(stake)), user_id)
                    usable -= stake

            logger.info("── Bet cycle complete for user: %s ──", user.phone)

        except Exception as e:
            logger.error("Bet cycle failed for user %s: %s", user.phone, e)

    # =========================================================
    # 7. EXECUTOR
    # =========================================================
    def __call__(self):
        try:
            profiles = self.db.get_active_profiles()
            if not profiles:
                logger.warning("No active accounts found for sync")
                return

            # Deduplicate by profile[1] — O(n), preserves order
            seen = {}
            for profile in profiles:
                if profile[1] not in seen:
                    seen[profile[1]] = profile
            
            with concurrent.futures.ThreadPoolExecutor() as executor:
                futures = [
                    executor.submit(Helper, profile[0], profile[1], profile[2], profile[3])
                    for profile in list(seen.values())
                ]
                concurrent.futures.wait(futures)
            

            logger.info("Autobet starting — %d profiles", len(profiles))

            with concurrent.futures.ThreadPoolExecutor() as executor:
                futures = [
                    executor.submit(self.bet, profile)
                    for profile in profiles
                ]
                concurrent.futures.wait(futures)

            logger.info("Autobet complete — all profiles processed")

        except Exception as e:
            logger.error("Autobet executor error: %s", e)