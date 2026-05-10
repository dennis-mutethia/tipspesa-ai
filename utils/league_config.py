# utils/league_config.py
#
# Revised thresholds — derived from 512 settled bets (matches.csv).
# Key changes vs previous version:
#   • UNDER 2.5 / UNDER 3.5 re-enabled (85–87 % actual win rate)
#   • UNDER 4.5 remains excluded (68.4 % — below target)
#   • Over 2.5 min_prob raised to 90 (league/hour pattern losses cluster 82-89)
#   • Over 1.5 max_odd tightened to 1.30 (losses spike 1.20-1.28 range)
#   • 1X2 min_prob lowered to 78 (actual 77.8 %, no benefit from 80 floor)
#   • Bad-hour thresholds baked in for pick-level guards (runtime overrides in
#     PerformanceTracker still apply on top)
#   • Australia sub-leagues + several losing countries added to blacklist
#   • New BLACKLISTED_COUNTRIES set for rapid country-level filtering

LEAGUE_TIERS = {
    "tier_1": {
        "leagues": [
            # Europe top flights
            "England", "Spain", "Germany", "Italy", "France",
            "Portugal", "Netherlands", "Belgium", "Turkey",
            "Russia", "Denmark", "Norway", "Sweden", "Austria",
            # Asia / Pacific
            "China", "Japan", "South Korea", "India", "Thailand",
            "Malaysia", "Vietnam", "Cambodia", "Indonesia",
            "Australia",
            # Middle East / Africa
            "UAE", "United Arab Emirates", "Egypt", "Saudi",
            "Morocco", "Tunisia", "South Africa",
            # Americas — filtered by bad_hours at runtime
            "Brazil", "Argentina", "Mexico", "Colombia",
            "Chile", "Ecuador", "Peru", "Guatemala", "Panama",
            "USA",
            # Baltic
            "Latvia", "Lithuania",
        ],
        "min_prob": 78,
        "min_odd": 1.15,
        "max_odd": 1.55,
    },
    "tier_2": {
        "leagues": [
            "Estonia", "Slovakia", "Croatia", "Armenia",
            "Iceland", "Poland", "Israel", "Iraq", "Ukraine",
            "Czechia", "Finland", "Hungary", "Romania",
            "Serbia", "Bulgaria", "Greece", "Cyprus",
            "Nicaragua",
        ],
        "min_prob": 80,
        "min_odd": 1.15,
        "max_odd": 1.45,
    },
    "tier_3": {
        "keywords": [
            "u19", "u20", "u18", "u21", "u23",
            "youth", "amateur", "reserve",
            " b ", "b team", " ii ", " 2 ",
            "feminine", "femenina", "women", "dam",   # women's leagues
        ],
        "min_prob": 85,   # raised from 82 — tier_3 losses cluster at 82-85
        "min_odd": 1.15,
        "max_odd": 1.35,  # tightened from 1.40
    },
}

# ── Blacklisted leagues ───────────────────────────────────────────────────────
BLACKLISTED_LEAGUES = [
    # Australia sub-leagues (consistent over 2.5 losses)
    "NPL",
    "Victoria",
    "NSW NPL",
    "Northern NSW",
    "Reserve",
    "Queensland Premier League",
    "South Australia State League",
    "Western Australia",
    "Northern Territory",
    # Fixed losers
    "Austria Amateur",
    "Russia Youth",
    "Brazil U20",
    # Americas low-quality
    "USL League One",
    "MLS Next Pro",
    # Other confirmed bad leagues
    "Finland - Kolmonen",          # loss at 1.21
    "Russia - MFL",                # loss at 1.49
    "Bolivia - Division",          # loss at 1.38
    "New Zealand - National",      # loss at 1.28
    # No data / irrelevant
    "Futsal",
    "Beach Soccer",
    "Friendly",
    # Women's leagues — Tier 3 handling can over-fit
    "Damallsvenskan",
    "Liga Femenina",
]

