import concurrent.futures
import logging
import math
from itertools import combinations

from utils.betika import Betika
from utils.helper import Helper
from utils.db import Db

logger = logging.getLogger(__name__)

class SmartAutobet:
    def __init__(self):
        self.betika = Betika()
        self.db = Db()

    # =========================================================
    # 1. CORRELATION FILTER
    # =========================================================
    def correlation_filter(self, matches):
        """
        Removes highly correlated bets:
        - same league
        - same kickoff window
        """

        filtered = []
        used_leagues = set()
        used_time_blocks = set()

        for m in matches:
            time_block = m.kickoff.hour if m.kickoff else None

            if m.league in used_leagues:
                continue

            if time_block in used_time_blocks:
                continue

            filtered.append(m)
            used_leagues.add(m.league)
            used_time_blocks.add(time_block)

        return filtered

    # =========================================================
    # 2. EXPECTED VALUE CALC
    # =========================================================
    def ev(self, match):
        prob = match.overall_prob / 100
        return (prob * match.odd) - 1

    # =========================================================
    # 3. KELLY FRACTION (RISK MANAGER)
    # =========================================================
    def kelly_fraction(self, prob, odd):
        b = odd - 1
        q = 1 - prob
        return max((b * prob - q) / b, 0)

    # =========================================================
    # 4. OPTIMAL SLIP BUILDER (KNAPSACK + EV)
    # =========================================================
    def build_optimal_slips(self, matches, min_odds=2.0, max_legs=4):
        """
        Greedy + knapsack-inspired optimizer:
        - maximize EV
        - ensure slip odds >= min_odds
        """

        matches = sorted(
            matches, 
            key=lambda x: self.ev(x), 
            reverse=True
        )

        slips = []
        used = set()

        for m in matches:
            if m.match_id in used:
                continue

            best_slip = None
            best_ev = -999

            for r in range(2, max_legs + 1):
                for combo in combinations(matches, r):
                    if any(c.match_id in used for c in combo):
                        continue

                    total_odd = math.prod([c.odd for c in combo])
                    if total_odd < min_odds:
                        continue

                    ev_score = sum([self.ev(c) for c in combo])

                    if ev_score > best_ev:
                        best_ev = ev_score
                        best_slip = combo

            if best_slip:
                slips.append(list(best_slip))
                for c in best_slip:
                    used.add(c.match_id)

        return slips

    # =========================================================
    # 5. BANKROLL RISK MANAGER
    # =========================================================
    def calculate_stake(self, bankroll, slips):
        """
        Kelly + drawdown control hybrid
        """

        base_exposure = 0.5  # max 50% bankroll
        kelly_adjusted = []

        for slip in slips:
            probs = [m.overall_prob / 100 for m in slip]
            odds = [m.odd for m in slip]

            slip_prob = math.prod(probs)
            slip_odd = math.prod(odds)

            kelly = self.kelly_fraction(slip_prob, slip_odd)

            kelly_adjusted.append(max(kelly, 0))

        total_kelly = sum(kelly_adjusted)

        stakes = []

        for k in kelly_adjusted:
            if total_kelly == 0:
                stake = bankroll * base_exposure / len(slips)
            else:
                stake = bankroll * base_exposure * (k / total_kelly)

            stakes.append(max(1, stake))

        return stakes

    # =========================================================
    # 6. MAIN BETTING ENGINE
    # =========================================================
    def bet(self, profile):
        helper = Helper(phone=profile[0], password=profile[1])
        bankroll = helper.betika.balance
        
        if bankroll < 1:
            return

        matches = self.db.fetch_unplaced_matches(helper.betika.profile_id)

        if not matches:
            return

        # STEP 1: filter correlation
        # matches = self.correlation_filter(matches)

        # STEP 2: build optimal slips
        slips = self.build_optimal_slips(matches, min_odds=2.0)

        if not slips:
            logger.info("No valid EV-positive slips found")
            return

        # STEP 3: bankroll allocation (Kelly)
        stakes = self.calculate_stake(bankroll, slips)

        # STEP 4: execute bets
        for slip, stake in zip(slips, stakes):
            logger.info(
                "Placing slip: %d legs | stake=%.2f",
                len(slip), stake
            )

            helper.auto_bet(slip, max(1, int(stake)))

    # =========================================================
    # 7. EXECUTOR
    # =========================================================
    def __call__(self):
        with concurrent.futures.ThreadPoolExecutor() as executor:
            futures = [
                executor.submit(self.bet, profile)
                for profile in self.db.get_active_profiles()
            ]
            concurrent.futures.wait(futures)