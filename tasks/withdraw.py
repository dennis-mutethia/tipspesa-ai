import concurrent.futures
import logging

from utils.helper import Helper  # ← use Helper like your bet() function does
from utils.db import Db

logger = logging.getLogger(__name__)


class Withdraw:
    def __init__(self):
        self.db = Db()
        self.min_withdraw = 50    # minimum withdrawal amount
        self.max_withdraw = 300000  # hard cap per withdrawal

    def withdraw(self, profile):
        try:
            phone    = profile[0]
            user_id  = profile[4]
            helper   = Helper(phone=phone, password=profile[1], profile_id=profile[2], token=profile[3], user_id=user_id)
            
            profile_summary = self.db.fetch_profile_summary(profile_id=profile[2], user_id=user_id, day=1)
            profit = profile_summary[1] - (profile_summary[0] - profile_summary[2])  # profit = winnings - open stakes
            
            if profit <= 0:
                logger.info(
                    "Skipping withdrawal for user: %s — No profit (Loss: %.2f)",
                    user_id, abs(profit)
                )
                return
            
            amount = profit * 0.5  # ← withdraw 50% of profit, not balance
            amount = int(min(amount, self.max_withdraw))

            # Never withdraw less than 10 (avoid dust withdrawals)
            if amount < self.min_withdraw:
                logger.info(
                    "Skipping withdrawal for user: %s — amount %.2f too small",
                    user_id, amount
                )
                return

            logger.info(
                "Withdrawing for user_id=%s | amount=%d",
                user_id, amount
            )

            helper.betika.withdraw(amount)  # ← fixed double dot

        except Exception as e:
            logger.error("Withdraw failed for user: %s: %s", user_id, e)

    def __call__(self):
        try:
            profiles = self.db.get_active_profiles()
            if not profiles:
                logger.warning("No active profiles found for withdrawal")
                return

            logger.info("Running withdrawals for %d profiles", len(profiles))

            with concurrent.futures.ThreadPoolExecutor() as executor:
                threads = [
                    executor.submit(self.withdraw, profile)
                    for profile in profiles
                ]
                concurrent.futures.wait(threads)

        except Exception as e:
            logger.error("Withdraw __call__ error: %s", e)