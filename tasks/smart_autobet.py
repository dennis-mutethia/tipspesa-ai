import concurrent.futures
import logging
import math
from itertools import combinations

from utils.helper import Helper
from utils.db import Db

logger = logging.getLogger(__name__)


class SmartAutobet:
    def __init__(self):
        self.db = Db()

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
                logger.debug(
                    "Correlation filter — skipping %s (league '%s' already used)",
                    m.match_id, m.league
                )
                continue

            if time_block in used_time_blocks:
                logger.debug(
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
        logger.debug(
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
        logger.debug(
            "Kelly: prob=%.2f odd=%.2f → fraction=%.4f",
            prob, odd, kelly
        )
        return kelly

    # =========================================================
    # 4. OPTIMAL SLIP BUILDER (KNAPSACK + EV)
    # =========================================================
    def build_optimal_slips(self, matches, min_odds=2.0, max_legs=4):
        """
        Greedy + knapsack-inspired optimizer:
        - maximize EV
        - ensure slip odds >= min_odds
        """
        logger.info(
            "Building optimal slips: %d matches | min_odds=%.2f | max_legs=%d",
            len(matches), min_odds, max_legs
        )

        matches = sorted(matches, key=lambda x: self.ev(x), reverse=True)
        logger.debug(
            "Matches sorted by EV: %s",
            [(getattr(m, 'match_id', '?'), round(self.ev(m), 4)) for m in matches]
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
                total_odd = math.prod([c.odd for c in best_slip])
                logger.info(
                    "Slip found: %d legs | total_odd=%.2f | EV=%.4f | matches=%s",
                    len(best_slip),
                    total_odd,
                    best_ev,
                    [getattr(c, 'match_id', '?') for c in best_slip]
                )
                slips.append(list(best_slip))
                for c in best_slip:
                    used.add(c.match_id)
            else:
                logger.debug(
                    "No valid slip found anchoring match %s",
                    getattr(m, 'match_id', '?')
                )

        logger.info(
            "Slip builder complete: %d slips built from %d matches",
            len(slips), len(matches)
        )
        return slips

    # =========================================================
    # 5. BANKROLL RISK MANAGER
    # =========================================================
    def calculate_stake(self, bankroll, slips):
        """Kelly + drawdown control hybrid."""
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

            logger.debug(
                "Slip %d: slip_prob=%.4f slip_odd=%.2f kelly=%.4f",
                i + 1, slip_prob, slip_odd, kelly
            )

        total_kelly = sum(kelly_adjusted)
        logger.debug("Total kelly across all slips: %.4f", total_kelly)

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
        phone = profile[0]
        try:
            logger.info("── Starting bet cycle for profile: %s ──", phone)

            helper   = Helper(phone=phone, password=profile[1])
            bankroll = helper.betika.balance

            logger.info("Profile %s | balance=%.2f", phone, bankroll)

            if bankroll < 1:
                logger.warning(
                    "Skipping %s — balance %.2f too low", phone, bankroll
                )
                return

            matches = self.db.fetch_unplaced_matches(helper.betika.profile_id)
            logger.info(
                "Profile %s | %d unplaced matches fetched",
                phone, len(matches) if matches else 0
            )

            if not matches:
                logger.info("No unplaced matches for profile: %s", phone)
                return

            # STEP 1: correlation filter (uncomment to enable)
            # matches = self.correlation_filter(matches)

            # STEP 2: build optimal slips
            slips = self.build_optimal_slips(matches, min_odds=2.0)

            if not slips:
                logger.info(
                    "No EV-positive slips found for profile: %s", phone
                )
                return

            logger.info(
                "Profile %s | %d slips ready to place", phone, len(slips)
            )

            # STEP 3: bankroll allocation (Kelly)
            stakes = self.calculate_stake(bankroll, slips)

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
                helper.auto_bet(slip, max(1, int(stake)))

            logger.info("── Bet cycle complete for profile: %s ──", phone)

        except Exception as e:
            logger.error("Bet cycle failed for profile %s: %s", phone, e)

    # =========================================================
    # 7. EXECUTOR
    # =========================================================
    def __call__(self):
        try:
            profiles = self.db.get_active_profiles()
            if not profiles:
                logger.warning("No active profiles found — nothing to bet")
                return

            logger.info(
                "SmartAutobet starting — %d profiles", len(profiles)
            )

            with concurrent.futures.ThreadPoolExecutor() as executor:
                futures = [
                    executor.submit(self.bet, profile)
                    for profile in profiles
                ]
                concurrent.futures.wait(futures)

            logger.info("SmartAutobet complete — all profiles processed")

        except Exception as e:
            logger.error("SmartAutobet executor error: %s", e)