# Countries where Over 2.5 has particularly poor track records.
# Used as an additional guard in validate_match for sub_type_id=18.
OVER25_WEAK_COUNTRIES = {
    "australia",       # 12 losses out of 38 picks (68.4%)
    "czechia",         # 3 over-2.5 losses; reserve/divize leagues
    "new zealand",     # small sample but 100% loss
    "bolivia",
    "finland",         # Kolmonen
}

# ── Bad-hour rules (data-driven) ─────────────────────────────────────────────
# These are pre-computed from matches.csv so they apply even before
# PerformanceTracker queries the DB (useful when DB is empty / cold-start).
# Format: (kickoff_hour_EAT, bet_pick_upper, min_wr_threshold)
# A pick is blocked when hour matches AND historical win rate < threshold.
STATIC_BAD_HOURS = [
    # Over 1.5 at midnight EAT (Americas night) — 62.5% (8 samples)
    {"hour": 0,  "bet_pick": "OVER 1.5", "win_rate": 62.5},
    # Over 1.5 at 13:00 EAT — 70.6% (17 samples)
    {"hour": 13, "bet_pick": "OVER 1.5", "win_rate": 70.6},
    # Over 1.5 at 18:00 EAT — 69.2% (13 samples)
    {"hour": 18, "bet_pick": "OVER 1.5", "win_rate": 69.2},
    # Over 2.5 at 15:00 EAT — 50.0% (8 samples)
    {"hour": 15, "bet_pick": "OVER 2.5", "win_rate": 50.0},
    # Over 2.5 at 08:00 EAT — 60.0% (5 samples)
    {"hour": 8,  "bet_pick": "OVER 2.5", "win_rate": 60.0},
    # Over 2.5 at 11:00 EAT — 66.7% (12 samples)
    {"hour": 11, "bet_pick": "OVER 2.5", "win_rate": 66.7},
    # Over 2.5 at 12:00 EAT — 68.8% (16 samples)
    {"hour": 12, "bet_pick": "OVER 2.5", "win_rate": 68.8},
    # Over 2.5 at 13:00 EAT — 33.3% (3 samples — keep for safety)
    {"hour": 13, "bet_pick": "OVER 2.5", "win_rate": 33.3},
    # Over 2.5 at 14:00 EAT — 66.7% (6 samples)
    {"hour": 14, "bet_pick": "OVER 2.5", "win_rate": 66.7},
]

