# utils/performance_tracker.py
#
# Changes vs previous version:
#   • generate_dynamic_config() now merges DB-derived bad hours with the
#     static STATIC_BAD_HOURS from league_config so cold-start works correctly.
#   • auto-blacklist threshold raised to 55 % (was 50 %) — catches marginal
#     leagues earlier.
#   • boosted_min_prob threshold raised to 70 % (was 65 %) to capture more
#     borderline leagues before they accumulate losses.
#   • New: per-pick max_prob tracking — blocks over-confident AI picks that
#     the data shows are unreliable (Over 1.5 ≥ 91 wins only 76 %).
#   • New: get_pick_calibration() — returns actual win rate per prob bucket
#     per bet_pick for use in dynamic threshold adjustment.
#   • New: get_country_performance() — country-level Over 2.5 guard.

import logging
from datetime import datetime
from sqlalchemy import text
from utils.db import Db
from utils.league_config import STATIC_BAD_HOURS

logger = logging.getLogger(__name__)

# EAT = UTC+3
KICKOFF_REGIONS = {
    "americas": list(range(0, 8)),    # 00:00–07:59 EAT
    "europe":   list(range(8, 18)),   # 08:00–17:59 EAT
    "asia":     list(range(18, 24)),  # 18:00–23:59 EAT
}


def get_region(hour: int) -> str:
    for region, hours in KICKOFF_REGIONS.items():
        if hour in hours:
            return region
    return "unknown"


