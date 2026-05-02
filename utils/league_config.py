LEAGUE_TIERS = {
    "tier_1": {
        "leagues": [
            "England", "Spain", "Germany", "Italy", "France",
            "Portugal", "Netherlands", "Belgium", "Turkey",
            "Russia", "Denmark", "Norway", "Sweden", "Austria",
            "China", "Japan", "South Korea", "Brazil", "Argentina",
            "India", "Thailand", "Malaysia", "Vietnam",
            "Australia",   # ← move A-League to tier 1, not tier 3
            "UAE", "United Arab Emirates", "Egypt", "Saudi",
        ],
        "min_prob": 75,
        "min_odd": 1.15,
        "max_odd": 1.55,
    },
    "tier_2": {
        "leagues": [
            "Estonia", "Latvia", "Lithuania", "Slovakia",
            "Czechia", "Croatia", "Armenia", "Iceland",
            "Poland", "Israel", "Iraq", "Ukraine",
            "Norway Amateur", "Sweden Amateur",
        ],
        "min_prob": 80,    # ← lowered from 82 (was too strict)
        "min_odd": 1.15,
        "max_odd": 1.40,   # ← tightened max odd
    },
    "tier_3": {
        "leagues": [
            "U20", "U19", "U18", "Youth", "Amateur",
            "Reserve", "B Team",
        ],
        "min_prob": 85,
        "min_odd": 1.15,
        "max_odd": 1.30,
    },
}

BLACKLISTED_LEAGUES = [
    "Brazil U20",
    "Russia Youth",
    "Austria Amateur",
]

def get_league_tier(league: str) -> dict:
    league_lower = league.lower()
    
    # Check tier 3 first — youth/amateur keywords take priority
    tier_3 = LEAGUE_TIERS["tier_3"]
    if any(k.lower() in league_lower for k in tier_3["leagues"]):
        return {**tier_3, "tier": "tier_3"}

    # Then tier 1
    tier_1 = LEAGUE_TIERS["tier_1"]
    if any(l.lower() in league_lower for l in tier_1["leagues"]):
        return {**tier_1, "tier": "tier_1"}

    # Then tier 2
    tier_2 = LEAGUE_TIERS["tier_2"]
    if any(l.lower() in league_lower for l in tier_2["leagues"]):
        return {**tier_2, "tier": "tier_2"}

    # Unknown — conservative defaults
    return {
        "tier": "tier_2",
        "min_prob": 80,
        "min_odd": 1.15,
        "max_odd": 1.40,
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
        "over_0.5": {"min_prob": 89, "min_odd": 1.03, "max_odd": 1.15},
        "over_1.5": {"min_prob": 82, "min_odd": 1.15, "max_odd": 1.35},
        "over_2.5": {"min_prob": 78, "min_odd": 1.25, "max_odd": 1.55},
        "over_3.5": {"min_prob": 75, "min_odd": 1.40, "max_odd": 1.80},
        "under_3.5": {"min_prob": 75, "min_odd": 1.40, "max_odd": 1.80},
        "under_4.5": {"min_prob": 82, "min_odd": 1.15, "max_odd": 1.35},
    },
    29: {  # BTTS — higher variance
        "min_prob": 78,
        "min_odd": 1.30,
        "max_odd": 1.60,
    },
}