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
            "Australia",
            # Middle East / Africa
            "UAE", "United Arab Emirates", "Egypt", "Saudi",
            "Morocco", "Tunisia", "South Africa",
            # Americas — keeping but OVER 1.5 filtered by bad_hours
            "Brazil", "Argentina", "Mexico", "Colombia",
            "Chile", "Ecuador", "Peru", "Guatemala", "Panama",
            "USA",
            # Baltic
            "Latvia", "Lithuania",
        ],
        "min_prob": 78,   # ← raised from 75 (77.8% actual, need margin)
        "min_odd": 1.15,
        "max_odd": 1.55,
    },
    "tier_2": {
        "leagues": [
            "Estonia", "Slovakia", "Croatia", "Armenia",
            "Iceland", "Poland", "Israel", "Iraq", "Ukraine",
            "Czechia", "Finland", "Hungary", "Romania",
            "Serbia", "Bulgaria", "Greece", "Cyprus",
            "Nicaragua",  # ← moved here from unknown (2/2 losses May 3)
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
        ],
        "min_prob": 82,
        "min_odd": 1.15,
        "max_odd": 1.40,
    },
}

# ── Blacklist ─────────────────────────────────────────────────────────────
BLACKLISTED_LEAGUES = [
    # Australia sub-leagues (confirmed losses May 2)
    "NPL",
    "Victoria",
    "NSW NPL",
    "Northern NSW",   # ← Kahibah Reserve was here
    "Reserve",        # ← catches all reserve leagues
    # Fixed losers
    "Austria Amateur",
    "Russia Youth",
    "Brazil U20",
    # Americas low-quality (May 3 losses)
    "USL League One", # ← 2/3 losses May 3
    "MLS Next Pro",   # ← 1/2 losses May 3
    # No data / irrelevant
    "Futsal",
    "Beach Soccer",
    "Friendly",
]


def is_blacklisted(league: str, competition: str = "") -> bool:
    combined = f"{league} {competition}".lower()
    return any(b.lower() in combined for b in BLACKLISTED_LEAGUES)


def get_league_tier(league: str, competition: str = "") -> dict:
    league_lower = league.lower()
    combined     = f"{league_lower} {competition.lower()}"

    # Tier 3 first — keyword match catches U19, Amateur, Reserve etc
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
        return {**tier_1, "tier": "tier_1"}

    # Tier 2
    tier_2 = LEAGUE_TIERS["tier_2"]
    if any(l.lower() in league_lower for l in tier_2["leagues"]):
        return {**tier_2, "tier": "tier_2"}

    # Unknown — conservative
    return {"tier": "tier_2", "min_prob": 80, "min_odd": 1.15, "max_odd": 1.40}


BET_TYPE_CONFIG = {
    1: {   # 1X2
        "min_prob": 80,
        "min_odd":  1.15,
        "max_odd":  1.55,  # ← tightened from 1.75 (losses at 1.58, 2.14)
    },
    18: {  # TOTAL
        # 100% win rate — keep strict, narrow odd range
        "over_0.5":  {"min_prob": 89, "min_odd": 1.03, "max_odd": 1.15},

        # 68.4% — worst performer, tighten hard
        # losses concentrated in: low odds + americas night + obscure leagues
        # bad_hours filter handles time, here we raise prob floor
        "over_1.5":  {"min_prob": 87, "min_odd": 1.16, "max_odd": 1.35},
        # ↑ raised min_prob 82→85, raised min_odd 1.15→1.16
        #   (cuts out the 1.15-1.16 marginal picks that kept losing)

        # 88.2% — performing great, slight tighten on min_prob
        "over_2.5":  {"min_prob": 85, "min_odd": 1.20, "max_odd": 1.50},
        # ↑ max_odd loosened 1.45→1.50 (more winning picks in 1.45-1.50 range)

        # No data yet — keep conservative
        "over_3.5":  {"min_prob": 83, "min_odd": 1.25, "max_odd": 1.50},
        # ↑ min_prob raised 80→82 (no samples, be cautious)

        # 75% — decent but losses exist, keep tight
        "under_2.5": {"min_prob": 89, "min_odd": 1.15, "max_odd": 1.50},
        # ↑ max_odd raised 1.35→1.50 (winning picks averaged 1.38, were being blocked)

        # 100% — perfect, keep as-is
        "under_3.5": {"min_prob": 89, "min_odd": 1.15, "max_odd": 1.40},
        # ↑ max_odd loosened 1.35→1.40 (give a little room)

        # 83% — good, keep
        "under_4.5": {"min_prob": 89, "min_odd": 1.15, "max_odd": 1.35},

        # 100% — perfect, keep
        "under_5.5": {"min_prob": 89, "min_odd": 1.15, "max_odd": 1.35},
    },
    29: {  # BTTS — 100% win rate, keep as-is
        "min_prob": 80,
        "min_odd":  1.30,
        "max_odd":  1.60,
    },
}