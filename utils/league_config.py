# utils/league_config.py

LEAGUE_TIERS = {
    # Tier 1 — High data quality, reliable predictions
    "tier_1": {
        "leagues": [
            "England", "Spain", "Germany", "Italy", "France",
            "Portugal", "Netherlands", "Belgium", "Turkey",
            "Russia", "Denmark", "Norway", "Sweden", "Austria",
            "China", "Japan", "South Korea", "Brazil", "Argentina",
            "India", "Thailand", "Malaysia", "Vietnam",
        ],
        "min_prob": 75,
        "min_odd": 1.15,
        "max_odd": 1.50,
    },
    # Tier 2 — Medium data, be more conservative
    "tier_2": {
        "leagues": [
            "Estonia", "Latvia", "Lithuania", "Slovakia",
            "Czechia", "Croatia", "Armenia", "Iceland",
            "Poland", "Israel", "Iraq", "Egypt", "Ukraine",
        ],
        "min_prob": 82,   # higher threshold
        "min_odd": 1.15,
        "max_odd": 1.35,  # tighter odd range
    },
    # Tier 3 — Low data quality, skip or very strict
    "tier_3": {
        "leagues": [
            "Austria Amateur", "Australia", "Czechia U19",
            "Russia Youth", "Croatia U19", "Brazil U20",
        ],
        "min_prob": 88,   # very high threshold
        "min_odd": 1.15,
        "max_odd": 1.25,  # very tight
    },
}

# Leagues to completely skip (too obscure, unreliable data)
BLACKLISTED_LEAGUES = [
    "Austria Amateur",
    "Brazil U20",
    "Russia Youth",
]

def get_league_tier(league: str) -> dict:
    league_lower = league.lower()
    for tier_name, config in LEAGUE_TIERS.items():
        if any(l.lower() in league_lower for l in config["leagues"]):
            return {**config, "tier": tier_name}
    # Unknown league — apply strictest rules
    return {
        "tier": "tier_3",
        "min_prob": 90,
        "min_odd": 1.15,
        "max_odd": 1.20,
    }
    

# From your losses — OVER 1.5 in weak leagues is the killer
# Tighten thresholds per bet type

BET_TYPE_CONFIG = {
    # sub_type_id: {min_prob, min_odd, max_odd}
    1: {   # 1X2 — moderate risk
        "min_prob": 78,
        "min_odd": 1.15,
        "max_odd": 1.75,
    },
    18: {  # TOTAL — split by line
        "over_0.5": {"min_prob": 92, "min_odd": 1.03, "max_odd": 1.15},
        "over_1.5": {"min_prob": 85, "min_odd": 1.15, "max_odd": 1.35},
        "over_2.5": {"min_prob": 80, "min_odd": 1.25, "max_odd": 1.55},
        "over_3.5": {"min_prob": 78, "min_odd": 1.40, "max_odd": 1.80},
        "under_3.5": {"min_prob": 78, "min_odd": 1.40, "max_odd": 1.80},
        "under_4.5": {"min_prob": 85, "min_odd": 1.15, "max_odd": 1.35},
    },
    29: {  # BTTS — higher variance
        "min_prob": 78,
        "min_odd": 1.30,
        "max_odd": 1.60,
    },
}