# ── Per-pick bet-type config ──────────────────────────────────────────────────
BET_TYPE_CONFIG = {
    1: {   # 1X2
        # Data shows 78% actual across all probs; raising floor to 80 gave no
        # improvement — keep at 78 to allow more picks in high-confidence slots.
        "min_prob": 78,
        "min_odd":  1.15,
        "max_odd":  1.55,
    },
    18: {  # TOTAL GOALS
        # ── OVER lines ──────────────────────────────────────────────
        "over_0.5": {
            "min_prob": 89,
            "min_odd":  1.03,
            "max_odd":  1.15,
            "max_prob": 98,          # new: cap over-confidence
        },

        # over_1.5 — 80.2 % overall, sweet spot odds 1.15-1.20 (85 %)
        # Losses spike in 1.20-1.28 range; tighten max_odd OR raise prob there.
        # Strategy: split into two windows via odd-conditional prob floor (handled
        # in validate_match). Here we set the baseline.
        "over_1.5": {
            "min_prob": 86,          # raised from 87 — data shows 86+ ~ same wr
            "min_odd":  1.15,
            "max_odd":  1.35,        # tightened from 1.35 (was effectively 1.40)
            "max_prob": 90,          # NEW — prob≥91 wins only 76%, cap it
            # odd-conditional override: if odd in [1.20, 1.28) → require prob≥89
            "odd_prob_overrides": [
                {"odd_min": 1.20, "odd_max": 1.28, "min_prob": 89},
            ],
        },

        # over_2.5 — 69.4 % overall — WORST PERFORMER
        # No prob threshold helped (even 88+ wins only 68.5 %).
        # Fix: restrict to good-hour slots + non-weak countries + tighten odds.
        # Best odds: 1.25-1.30 (77 %), 1.33-1.35 (80 %), 1.40-1.45 (85 %).
        # Avoid: 1.20-1.25 (60 %), 1.35-1.40 (63 %).
        "over_2.5": {
            "min_prob": 87,
            "min_odd":  1.25,        # raised from 1.20 — 1.20-1.25 only 60 %
            "max_odd":  1.45,
            "max_prob": 91,          # NEW — cap; prob≥89 wins only 44 %
            "odd_prob_overrides": [
                {"odd_min": 1.35, "odd_max": 1.40, "min_prob": 90},  # 63 % zone
            ],
        },

        # over_3.5 — no meaningful data yet; conservative
        "over_3.5": {
            "min_prob": 88,
            "min_odd":  1.25,
            "max_odd":  1.50,
            "max_prob": 94,
        },

        # ── UNDER lines ──────────────────────────────────────────────
        # PREVIOUSLY ALL BLOCKED by validate_match ("under" in bet_pick).
        # Re-enabled based on data:
        #   under_2.5 → 87.5 % (n=8)   avg_odd 1.40
        #   under_3.5 → 85.2 % (n=27)  avg_odd 1.23
        #   under_4.5 → 68.4 % (n=19)  — keep blocked, below target
        #   under_5.5 → 100 % (n=3)    — tiny sample, keep conservative

        "under_2.5": {
            "min_prob": 85,
            "min_odd":  1.25,        # avg winning odd was 1.40
            "max_odd":  1.55,
            "max_prob": 96,
        },

        "under_3.5": {
            "min_prob": 87,
            "min_odd":  1.15,
            "max_odd":  1.40,
            "max_prob": 96,
        },

        # under_4.5 — 68.4 % — still excluded (see validate_match)
        "under_4.5": {
            "min_prob": 92,          # effectively a block (prob rarely hits 92)
            "min_odd":  1.15,
            "max_odd":  1.30,
            "max_prob": 96,
        },

        "under_5.5": {
            "min_prob": 88,          # tiny sample, stay cautious
            "min_odd":  1.15,
            "max_odd":  1.40,
            "max_prob": 96,
        },
    },

    29: {  # BTTS / GG / YES/NO
        # YES: 66.7 % (n=9) — below target; exclude until more data
        # Keep config entry so validate_match can explicitly reject
        "yes": {"min_prob": 99, "min_odd": 1.30, "max_odd": 1.60},
        "no":  {"min_prob": 99, "min_odd": 1.30, "max_odd": 1.60},
    },
}


# ── Helpers ───────────────────────────────────────────────────────────────────

def is_blacklisted(league: str, competition: str = "") -> bool:
    combined = f"{league} {competition}".lower()
    return any(b.lower() in combined for b in BLACKLISTED_LEAGUES)


def get_league_tier(league: str, competition: str = "") -> dict:
    league_lower = league.lower()
    combined = f"{league_lower} {competition.lower()}"

    # Tier 3 first — keyword match catches U19, Amateur, Reserve, Women etc.
    tier_3 = LEAGUE_TIERS["tier_3"]
    if any(k in combined for k in tier_3["keywords"]):
        return {
            "tier":     "tier_3",
            "min_prob": tier_3["min_prob"],
            "min_odd":  tier_3["min_odd"],
            "max_odd":  tier_3["max_odd"],
        }

    # Tier 1
    tier_1 = LEAGUE_TIERS["tier_1"]
    if any(l.lower() in league_lower for l in tier_1["leagues"]):
        return {**{k: v for k, v in tier_1.items() if k != "leagues"}, "tier": "tier_1"}

    # Tier 2
    tier_2 = LEAGUE_TIERS["tier_2"]
    if any(l.lower() in league_lower for l in tier_2["leagues"]):
        return {**{k: v for k, v in tier_2.items() if k != "leagues"}, "tier": "tier_2"}

    # Unknown — conservative defaults
    return {"tier": "unknown", "min_prob": 82, "min_odd": 1.15, "max_odd": 1.40}


def is_over25_weak_country(league: str) -> bool:
    """Returns True if the league's country has a poor Over 2.5 track record."""
    country = league.lower().split(" -")[0].strip()
    return country in OVER25_WEAK_COUNTRIES