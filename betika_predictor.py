#!/usr/bin/env python3
"""
Daily football prediction engine — free-data hybrid edition.

Sources
-------
1) open-matchday (2026/27 CSV compilation): broad fixtures/results coverage.
   Informational, non-commercial use only under the repository's published terms.
2) openfootball/football.json: CC0/public-domain fixtures and results; used as
   a supplementary source for selected major leagues.

No API keys, API-Football subscription, Betika endpoint, or paid packages.

Install:
    pip install -r requirements.txt

Run:
    python betika_predictor.py

Optional environment variables:
    MATCH_DATE=2026-12-19       # defaults to today's Africa/Nairobi date
    MIN_TEAM_MATCHES=5         # minimum recent completed matches per team
    MAX_PREDICTIONS=100        # maximum output predictions
    MIN_CONFIDENCE_PERCENT=80 # minimum 1X2 probability to print/save
    OPEN_MATCHDAY_ENABLED=1    # set 0 to disable this non-commercial dataset
    OUTPUT_FILE=betika_predictions.json

Important:
- open-matchday is published for informational, non-commercial use only.
  Do not use it in a monetized/commercial TipsPesa product without permission
  from the data publisher and/or relevant upstream providers.
- The model deliberately skips matches without enough recent form data.
- Probabilities are model estimates, not guaranteed outcomes or betting advice.
"""

from __future__ import annotations

import csv
import io
import json
import math
import os
import re
import sys
import time
import zipfile
from collections import defaultdict
from datetime import date, datetime, timedelta
from difflib import SequenceMatcher
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

import requests

Nairobi = ZoneInfo("Africa/Nairobi")
TODAY = date.fromisoformat(os.getenv("MATCH_DATE", datetime.now(Nairobi).date().isoformat()))
SEASON = os.getenv("SEASON_CODE", "2627")
MIN_TEAM_MATCHES = max(3, int(os.getenv("MIN_TEAM_MATCHES", "5")))
MAX_PREDICTIONS = max(1, int(os.getenv("MAX_PREDICTIONS", "100")))
MIN_CONFIDENCE_PERCENT = max(0.0, min(100.0, float(os.getenv("MIN_CONFIDENCE_PERCENT", "80"))))
OPEN_MATCHDAY_ENABLED = os.getenv("OPEN_MATCHDAY_ENABLED", "1").strip().lower() not in {
    "0", "false", "no", "off"
}
OUTPUT_FILE = os.getenv("OUTPUT_FILE", "betika_predictions.json")

OPEN_MATCHDAY_ZIP = (
    "https://github.com/oladeeayo/open-matchday/archive/refs/heads/master.zip"
)
OPENFOOTBALL_RAW = "https://raw.githubusercontent.com/openfootball/football.json/master"

# Competition overlap: OpenFootball supplements Open-Matchday for these leagues.
# The broad Open-Matchday feed remains the fixture/results source for other leagues.
OPENFOOTBALL_LEAGUES = {
    "en.1": "ENG_1_premier-league",
    "es.1": "ESP_1_la-liga",
    "de.1": "GER_1_bundesliga",
    "it.1": "ITA_1_serie-a",
    "fr.1": "FRA_1_ligue-1",
}

SESSION = requests.Session()
SESSION.headers.update({
    "User-Agent": "TipsPesaDailyPredictor/2.0 (+https://github.com/)",
    "Accept": "application/json,text/csv,application/zip,*/*",
})
CACHE_DIR = Path(".football_cache")
CACHE_DIR.mkdir(exist_ok=True)
REQUEST_COUNT = 0


def http_get(url: str, timeout: int = 45) -> requests.Response:
    global REQUEST_COUNT
    response = SESSION.get(url, timeout=timeout)
    REQUEST_COUNT += 1
    response.raise_for_status()
    return response