class PerformanceTracker:
    def __init__(self):
        self.db = Db()

    # ── Raw league performance ────────────────────────────────────────────
    def get_league_performance(self) -> list[dict]:
        """Reads directly from the existing league_performance view."""
        try:
            with self.db.engine.connect() as conn:
                rows = conn.execute(text("""
                    SELECT league, sub_type_id, bet_pick,
                           total, wins, win_rate, avg_odd
                    FROM league_performance
                    ORDER BY win_rate ASC
                """))
                results = [dict(r._mapping) for r in rows]
                logger.info(
                    "Loaded %d league/pick combos from league_performance",
                    len(results)
                )
                return results
        except Exception as e:
            logger.error("get_league_performance failed: %s", e)
            return []

    # ── Time-region performance ───────────────────────────────────────────
    def get_poor_time_regions(
        self,
        min_samples: int = 8,         # lowered from 10 to catch patterns earlier
        max_win_rate: float = 72.0    # raised from 60 → now catches 70.6 % hours
    ) -> list[dict]:
        """
        Finds kickoff hour + bet_pick combos with poor win rates.
        Threshold raised to 72 % so the 70.6 % (13:00 Over 1.5) and
        69.2 % (18:00 Over 1.5) slots are dynamically flagged once DB has data.
        """
        try:
            with self.db.engine.connect() as conn:
                rows = conn.execute(text("""
                    SELECT
                        EXTRACT(HOUR FROM kickoff)::INT  AS kickoff_hour,
                        bet_pick,
                        COUNT(*)                         AS total,
                        SUM(CASE WHEN status = 'WON' THEN 1 ELSE 0 END) AS wins,
                        ROUND(
                            100.0 * SUM(CASE WHEN status = 'WON' THEN 1 ELSE 0 END)
                            / COUNT(*), 1
                        )                                AS win_rate
                    FROM matches
                    WHERE status IN ('WON', 'LOST')
                    GROUP BY kickoff_hour, bet_pick
                    HAVING COUNT(*) >= :min_samples
                    AND ROUND(
                            100.0 * SUM(CASE WHEN status = 'WON' THEN 1 ELSE 0 END)
                            / COUNT(*), 1
                        ) < :max_win_rate
                    ORDER BY win_rate ASC
                """), {
                    "min_samples": min_samples,
                    "max_win_rate": max_win_rate,
                })
                results = [dict(r._mapping) for r in rows]
                logger.info(
                    "Found %d poor time/pick combos (<%s%% win rate)",
                    len(results), max_win_rate
                )
                return results
        except Exception as e:
            logger.error("get_poor_time_regions failed: %s", e)
            return []

    # ── Per-pick probability calibration ─────────────────────────────────
    def get_pick_calibration(self) -> dict:
        """
        Returns {bet_pick: {prob_bucket: actual_win_rate}} for picks with
        enough samples. Used to detect AI over-confidence at high prob values.
        """
        try:
            with self.db.engine.connect() as conn:
                rows = conn.execute(text("""
                    SELECT
                        bet_pick,
                        (overall_prob / 5) * 5               AS prob_bucket,
                        COUNT(*)                             AS total,
                        SUM(CASE WHEN status = 'WON' THEN 1 ELSE 0 END) AS wins
                    FROM matches
                    WHERE status IN ('WON', 'LOST')
                    GROUP BY bet_pick, prob_bucket
                    HAVING COUNT(*) >= 8
                    ORDER BY bet_pick, prob_bucket
                """))
                calibration: dict = {}
                for r in rows:
                    pick   = r._mapping["bet_pick"]
                    bucket = int(r._mapping["prob_bucket"])
                    wr     = round(
                        100.0 * int(r._mapping["wins"]) / int(r._mapping["total"]), 1
                    )
                    calibration.setdefault(pick, {})[bucket] = wr
                logger.info("Calibration data loaded for %d picks", len(calibration))
                return calibration
        except Exception as e:
            logger.error("get_pick_calibration failed: %s", e)
            return {}

    # ── Country-level Over 2.5 performance ───────────────────────────────
    def get_country_over25_performance(
        self,
        min_samples: int = 8,
        max_win_rate: float = 72.0
    ) -> set[str]:
        """
        Returns a set of lowercase country names where Over 2.5 win rate
        is below max_win_rate (with enough samples). Supplements the static
        OVER25_WEAK_COUNTRIES list.
        """
        try:
            with self.db.engine.connect() as conn:
                rows = conn.execute(text("""
                    SELECT country, total, wins
                    FROM (
                        SELECT
                            LOWER(SPLIT_PART(league, ' -', 1)) AS country,
                            COUNT(*)                            AS total,
                            SUM(CASE WHEN status = 'WON' THEN 1 ELSE 0 END) AS wins
                        FROM matches
                        WHERE status IN ('WON', 'LOST')
                          AND bet_pick = 'OVER 2.5'
                        GROUP BY LOWER(SPLIT_PART(league, ' -', 1))
                        HAVING COUNT(*) >= :min_samples
                    ) sub
                    ORDER BY wins::float / total ASC
                """), {"min_samples": min_samples})
                weak = set()
                for r in rows:
                    wr = 100.0 * int(r._mapping["wins"]) / int(r._mapping["total"])
                    if wr < max_win_rate:
                        weak.add(r._mapping["country"].strip())
                logger.info(
                    "Dynamic Over 2.5 weak countries: %s", weak
                )
                return weak
        except Exception as e:
            logger.error("get_country_over25_performance failed: %s", e)
            return set()

    # ── Main: generate dynamic config ────────────────────────────────────
    def generate_dynamic_config(self) -> dict:
        """
        Reads DB + merges with static fallbacks from league_config.
        Returns config dict consumed by predict.py at runtime.
        """
        config = {
            "auto_blacklisted":       set(),
            "boosted_min_prob":       {},
            "bad_hours":              list(STATIC_BAD_HOURS),  # start with static
            "weak_over25_countries":  set(),
            "prob_ceilings":          {},    # {bet_pick: max_prob}
        }

        # ── League performance ────────────────────────────────────────
        perf = self.get_league_performance()
        for p in perf:
            league   = p["league"] or ""
            bet_pick = p["bet_pick"] or ""
            win_rate = float(p["win_rate"] or 0)
            total    = int(p["total"] or 0)
            key      = f"{league}|{bet_pick}"

            if win_rate < 55.0 and total >= 8:
                config["auto_blacklisted"].add(league)
                logger.warning(
                    "Auto-blacklist: [%s] %s win_rate=%.1f%% (%d samples)",
                    league, bet_pick, win_rate, total
                )

            elif win_rate < 70.0 and total >= 8:
                config["boosted_min_prob"][key] = 90
                logger.info(
                    "Boosted min_prob → 90%% for [%s] win_rate=%.1f%% (%d samples)",
                    key, win_rate, total
                )

        # ── Time-region performance ───────────────────────────────────
        db_bad_hours = self.get_poor_time_regions(min_samples=8, max_win_rate=72.0)
        existing     = {(b["hour"], b["bet_pick"].upper()) for b in config["bad_hours"]}

        for b in db_bad_hours:
            hour     = int(b["kickoff_hour"])
            bet_pick = b["bet_pick"].upper()
            region   = get_region(hour)
            key      = (hour, bet_pick)
            if key not in existing:
                config["bad_hours"].append({
                    "hour":     hour,
                    "region":   region,
                    "bet_pick": bet_pick,
                    "win_rate": float(b["win_rate"]),
                })
                existing.add(key)
                logger.info(
                    "DB bad hour pattern: %02d:00 EAT (%s) | pick=%s | win_rate=%.1f%%",
                    hour, region, bet_pick, float(b["win_rate"])
                )

        # ── Country-level Over 2.5 guard ─────────────────────────────
        config["weak_over25_countries"] = self.get_country_over25_performance(
            min_samples=8, max_win_rate=72.0
        )

        # ── Prob calibration / ceilings ───────────────────────────────
        calibration = self.get_pick_calibration()
        for pick, buckets in calibration.items():
            # Find the first prob bucket where actual win rate drops below 75 %
            for bucket in sorted(buckets.keys(), reverse=True):
                if buckets[bucket] < 75.0 and bucket >= 90:
                    # Set ceiling one bucket below the failing one
                    ceiling = bucket - 1
                    config["prob_ceilings"][pick.upper()] = ceiling
                    logger.info(
                        "Prob ceiling set: %s → max_prob=%d "
                        "(bucket %d had win_rate=%.1f%%)",
                        pick, ceiling, bucket, buckets[bucket]
                    )
                    break

        logger.info(
            "Dynamic config ready — blacklisted=%d boosted=%d bad_hours=%d "
            "weak_countries=%d ceilings=%d",
            len(config["auto_blacklisted"]),
            len(config["boosted_min_prob"]),
            len(config["bad_hours"]),
            len(config["weak_over25_countries"]),
            len(config["prob_ceilings"]),
        )
        return config