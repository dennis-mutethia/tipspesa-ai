# utils/league_config.py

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
            "Australia",  # A-League only — NPL blacklisted separately
            # Middle East / Africa
            "UAE", "United Arab Emirates", "Egypt", "Saudi",
            "Morocco", "Tunisia",
            # Americas
            "Brazil", "Argentina", "Mexico", "Colombia",
            # Baltic promoted (performed well May 1)
            "Latvia", "Lithuania",
        ],
        "min_prob": 75,
        "min_odd": 1.15,
        "max_odd": 1.55,
    },
    "tier_2": {
        "leagues": [
            "Estonia", "Slovakia", "Croatia", "Armenia",
            "Iceland", "Poland", "Israel", "Iraq", "Ukraine",
            "Czechia", "Finland", "Hungary", "Romania",
            "Serbia", "Bulgaria", "Greece", "Cyprus",
        ],
        "min_prob": 80,
        "min_odd": 1.15,
        "max_odd": 1.45,
    },
    "tier_3": {
        # Matched by keyword — catches any league with these substrings
        "keywords": [
            "u19", "u20", "u18", "u21", "u23",
            "youth", "amateur", "reserve",
            " b ", "b team", " ii ", " 2 ",
        ],
        "min_prob": 82,
        "min_odd": 1.15,
        "max_odd": 1.40,
    },
}

# ── Blacklist — skip these entirely ──────────────────────────────────────
# Match substring anywhere in category+competition string
BLACKLISTED_LEAGUES = [
    # Confirmed losers across both days
    "NPL",              # Australia NPL — both May 2 losses came from here
    "Victoria",         # Victoria NPL variant
    "NSW NPL",          # NSW sub-league (Spirit vs Manly was here)
    "Austria Amateur",
    "Russia Youth",
    "Brazil U20",
    # Too obscure / no web data
    "Futsal",
    "Beach Soccer",
    "Friendly",
]


def is_blacklisted(league: str, competition: str = "") -> bool:
    combined = f"{league} {competition}".lower()
    return any(b.lower() in combined for b in BLACKLISTED_LEAGUES)


def get_league_tier(league: str, competition: str = "") -> dict:
    league_lower = league.lower()
    comp_lower = competition.lower()
    combined = f"{league_lower} {comp_lower}"

    # Check tier 3 first — youth/amateur keywords take priority
    tier_3 = LEAGUE_TIERS["tier_3"]
    if any(k in combined for k in tier_3["keywords"]):
        return {
            "tier": "tier_3",
            "min_prob": tier_3["min_prob"],
            "min_odd": tier_3["min_odd"],
            "max_odd": tier_3["max_odd"],
        }

    # Tier 1
    tier_1 = LEAGUE_TIERS["tier_1"]
    if any(l.lower() in league_lower for l in tier_1["leagues"]):
        return {**tier_1, "tier": "tier_1"}

    # Tier 2
    tier_2 = LEAGUE_TIERS["tier_2"]
    if any(l.lower() in league_lower for l in tier_2["leagues"]):
        return {**tier_2, "tier": "tier_2"}

    # Unknown — conservative tier 2 defaults
    return {"tier": "tier_2", "min_prob": 80, "min_odd": 1.15, "max_odd": 1.40}


BET_TYPE_CONFIG = {
    1: {   # 1X2
        "min_prob": 80,
        "min_odd": 1.15,
        "max_odd": 1.75,
    },
    18: {  # TOTAL — split by line
        "over_0.5": {"min_prob": 85, "min_odd": 1.03, "max_odd": 1.15},
        "over_1.5": {"min_prob": 82, "min_odd": 1.15, "max_odd": 1.35},
        
        "over_2.5": {"min_prob": 80, "min_odd": 1.20, "max_odd": 1.45},        
        "over_3.5":  {"min_prob": 80, "min_odd": 1.20, "max_odd": 1.45},
        
        "under_2.5": {"min_prob": 85, "min_odd": 1.15, "max_odd": 1.35},        
        "under_3.5": {"min_prob": 85, "min_odd": 1.15, "max_odd": 1.35},
        
        "under_4.5": {"min_prob": 82, "min_odd": 1.15, "max_odd": 1.35},
        "under_5.5": {"min_prob": 85, "min_odd": 1.15, "max_odd": 1.35}
    },
    29: {  # BTTS
        "min_prob": 80,
        "min_odd": 1.30,
        "max_odd": 1.60,
    },
}