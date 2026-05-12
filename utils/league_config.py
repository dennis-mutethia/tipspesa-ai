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
            # Americas — filtered by bad_hours at runtime
            "Brazil", "Argentina", "Mexico", "Colombia",
            "Chile", "Ecuador", "Peru", "Guatemala", "Panama",
            "USA",
            # Baltic
            "Latvia", "Lithuania",
        ],
        "min_prob": 87,   # raised from 85 — data shows 85-86 band loses 30%
        "min_odd": 1.15,
        "max_odd": 1.50,  # tightened from 1.55 — losses cluster >1.45 in 1X2
    },
    "tier_2": {
        "leagues": [
            "Estonia", "Slovakia", "Croatia", "Armenia",
            "Iceland", "Poland", "Israel", "Iraq", "Ukraine",
            "Czechia", "Finland", "Hungary", "Romania",
            "Serbia", "Bulgaria", "Greece", "Cyprus",
            "Nicaragua",
        ],
        "min_prob": 88,   # raised from 85 — tier_2 losses are frequent at 85-87
        "min_odd": 1.15,
        "max_odd": 1.40,  # tightened from 1.45
    },
    "tier_3": {
        "keywords": [
            "u19", "u20", "u18", "u21", "u23",
            "youth", "amateur", "reserve", "reserves",
            " b ", "b team", " ii ", " 2 ", "divize",
            "feminine", "femenina", "women", "dam",   # women's leagues
            "tercera", "regional",
        ],
        "min_prob": 89,   # raised from 85 — tier_3 is consistently worst
        "min_odd": 1.18,
        "max_odd": 1.30,  # tightened from 1.35
    },
}

# ── Blacklisted leagues ───────────────────────────────────────────────────────
BLACKLISTED_LEAGUES = [
    # Australia sub-leagues (consistent over 2.5 losses + reserve chaos)
    "NPL",
    "Victoria",
    "NSW NPL",
    "Northern NSW",
    "Reserve",
    "Queensland Premier League",
    "South Australia State League",
    "Western Australia",
    "Northern Territory",
    "Capital Npl",
    # Fixed losers — verified in matches.csv
    "Austria Amateur",
    "Russia Youth",
    "Brazil U20",
    "Sweden - Division 2",      # 66.7% win rate (n=12) — added May 2026
    "Sweden - Damallsvenskan",  # women's — multiple losses
    "Hungary - NB III",         # 25.0% win rate (n=4)  — added May 2026
    "Czechia - Divize",         # 25.0% win rate (n=4)  — added May 2026
    "Uruguay - Tercera",        # reserve division, 2 losses
    "Nicaragua - Primera",      # 2 OVER 1.5 losses, low quality
    "Germany Amateur",          # Regionalliga Bayern/West — 2 losses
    "Argentina - Torneo Federal", # low tier Argentine
    "Argentina - Primera LPF, Reserves",  # reserve — added May 2026
    # Americas low-quality
    "USL League One",
    "MLS Next Pro",
    # Other confirmed bad leagues
    "Finland - Kolmonen",
    "Russia - MFL",
    "Bolivia - Division",
    "New Zealand - National",
    # No data / irrelevant
    "Futsal",
    "Beach Soccer",
    "Friendly",
    # Women's leagues — handled separately but some slip through
    "Damallsvenskan",
    "Liga Femenina",
]

# Countries where Over 2.5 has particularly poor track records.
OVER25_WEAK_COUNTRIES = {
    "australia",
    "czechia",
    "new zealand",
    "bolivia",
    "finland",
    "latvia",       # added — Latvia 1.Liga OVER 2.5 loss at 1.38, prob=90
    "usa",          # MLS Next Pro loss at 1.36, prob=90
    "colombia",     # 2 OVER 1.5 losses at prob=88 suggest over-confidence
    "uruguay",      # Tercera Division reserves
}