def norm_team(value: Any) -> str:
    value = str(value or "").lower().replace("&", " and ")
    value = re.sub(r"\b(fc|cf|sc|afc|club|the)\b", " ", value)
    return re.sub(r"[^a-z0-9]+", "", value)


def team_similarity(a: str, b: str) -> float:
    na, nb = norm_team(a), norm_team(b)
    if not na or not nb:
        return 0.0
    if na == nb:
        return 1.0
    return SequenceMatcher(None, na, nb).ratio()


def parse_date(value: str) -> date | None:
    if not value:
        return None
    value = value.strip()
    for fmt in ("%Y-%m-%d", "%d/%m/%Y", "%Y/%m/%d"):
        try:
            return datetime.strptime(value[:10], fmt).date()
        except ValueError:
            pass
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00")).date()
    except ValueError:
        return None


def parse_kickoff(day_text: str, time_text: str = "") -> str:
    day = parse_date(day_text)
    if not day:
        return ""
    hhmm = (time_text or "").strip()
    if re.fullmatch(r"\d{1,2}:\d{2}", hhmm):
        return f"{day.isoformat()} {hhmm} (source-local time; timezone not asserted)"
    return day.isoformat()


def as_int(value: Any) -> int | None:
    if value in (None, ""):
        return None
    try:
        return int(float(str(value).strip()))
    except (TypeError, ValueError):
        return None


def read_csv_bytes(content: bytes) -> list[dict[str, str]]:
    text = content.decode("utf-8-sig", errors="replace")
    return list(csv.DictReader(io.StringIO(text)))


def download_open_matchday() -> tuple[list[dict], list[dict], dict]:
    if not OPEN_MATCHDAY_ENABLED:
        print("Open-Matchday disabled by OPEN_MATCHDAY_ENABLED.")
        return [], [], {"enabled": False, "leagues": 0}

    print("Downloading Open-Matchday current-season dataset...")
    response = http_get(OPEN_MATCHDAY_ZIP, timeout=90)
    results, fixtures = [], []
    league_count = 0

    with zipfile.ZipFile(io.BytesIO(response.content)) as archive:
        names = archive.namelist()
        root_prefix = next(
            (name.split("/")[0] + "/" for name in names
             if name.endswith("/LEAGUE_INDEX.md")),
            None,
        )
        if not root_prefix:
            raise RuntimeError("Open-Matchday ZIP has an unexpected structure.")

        for name in names:
            if not name.startswith(root_prefix + "data/") or not name.endswith(f"_{SEASON}.csv"):
                continue
            base = Path(name).name
            folder = Path(name).parent.name
            if base.startswith("results_"):
                rows = read_csv_bytes(archive.read(name))
                for row in rows:
                    home, away = row.get("home", "").strip(), row.get("away", "").strip()
                    match_date = parse_date(row.get("date", ""))
                    hg, ag = as_int(row.get("ft_home")), as_int(row.get("ft_away"))
                    if not home or not away or not match_date or hg is None or ag is None:
                        continue
                    results.append({
                        "date": match_date.isoformat(),
                        "home": home,
                        "away": away,
                        "home_goals": hg,
                        "away_goals": ag,
                        "league": folder,
                        "source": "open-matchday",
                        "stats": {
                            key: as_int(row.get(key))
                            for key in (
                                "home_shots", "away_shots", "home_sot", "away_sot",
                                "home_corners", "away_corners", "home_yellow", "away_yellow",
                                "home_red", "away_red", "home_fouls", "away_fouls",
                            )
                        },
                    })
                league_count += 1
            elif base.startswith("fixtures_"):
                rows = read_csv_bytes(archive.read(name))
                for row in rows:
                    home, away = row.get("home", "").strip(), row.get("away", "").strip()
                    match_date = parse_date(row.get("date", ""))
                    if not home or not away or not match_date:
                        continue
                    fixtures.append({
                        "date": match_date.isoformat(),
                        "kickoff": parse_kickoff(row.get("date", ""), row.get("time", "")),
                        "home": home,
                        "away": away,
                        "league": folder,
                        "source": "open-matchday",
                    })

    return results, fixtures, {
        "enabled": True,
        "leagues": league_count,
        "finished_matches": len(results),
        "fixtures": len(fixtures),
        "source": "open-matchday",
    }


