# utils/performance_tracker.py

import logging
from datetime import datetime
from sqlalchemy import text
from utils.db import Db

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

    # ── Raw league performance from existing view ─────────────────────
    def get_league_performance(self) -> list[dict]:
        """Reads directly from your existing league_performance view."""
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

    # ── Time-region performance from matches table ────────────────────
    def get_poor_time_regions(
        self,
        min_samples: int = 10,
        max_win_rate: float = 60.0
    ) -> list[dict]:
        """
        Finds kickoff hour + bet_pick combos with poor win rates.
        Uses EXTRACT(HOUR FROM kickoff) directly from matches table.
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

    # ── Main: generate dynamic config ────────────────────────────────
    def generate_dynamic_config(self) -> dict:
        """
        Reads league_performance + matches and returns a config dict
        that predict.py uses at runtime to self-improve.
        """
        config = {
            "auto_blacklisted": set(),   # league patterns to skip entirely
            "boosted_min_prob": {},      # "league|bet_pick" → new min_prob
            "bad_hours": [],             # [{hour, region, bet_pick, win_rate}]
        }

        perf = self.get_league_performance()

        for p in perf:
            league   = p["league"] or ""
            bet_pick = p["bet_pick"] or ""
            win_rate = float(p["win_rate"] or 0)
            total    = int(p["total"] or 0)
            key      = f"{league}|{bet_pick}"

            if win_rate < 50.0 and total >= 10:
                # Auto-blacklist — consistently terrible
                config["auto_blacklisted"].add(league)
                logger.warning(
                    "Auto-blacklist: [%s] %s win_rate=%.1f%% (%d samples)",
                    league, bet_pick, win_rate, total
                )

            elif win_rate < 65.0 and total >= 10:
                # Raise min_prob to 90 for this league+pick combo
                config["boosted_min_prob"][key] = 90
                logger.info(
                    "Boosted min_prob → 90%% for [%s] win_rate=%.1f%% (%d samples)",
                    key, win_rate, total
                )

        # Bad hour/region patterns
        bad_hours = self.get_poor_time_regions(min_samples=10, max_win_rate=60.0)
        for b in bad_hours:
            hour   = int(b["kickoff_hour"])
            region = get_region(hour)
            config["bad_hours"].append({
                "hour":     hour,
                "region":   region,
                "bet_pick": b["bet_pick"],
                "win_rate": float(b["win_rate"]),
            })
            logger.info(
                "Bad hour pattern: %02d:00 EAT (%s) | pick=%s | win_rate=%.1f%%",
                hour, region, b["bet_pick"], b["win_rate"]
            )

        logger.info(
            "Dynamic config ready — blacklisted=%d boosted=%d bad_hours=%d",
            len(config["auto_blacklisted"]),
            len(config["boosted_min_prob"]),
            len(config["bad_hours"]),
        )
        return config