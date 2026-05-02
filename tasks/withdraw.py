import concurrent.futures
import logging

from utils.helper import Helper  # ← use Helper like your bet() function does
from utils.db import Db

logger = logging.getLogger(__name__)


class Withdraw:
    def __init__(self):
        self.db = Db()
        self.min_balance = 1000   # minimum balance before withdrawal triggers
        self.max_withdraw = 300000  # hard cap per withdrawal

    def withdraw(self, profile):
        try:
            phone    = profile[0]
            password = profile[1]

            helper = Helper(phone=phone, password=password)
            balance = helper.betika.balance

            if balance < self.min_balance:
                logger.info(
                    "Skipping withdrawal for %s — balance %.2f below minimum %d",
                    phone, balance, self.min_balance
                )
                return

            # Tiered withdrawal: every 1000 in balance = 100 withdrawn
            tier   = int(balance // 1000)
            amount = tier * 100

            # Safety cap: never withdraw more than 40% of balance or hard max
            max_allowed = balance * 0.4
            amount = min(amount, max_allowed, self.max_withdraw)

            # Never withdraw less than 10 (avoid dust withdrawals)
            if amount < 50:
                logger.info(
                    "Skipping withdrawal for %s — amount %.2f too small",
                    phone, amount
                )
                return

            amount = int(amount)  # ensure integer for API

            logger.info(
                "Withdrawing for phone=%s | balance=%.2f | tier=%d | amount=%d",
                phone, balance, tier, amount
            )

            helper.betika.withdraw(amount)  # ← fixed double dot

        except Exception as e:
            logger.error("Withdraw failed for %s: %s", profile[0], e)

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