def download_openfootball() -> tuple[list[dict], list[dict], dict]:
    season_folder = f"{TODAY.year}-{str(TODAY.year + 1)[-2:]}"
    # For dates in Jan-Jun, the current European season started the previous year.
    if TODAY.month < 7:
        season_folder = f"{TODAY.year - 1}-{str(TODAY.year)[-2:]}"
    results, fixtures = [], []
    loaded, failed = [], []

    print(f"Downloading OpenFootball supplementary files for {season_folder}...")
    for league_code, matchday_folder in OPENFOOTBALL_LEAGUES.items():
        url = f"{OPENFOOTBALL_RAW}/{season_folder}/{league_code}.json"
        try:
            payload = http_get(url).json()
            league_name = payload.get("name", league_code)
            for item in payload.get("matches", []):
                match_date = parse_date(item.get("date", ""))
                home, away = item.get("team1", "").strip(), item.get("team2", "").strip()
                if not match_date or not home or not away:
                    continue
                score = item.get("score") or {}
                ft = score.get("ft")
                common = {
                    "date": match_date.isoformat(),
                    "home": home,
                    "away": away,
                    "league": matchday_folder,
                    "league_name": league_name,
                    "source": "openfootball",
                }
                if isinstance(ft, list) and len(ft) == 2 and ft[0] is not None and ft[1] is not None:
                    results.append({
                        **common,
                        "home_goals": int(ft[0]),
                        "away_goals": int(ft[1]),
                        "stats": {},
                    })
                else:
                    fixtures.append({
                        **common,
                        "kickoff": parse_kickoff(item.get("date", "")),
                    })
            loaded.append(league_code)
        except Exception as exc:
            failed.append({"league": league_code, "error": str(exc)[:180]})

    return results, fixtures, {
        "loaded_leagues": loaded,
        "failed_leagues": failed,
        "finished_matches": len(results),
        "fixtures": len(fixtures),
        "source": "openfootball",
    }


def match_key(row: dict) -> tuple:
    return (
        row.get("date"),
        norm_team(row.get("home")),
        norm_team(row.get("away")),
    )


def merge_results(primary: list[dict], secondary: list[dict]) -> list[dict]:
    merged = {match_key(row): row for row in primary}
    for row in secondary:
        key = match_key(row)
        if key not in merged:
            merged[key] = row
        else:
            # Preserve the richer Open-Matchday statistics if available.
            if row.get("stats") and not merged[key].get("stats"):
                merged[key]["stats"] = row["stats"]
    return sorted(merged.values(), key=lambda x: x["date"])


def merge_fixtures(primary: list[dict], secondary: list[dict]) -> list[dict]:
    merged = {match_key(row): row for row in primary}
    for row in secondary:
        merged.setdefault(match_key(row), row)
    return sorted(merged.values(), key=lambda x: (x["date"], x["league"]))


def get_recent_team_matches(team: str, results: list[dict], before_date: str) -> list[dict]:
    target = norm_team(team)
    relevant = []
    for row in results:
        if row["date"] >= before_date:
            continue
        home_score = team_similarity(team, row["home"])
        away_score = team_similarity(team, row["away"])
        if max(home_score, away_score) >= 0.90:
            relevant.append((row, home_score >= away_score))
    relevant.sort(key=lambda pair: pair[0]["date"])
    return relevant[-10:]


def league_baseline(league: str, results: list[dict]) -> tuple[float, float]:
    rows = [r for r in results if r["league"] == league]
    if len(rows) < 8:
        rows = results
    if not rows:
        return 1.35, 1.10
    home_avg = sum(r["home_goals"] for r in rows) / len(rows)
    away_avg = sum(r["away_goals"] for r in rows) / len(rows)
    return max(0.65, min(2.2, home_avg)), max(0.55, min(1.9, away_avg))