# ── Bad-hour rules (data-driven) ─────────────────────────────────────────────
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
    # 1X2 at 01:00-03:00 EAT (Americas late night) — low sample quality
    {"hour": 1,  "bet_pick": "1X2", "win_rate": 60.0},
    {"hour": 2,  "bet_pick": "1X2", "win_rate": 60.0},
    {"hour": 3,  "bet_pick": "1X2", "win_rate": 60.0},
]

# ── Per-pick bet-type config ──────────────────────────────────────────────────
BET_TYPE_CONFIG = {
    1: {   # 1X2
        # sub_type=1 overall: 70.1% (n=97) — needs stricter controls
        # 1X2 losses cluster at odds 1.30-1.45 → tighten max_odd
        "min_prob": 88,   # raised from 85 — 70.1% overall is too low
        "min_odd":  1.20,  # raised — odds <1.20 rarely offered on 1X2
        "max_odd":  1.45,  # tightened from 1.55
    },
    18: {  # TOTAL GOALS
        "over_0.5": {
            "min_prob": 89,
            "min_odd":  1.03,
            "max_odd":  1.15,
            "max_prob": 98,
        },

        # over_1.5 — 80.1% overall
        # prob=85 zone is 69.4% (49 picks, 15 losses) → raise min_prob to 86
        # prob=88 + odd>1.25 → 75.9% (29 picks, 7 losses) → add override
        "over_1.5": {
            "min_prob": 86,          # raised from 85; 85-bucket loses 30%
            "min_odd":  1.15,
            "max_odd":  1.32,        # tightened from 1.35; losses above 1.32
            "max_prob": 90,
            "odd_prob_overrides": [
                # Zone 1.20-1.28 already bad; now also 1.25-1.32 at prob=88
                {"odd_min": 1.20, "odd_max": 1.28, "min_prob": 89},
                {"odd_min": 1.28, "odd_max": 1.32, "min_prob": 90},
            ],
        },

        # over_2.5 — 69.9% — WORST PERFORMER
        # Losses cluster: Australia, Czechia, Latvia, USA — all in weak list
        # Odd zone 1.30-1.40 loses 35.4% of the time
        "over_2.5": {
            "min_prob": 88,          # raised from 87
            "min_odd":  1.28,        # raised from 1.25
            "max_odd":  1.42,        # tightened from 1.45
            "max_prob": 90,
            "odd_prob_overrides": [
                {"odd_min": 1.30, "odd_max": 1.40, "min_prob": 91},  # bad zone
                {"odd_min": 1.35, "odd_max": 1.42, "min_prob": 92},  # worst zone
            ],
        },

        "over_3.5": {
            "min_prob": 88,
            "min_odd":  1.25,
            "max_odd":  1.50,
            "max_prob": 93,
        },

        # ── UNDER lines ──────────────────────────────────────────────
        "under_2.5": {
            "min_prob": 87,          # raised from 85
            "min_odd":  1.28,
            "max_odd":  1.55,
            "max_prob": 96,
        },

        # under_3.5 — 83.3% (n=30) — keep but tighten
        "under_3.5": {
            "min_prob": 87,
            "min_odd":  1.15,
            "max_odd":  1.40,
            "max_prob": 96,
        },

        # under_4.5 — 68.4% — still excluded
        "under_4.5": {
            "min_prob": 99,          # hard block
            "min_odd":  1.15,
            "max_odd":  1.30,
            "max_prob": 96,
        },

        "under_5.5": {
            "min_prob": 88,
            "min_odd":  1.15,
            "max_odd":  1.40,
            "max_prob": 96,
        },
    },

    29: {  # BTTS / GG / YES/NO
        # YES: 66.7% (n=9) — blocked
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

    # Tier 3 first — keyword match catches U19, Amateur, Reserve, Women, Tercera etc.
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
    return {"tier": "unknown", "min_prob": 88, "min_odd": 1.15, "max_odd": 1.35}


def is_over25_weak_country(league: str) -> bool:
    """Returns True if the league's country has a poor Over 2.5 track record."""
    country = league.lower().split(" -")[0].strip()
    return country in OVER25_WEAK_COUNTRIES