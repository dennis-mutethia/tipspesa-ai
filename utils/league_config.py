# utils/league_config.py

LEAGUE_TIERS = {
    "tier_1": {
        "leagues": [
            "England", "Spain", "Germany", "Italy", "France",
            "Portugal", "Netherlands", "Belgium", "Turkey",
            "Russia", "Denmark", "Norway", "Sweden", "Austria",
            "China", "Japan", "South Korea", "India",
            "UAE", "United Arab Emirates", "Egypt", "Saudi",
            "Morocco", "Tunisia", "South Africa",
            "Brazil", "Argentina", "Mexico", "Colombia",
            "USA", "Latvia", "Lithuania",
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
            "Nicaragua", "Thailand", "Malaysia", "Vietnam", 
            "Cambodia", "Indonesia", "Australia"
        ],
        "min_prob": 82, # Raised from 80
        "min_odd": 1.15,
        "max_odd": 1.45,
    },
    "tier_3": {
        "keywords": [
            "u19", "u20", "u18", "u21", "u23", "youth", "amateur", 
            "reserve", " b ", "b team", " ii ", " 2 ", " 3 ", "divize",
            "division 2", "division 3", "regional", "npl"
        ],
        "min_prob": 86, # Raised from 82
        "min_odd": 1.20,
        "max_odd": 1.40,
    },
}

BLACKLISTED_LEAGUES = [
    "NPL", "Victoria", "NSW NPL", "Northern NSW", "Reserve",
    "Austria Amateur", "Russia Youth", "Brazil U20",
    "USL League One", "MLS Next Pro", "Futsal", "Beach Soccer", 
    "Friendly", "NB III", "Thai League 1" # High failure rate in CSV
]

def is_blacklisted(league: str, competition: str = "") -> bool:
    combined = f"{league} {competition}".lower()
    return any(b.lower() in combined for b in BLACKLISTED_LEAGUES)

def get_league_tier(league: str, competition: str = "") -> dict:
    league_lower = league.lower()
    combined = f"{league_lower} {competition.lower()}"

    # 1. Check Tier 3 Keywords (Highest Priority)
    tier_3_cfg = LEAGUE_TIERS["tier_3"]
    if any(k in combined for k in tier_3_cfg["keywords"]):
        return {**tier_3_cfg, "tier": "tier_3"}

    # 2. Dynamic Level Demotion
    # If it's a lower division but NOT in a major high-data country, demote it to Tier 2/3
    lower_indicators = ["2.", "3.", "division", "league one", "league two"]
    major_nations = ["england", "germany", "spain", "italy", "france"]
    
    is_lower = any(ind in combined for ind in lower_indicators)
    is_major = any(nat in league_lower for nat in major_nations)

    if is_lower and not is_major:
        return {**LEAGUE_TIERS["tier_2"], "tier": "tier_2_demoted", "min_prob": 84}

    # 3. Standard Tier Checks
    for tier_name in ["tier_1", "tier_2"]:
        if any(l.lower() in league_lower for l in LEAGUE_TIERS[tier_name]["leagues"]):
            return {**LEAGUE_TIERS[tier_name], "tier": tier_name}

    # Default: Conservative Unknown
    return {"tier": "unknown_risk", "min_prob": 85, "min_odd": 1.18, "max_odd": 1.35}

BET_TYPE_CONFIG = {
    1: { "min_prob": 82, "min_odd": 1.20, "max_odd": 1.55 }, # 1X2 tightened
    18: {
        "over_0.5":  {"min_prob": 90, "min_odd": 1.03, "max_odd": 1.15},
        "over_1.5":  {"min_prob": 88, "min_odd": 1.20, "max_odd": 1.35}, # Tightened floor
        "over_2.5":  {"min_prob": 87, "min_odd": 1.25, "max_odd": 1.55},
        "under_2.5": {"min_prob": 89, "min_odd": 1.15, "max_odd": 1.50},
        "under_3.5": {"min_prob": 89, "min_odd": 1.15, "max_odd": 1.45},
    }
}