def team_form(team: str, results: list[dict], before_date: str) -> dict | None:
    matches = get_recent_team_matches(team, results, before_date)
    if len(matches) < MIN_TEAM_MATCHES:
        return None

    gf, ga, points, form = [], [], 0, []
    home_gf, home_ga, away_gf, away_ga = [], [], [], []
    weights = []

    for index, (row, is_home) in enumerate(matches):
        scored = row["home_goals"] if is_home else row["away_goals"]
        conceded = row["away_goals"] if is_home else row["home_goals"]
        gf.append(scored)
        ga.append(conceded)
        weights.append(1.0 + index * 0.08)
        if scored > conceded:
            points += 3
            form.append("W")
        elif scored == conceded:
            points += 1
            form.append("D")
        else:
            form.append("L")
        if is_home:
            home_gf.append(scored)
            home_ga.append(conceded)
        else:
            away_gf.append(scored)
            away_ga.append(conceded)

    def weighted(values: list[int], value_weights: list[float] | None = None) -> float | None:
        if not values:
            return None
        w = value_weights[-len(values):] if value_weights else [1.0] * len(values)
        return sum(v * wt for v, wt in zip(values, w)) / sum(w)

    return {
        "played": len(matches),
        "form": "".join(form[-5:]),
        "ppg": round(points / len(matches), 3),
        "gf": weighted(gf, weights),
        "ga": weighted(ga, weights),
        "home_gf": weighted(home_gf),
        "home_ga": weighted(home_ga),
        "away_gf": weighted(away_gf),
        "away_ga": weighted(away_ga),
        "last_matches": [
            {
                "date": row["date"],
                "opponent": row["away"] if is_home else row["home"],
                "score": (
                    f'{row["home_goals"]}-{row["away_goals"]}'
                    if is_home else f'{row["away_goals"]}-{row["home_goals"]}'
                ),
                "venue": "H" if is_home else "A",
                "source": row["source"],
            }
            for row, is_home in matches[-5:]
        ],
    }


def poisson(lam: float, goals: int) -> float:
    return math.exp(-lam) * (lam ** goals) / math.factorial(goals)


def probabilities(home_lambda: float, away_lambda: float) -> dict[str, float]:
    p_home = p_draw = p_away = p_over = p_btts = 0.0
    for home_goals in range(11):
        ph = poisson(home_lambda, home_goals)
        for away_goals in range(11):
            p = ph * poisson(away_lambda, away_goals)
            if home_goals > away_goals:
                p_home += p
            elif home_goals == away_goals:
                p_draw += p
            else:
                p_away += p
            if home_goals + away_goals >= 3:
                p_over += p
            if home_goals > 0 and away_goals > 0:
                p_btts += p
    total = p_home + p_draw + p_away
    return {
        "1": p_home / total,
        "X": p_draw / total,
        "2": p_away / total,
        "over_2_5": p_over,
        "under_2_5": 1 - p_over,
        "btts_yes": p_btts,
        "btts_no": 1 - p_btts,
    }


