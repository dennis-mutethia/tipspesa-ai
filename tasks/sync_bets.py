import concurrent.futures
import logging

from utils.helper import Helper  # ← use Helper like your bet() function does
from utils.db import Db

logger = logging.getLogger(__name__)


class SyncBets:
    def __init__(self):
        self.db = Db()

    def sync_bets(self, profile):
        phone=profile[0]
        profile_id=profile[2]
        
        try:
            helper = Helper(phone=phone, password=profile[1], profile_id=profile_id, token=profile[3])
            bets = helper.betika.get_bets()
            if bets:
                self.db.update_bets(profile_id, bets)
                logger.info("Synced %d bets for profile %s", len(bets), profile_id)   
            
            missing_betslips = self.db.fetch_missing_betslips(profile_id)
            if missing_betslips:
                logger.info("Found %d missing betslips for profile %s", len(missing_betslips), profile_id)
                for slip in missing_betslips:
                    slips = helper.betika.get_betslip(slip[0])
                    self.db.add_bet_slip(profile_id, slips, slip[0])

        except Exception as e:
            logger.error("Sync bets failed for %s: %s", profile[0], e)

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
            unique_profiles = list(seen.values())

            logger.info("Running sync for %d profiles", len(unique_profiles))
            
            max_workers = min(10, len(unique_profiles))
            with concurrent.futures.ThreadPoolExecutor(max_workers=max_workers) as executor:
                futures = {
                    executor.submit(self.sync_bets, profile): profile
                    for profile in unique_profiles
                }
                for future in concurrent.futures.as_completed(futures):
                    profile = futures[future]
                    try:
                        future.result()
                    except Exception as e:
                        logger.error("sync_bets failed for profile %s: %s", profile[1], e)

        except Exception as e:
            logger.error("Sync bets __call__ error: %s", e)