def predict_fixture(fixture: dict, results: list[dict]) -> dict:
    before = fixture["date"]
    home_form = team_form(fixture["home"], results, before)
    away_form = team_form(fixture["away"], results, before)
    if not home_form or not away_form:
        return {
            "status": "skipped_insufficient_history",
            "required_matches_per_team": MIN_TEAM_MATCHES,
            "home_history": home_form["played"] if home_form else 0,
            "away_history": away_form["played"] if away_form else 0,
        }

    home_avg, away_avg = league_baseline(fixture["league"], results)

    # Recent scoring/defending relative to competition scoring rates.
    home_attack = home_form["gf"] / max(0.4, home_avg)
    away_defence = away_form["ga"] / max(0.4, home_avg)
    away_attack = away_form["gf"] / max(0.4, away_avg)
    home_defence = home_form["ga"] / max(0.4, away_avg)

    h_venue_attack = home_form["home_gf"]
    h_venue_defence = home_form["home_ga"]
    a_venue_attack = away_form["away_gf"]
    a_venue_defence = away_form["away_ga"]

    # Venue data is blended with overall form; small samples cannot dominate.
    home_attack_rate = 0.70 * home_attack + 0.30 * (
        (h_venue_attack / max(0.4, home_avg)) if h_venue_attack is not None else home_attack
    )
    away_defence_rate = 0.70 * away_defence + 0.30 * (
        (a_venue_defence / max(0.4, home_avg)) if a_venue_defence is not None else away_defence
    )
    away_attack_rate = 0.70 * away_attack + 0.30 * (
        (a_venue_attack / max(0.4, away_avg)) if a_venue_attack is not None else away_attack
    )
    home_defence_rate = 0.70 * home_defence + 0.30 * (
        (h_venue_defence / max(0.4, away_avg)) if h_venue_defence is not None else home_defence
    )

    home_lambda = home_avg * home_attack_rate * away_defence_rate
    away_lambda = away_avg * away_attack_rate * home_defence_rate
    home_lambda = max(0.20, min(3.5, home_lambda * 1.06))
    away_lambda = max(0.15, min(3.2, away_lambda))

    probs = probabilities(home_lambda, away_lambda)
    pick = max(("1", "X", "2"), key=lambda key: probs[key])
    confidence = probs[pick]
    scoreline = max(
        ((h, a) for h in range(7) for a in range(7)),
        key=lambda pair: poisson(home_lambda, pair[0]) * poisson(away_lambda, pair[1]),
    )
    return {
        "status": "predicted",
        "model": "league-adjusted weighted recent-form Poisson",
        "home_form": home_form,
        "away_form": away_form,
        "league_goal_baseline": {
            "home_goals": round(home_avg, 3),
            "away_goals": round(away_avg, 3),
        },
        "expected_goals": {"home": round(home_lambda, 2), "away": round(away_lambda, 2)},
        "probabilities": {key: round(value * 100, 1) for key, value in probs.items()},
        "pick_1x2": pick,
        "model_probability": round(confidence * 100, 1),
        "most_likely_score": f"{scoreline[0]}-{scoreline[1]}",
        "data_quality": {
            "home_recent_matches": home_form["played"],
            "away_recent_matches": away_form["played"],
            "minimum_history_met": True,
        },
    }


def main() -> int:
    print(f"Daily football prediction engine | date={TODAY} | timezone=Africa/Nairobi")
    print(f"History threshold: {MIN_TEAM_MATCHES} matches per team")

    md_results, md_fixtures, md_meta = download_open_matchday()
    of_results, of_fixtures, of_meta = download_openfootball()

    results = merge_results(md_results, of_results)
    fixtures = merge_fixtures(md_fixtures, of_fixtures)

    # Supported fixtures only: competition has usable completed results and
    # both teams have enough recent matches before kickoff.
    today_fixtures = [f for f in fixtures if f["date"] == TODAY.isoformat()]
    print(f"Data loaded: {len(results)} finished matches, {len(fixtures)} fixtures.")
    print(f"Today's raw fixtures: {len(today_fixtures)}")

    predictions = []
    skipped = []
    for fixture in today_fixtures:
        prediction = predict_fixture(fixture, results)
        row = {
            "date": fixture["date"],
            "kickoff": fixture.get("kickoff"),
            "competition": fixture.get("league_name") or fixture["league"],
            "home": fixture["home"],
            "away": fixture["away"],
            "fixture_source": fixture["source"],
            "analysis": prediction,
        }
        if prediction["status"] == "predicted":
            predictions.append(row)
        else:
            skipped.append(row)

    total_model_predictions = len(predictions)

    # model_probability is the highest of the three 1X2 probabilities
    # (home win, draw, away win). Only retain picks meeting the threshold.
    high_confidence_predictions = [
        row for row in predictions
        if row["analysis"]["model_probability"] >= MIN_CONFIDENCE_PERCENT
    ]
    below_threshold_count = total_model_predictions - len(high_confidence_predictions)

    high_confidence_predictions.sort(
        key=lambda row: row["analysis"]["model_probability"],
        reverse=True,
    )
    high_confidence_predictions = high_confidence_predictions[:MAX_PREDICTIONS]
    predictions = high_confidence_predictions

    payload = {
        "generated_at": datetime.now(Nairobi).isoformat(),
        "match_date": TODAY.isoformat(),
        "timezone": "Africa/Nairobi",
        "data_sources": {
            "open_matchday": md_meta,
            "openfootball": of_meta,
            "open_matchday_terms": (
                "Informational, non-commercial use only; see source repository disclaimer."
                if md_meta.get("enabled") else "Disabled"
            ),
        },
        "model": {
            "name": "league-adjusted weighted recent-form Poisson",
            "minimum_recent_matches_per_team": MIN_TEAM_MATCHES,
            "minimum_confidence_percent": MIN_CONFIDENCE_PERCENT,
            "confidence_definition": "Highest 1X2 probability (home win, draw, away win); model estimate, not calibrated certainty.",
            "total_fixtures_with_sufficient_history": total_model_predictions,
            "filtered_out_below_confidence_threshold": below_threshold_count,
            "predictions_count": len(predictions),
            "skipped_insufficient_history": len(skipped),
            "api_keys_required": False,
            "limitations": [
                "No injuries, confirmed lineups, suspensions, weather or bookmaker odds.",
                "xG is not available consistently across the supported competitions.",
                "Probabilities are estimates and require historical backtesting/calibration.",
            ],
        },
        "predictions": predictions,
        "skipped_fixtures": skipped,
    }

    Path(OUTPUT_FILE).write_text(
        json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8"
    )

    print(f"Minimum 1X2 probability/confidence: {MIN_CONFIDENCE_PERCENT:.1f}%")
    print(f"Matches with sufficient history: {total_model_predictions}")
    print(f"Filtered out below threshold: {below_threshold_count}")
    print("\nHIGH-CONFIDENCE MATCH PREDICTIONS")
    print("=" * 88)
    if not predictions:
        print(f"No matches reached {MIN_CONFIDENCE_PERCENT:.1f}% 1X2 probability today.")
    for row in predictions:
        a = row["analysis"]
        p = a["probabilities"]
        print(
            f'{row["home"]} vs {row["away"]} | {row["competition"]} | '
            f'{row.get("kickoff") or row["date"]}'
        )
        print(
            f'  Form: {a["home_form"]["form"]} vs {a["away_form"]["form"]} | '
            f'1 {p["1"]}% / X {p["X"]}% / 2 {p["2"]}%'
        )
        print(
            f'  Pick {a["pick_1x2"]} ({a["model_probability"]}%) | '
            f'Over 2.5 {p["over_2_5"]}% | BTTS {p["btts_yes"]}% | '
            f'Expected goals {a["expected_goals"]} | Score {a["most_likely_score"]}'
        )
    print(
        f"\nSaved only {len(predictions)} predictions meeting the "
        f"{MIN_CONFIDENCE_PERCENT:.1f}% threshold to {OUTPUT_FILE}."
    )
    print(f"HTTP requests made: {REQUEST_COUNT}")
    print("No API keys or API-Football quota used.")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except requests.RequestException as exc:
        print(f"Network/source error: {exc}", file=sys.stderr)
        raise SystemExit(1)
    except Exception as exc:
        print(f"Fatal error: {exc}", file=sys.stderr)
        raise SystemExit(1)
