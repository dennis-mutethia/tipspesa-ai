"""
Upcoming-football prediction engine using API-Football fixtures and form.

Data sources:
- API-Football v3 (upcoming fixtures, team search and recent results)

Betika is intentionally not called: GitHub Actions received HTTP 403 from its endpoint.

Setup:
    pip install requests python-dotenv
    export API_FOOTBALL_KEY="your_api_football_key"
    python betika_predictor.py

The model is a transparent Poisson baseline, not a guarantee or betting advice.
It deliberately refuses to invent team form when API-Football cannot match a team.
"""

import json
import math
import os
import re
import sys
import time
from datetime import datetime, timezone
from difflib import SequenceMatcher
from pathlib import Path

import requests

BETIKA_URL = (
    "https://api.betika.com/v1/uo/matches"
    "?tab=upcoming&period_id=-1&sport_id=14&sort_id=2"
    "&esports=false&is_srl=false&page=1&limit=100"
)
FOOTBALL_API = "https://v3.football.api-sports.io"
API_KEY = os.getenv("API_FOOTBALL_KEY", "").strip()
CACHE_DIR = Path(".football_cache")
CACHE_DIR.mkdir(exist_ok=True)
SESSION = requests.Session()
SESSION.headers.update({
    "User-Agent": "Mozilla/5.0",
    "Accept": "application/json",
    "Referer": "https://www.betika.com/",
})
API_CALLS = 0


def get_json(url, *, headers=None, params=None, cache_seconds=900):
    """GET JSON with a small disk cache to reduce API quota usage."""
    cache_key = re.sub(r"[^a-zA-Z0-9_-]", "_", url + json.dumps(params or {}, sort_keys=True))
    cache_file = CACHE_DIR / f"{cache_key[:180]}.json"
    if cache_file.exists() and time.time() - cache_file.stat().st_mtime < cache_seconds:
        return json.loads(cache_file.read_text(encoding="utf-8"))

    response = SESSION.get(url, headers=headers, params=params, timeout=25)
    response.raise_for_status()
    data = response.json()
    cache_file.write_text(json.dumps(data), encoding="utf-8")
    return data


def api_get(path, params=None, cache_seconds=21600):
    global API_CALLS
    if not API_KEY:
        raise RuntimeError(
            "Missing API_FOOTBALL_KEY. Get an API key from https://www.api-football.com/"
        )
    API_CALLS += 1
    data = get_json(
        f"{FOOTBALL_API}/{path.lstrip('/')}",
        headers={"x-apisports-key": API_KEY},
        params=params,
        cache_seconds=cache_seconds,
    )
    errors = data.get("errors")
    if errors:
        raise RuntimeError(f"API-Football error: {errors}")
    return data.get("response", [])


def norm(value):
    value = (value or "").lower()
    value = value.replace("&", "and")
    value = re.sub(r"\b(fc|cf|sc|afc|club|the)\b", " ", value)
    return re.sub(r"[^a-z0-9]+", "", value)


def find_value(obj, keys):
    """Find first non-empty matching key recursively."""
    if isinstance(obj, dict):
        for key in keys:
            if key in obj and obj[key] not in (None, ""):
                return obj[key]
        for value in obj.values():
            found = find_value(value, keys)
            if found not in (None, ""):
                return found
    elif isinstance(obj, list):
        for value in obj:
            found = find_value(value, keys)
            if found not in (None, ""):
                return found
    return None


def extract_betika_matches(payload):
    """Tolerant parser for Betika's changing response envelope."""
    candidates = []

    def walk(node):
        if isinstance(node, dict):
            home = find_value_shallow(node, (
                "home_team", "homeTeam", "home_team_name", "homeTeamName",
                "home", "team_home", "teamHome"
            ))
            away = find_value_shallow(node, (
                "away_team", "awayTeam", "away_team_name", "awayTeamName",
                "away", "team_away", "teamAway"
            ))
            if home is not None and away is not None:
                home_name = team_name(home)
                away_name = team_name(away)
                if home_name and away_name and home_name != away_name:
                    candidates.append({
                        "home": home_name,
                        "away": away_name,
                        "competition": find_value_shallow(node, (
                            "competition_name", "league_name", "leagueName",
                            "competition", "league", "category_name"
                        )),
                        "kickoff": find_value_shallow(node, (
                            "start_time", "startTime", "match_time", "matchTime",
                            "kickoff", "event_date", "date", "match_date"
                        )),
                        "raw": node,
                    })
            for value in node.values():
                walk(value)
        elif isinstance(node, list):
            for value in node:
                walk(value)

    walk(payload)
    # De-duplicate fixtures found at nested levels.
    unique, seen = [], set()
    for match in candidates:
        key = (norm(match["home"]), norm(match["away"]), str(match["kickoff"]))
        if key not in seen:
            seen.add(key)
            unique.append(match)
    return unique


def find_value_shallow(obj, keys):
    if not isinstance(obj, dict):
        return None
    for key in keys:
        value = obj.get(key)
        if value not in (None, ""):
            return value
    return None


def team_name(value):
    if isinstance(value, str):
        return value.strip()
    if isinstance(value, dict):
        for key in ("name", "team_name", "teamName", "label", "competitor"):
            if value.get(key):
                return str(value[key]).strip()
    return None


def search_team(name):
    results = api_get("teams", {"search": name}, cache_seconds=86400)
    if not results:
        return None, 0.0
    target = norm(name)
    ranked = sorted(
        ((SequenceMatcher(None, target, norm(item["team"]["name"])).ratio(), item)
         for item in results if item.get("team", {}).get("name")),
        key=lambda x: x[0],
        reverse=True,
    )
    score, item = ranked[0]
    if score < 0.78:
        return None, score
    return item["team"], score


def season_for_date(date_text=None):
    """API-Football season is the calendar year in which the season starts."""
    if date_text:
        try:
            dt = datetime.fromisoformat(str(date_text).replace("Z", "+00:00"))
            return dt.year if dt.month >= 7 else dt.year - 1
        except ValueError:
            pass
    now = datetime.now(timezone.utc)
    return now.year if now.month >= 7 else now.year - 1


def recent_results(team_id, season):
    rows = api_get(
        "fixtures",
        {"team": team_id, "last": 10, "season": season, "timezone": "Africa/Nairobi"},
        cache_seconds=1800,
    )
    finished = []
    for row in rows:
        status = row.get("fixture", {}).get("status", {}).get("short")
        goals = row.get("goals") or {}
        if status not in {"FT", "AET", "PEN"}:
            continue
        if goals.get("home") is None or goals.get("away") is None:
            continue
        finished.append(row)
    return finished[-10:]


def team_form(team, season):
    matches = recent_results(team["id"], season)
    scored, conceded, points, form = [], [], 0, []
    home_scored, home_conceded, away_scored, away_conceded = [], [], [], []

    for row in matches:
        teams = row["teams"]
        goals = row["goals"]
        is_home = teams["home"]["id"] == team["id"]
        gf = goals["home"] if is_home else goals["away"]
        ga = goals["away"] if is_home else goals["home"]
        scored.append(gf)
        conceded.append(ga)
        if gf > ga:
            points += 3
            form.append("W")
        elif gf == ga:
            points += 1
            form.append("D")
        else:
            form.append("L")
        if is_home:
            home_scored.append(gf)
            home_conceded.append(ga)
        else:
            away_scored.append(gf)
            away_conceded.append(ga)

    if not matches:
        return None

    avg = lambda values: sum(values) / len(values) if values else None
    return {
        "played": len(matches),
        "form": "".join(form[-5:]),
        "points": points,
        "ppg": points / len(matches),
        "gf": avg(scored),
        "ga": avg(conceded),
        "home_gf": avg(home_scored),
        "home_ga": avg(home_conceded),
        "away_gf": avg(away_scored),
        "away_ga": avg(away_conceded),
        "results": [
            {
                "date": row["fixture"]["date"],
                "opponent": (
                    row["teams"]["away"]["name"] if row["teams"]["home"]["id"] == team["id"]
                    else row["teams"]["home"]["name"]
                ),
                "score": f'{row["goals"]["home"]}-{row["goals"]["away"]}',
                "venue": "H" if row["teams"]["home"]["id"] == team["id"] else "A",
            }
            for row in matches
        ],
    }


def poisson_probability(lam, goals):
    return math.exp(-lam) * (lam ** goals) / math.factorial(goals)


def outcome_probabilities(home_lambda, away_lambda, max_goals=10):
    home = draw = away = 0.0
    over25 = btts = 0.0
    for h in range(max_goals + 1):
        ph = poisson_probability(home_lambda, h)
        for a in range(max_goals + 1):
            p = ph * poisson_probability(away_lambda, a)
            if h > a:
                home += p
            elif h == a:
                draw += p
            else:
                away += p
            if h + a >= 3:
                over25 += p
            if h > 0 and a > 0:
                btts += p
    total = home + draw + away
    return {
        "1": home / total,
        "X": draw / total,
        "2": away / total,
        "over_2_5": over25,
        "under_2_5": 1 - over25,
        "btts_yes": btts,
        "btts_no": 1 - btts,
    }


def predict(match):
    season = season_for_date(match.get("kickoff"))
    home, h_score = search_team(match["home"])
    away, a_score = search_team(match["away"])
    if not home or not away:
        return {"status": "unmatched", "home_match_score": h_score, "away_match_score": a_score}

    hf = team_form(home, season)
    af = team_form(away, season)
    if not hf or not af:
        return {"status": "insufficient_form", "home_api_name": home["name"], "away_api_name": away["name"]}

    # Venue-specific averages are preferred; overall averages are fallbacks.
    h_attack = hf["home_gf"] if hf["home_gf"] is not None else hf["gf"]
    h_defence = hf["home_ga"] if hf["home_ga"] is not None else hf["ga"]
    a_attack = af["away_gf"] if af["away_gf"] is not None else af["gf"]
    a_defence = af["away_ga"] if af["away_ga"] is not None else af["ga"]

    # Shrink venue splits toward overall recent form to reduce small-sample noise.
    home_lambda = 0.65 * ((h_attack + a_defence) / 2) + 0.35 * ((hf["gf"] + af["ga"]) / 2)
    away_lambda = 0.65 * ((a_attack + h_defence) / 2) + 0.35 * ((af["gf"] + hf["ga"]) / 2)
    # Small home advantage, capped to avoid extreme rates.
    home_lambda = max(0.15, min(3.5, home_lambda * 1.08))
    away_lambda = max(0.15, min(3.5, away_lambda))

    probs = outcome_probabilities(home_lambda, away_lambda)
    best = max(("1", "X", "2"), key=lambda k: probs[k])
    confidence = probs[best]
    if confidence >= 0.60:
        confidence_label = "higher model probability"
    elif confidence >= 0.48:
        confidence_label = "moderate model probability"
    else:
        confidence_label = "low separation / volatile"

    return {
        "status": "ok",
        "home_api_name": home["name"],
        "away_api_name": away["name"],
        "home_form": hf,
        "away_form": af,
        "expected_goals": {"home": round(home_lambda, 2), "away": round(away_lambda, 2)},
        "probabilities": {k: round(v * 100, 1) for k, v in probs.items()},
        "pick": best,
        "confidence": round(confidence * 100, 1),
        "confidence_label": confidence_label,
        "scoreline": max(
            ((h, a) for h in range(6) for a in range(6)),
            key=lambda pair: poisson_probability(home_lambda, pair[0]) *
                             poisson_probability(away_lambda, pair[1]),
        ),
    }


def main():
    if not API_KEY:
        raise RuntimeError(
            "Missing API_FOOTBALL_KEY. Set it in GitHub Actions Secrets before running."
        )

    # Use API-Football for fixtures as well as team form. This avoids the 403
    # returned by Betika when GitHub-hosted runners are blocked by its edge/WAF.
    # The user's Free plan rejects the `next` parameter, so query one date at
    # a time. The official fixtures endpoint supports `date=YYYY-MM-DD`.
    # The workflow runs once daily, so only today's fixtures are needed.
    # Use Nairobi's calendar date because that is the timezone used for kickoff display.
    from zoneinfo import ZoneInfo

    today = datetime.now(ZoneInfo("Africa/Nairobi")).date()
    print(f"Fetching today's football fixtures from API-Football: {today}...")

    fixture_rows = api_get(
        "fixtures",
        {
            "date": today.isoformat(),
            "timezone": "Africa/Nairobi",
        },
        cache_seconds=900,
    )
    matches = []
    now_utc = datetime.now(timezone.utc)
    for row in fixture_rows:
        fixture = row.get("fixture") or {}
        status = (fixture.get("status") or {}).get("short")
        kickoff_text = fixture.get("date")
        try:
            kickoff_dt = datetime.fromisoformat(str(kickoff_text).replace("Z", "+00:00"))
        except (TypeError, ValueError):
            continue
        if kickoff_dt <= now_utc or status not in {"NS", "TBD"}:
            continue

        teams = row.get("teams", {})
        home = (teams.get("home") or {}).get("name")
        away = (teams.get("away") or {}).get("name")
        if not home or not away:
            continue
        matches.append({
            "home": home,
            "away": away,
            "competition": (row.get("league") or {}).get("name"),
            "kickoff": (row.get("fixture") or {}).get("date"),
        })

    if not matches:
        raise RuntimeError(
            "API-Football returned no upcoming fixtures for today. "
            "Check your subscription coverage and API quota."
        )

    output = []
    for index, match in enumerate(matches, 1):
        print(f"[{index}/{len(matches)}] {match['home']} vs {match['away']}")
        try:
            analysis = predict(match)
        except Exception as exc:
            analysis = {"status": "error", "error": str(exc)}
        output.append({**{k: v for k, v in match.items() if k != "raw"}, "analysis": analysis})

    output.sort(
        key=lambda row: row.get("analysis", {}).get("confidence", 0),
        reverse=True,
    )
    Path("betika_predictions.json").write_text(
        json.dumps(output, indent=2, ensure_ascii=False), encoding="utf-8"
    )

    print("\nUPCOMING MATCH PREDICTIONS")
    print("=" * 90)
    for row in output:
        a = row["analysis"]
        print(f"\n{row['home']} vs {row['away']} | {row.get('kickoff') or 'kickoff unknown'}")
        if a["status"] != "ok":
            print(f"  Not rated: {a.get('status')} {a.get('error', '')}")
            continue
        p = a["probabilities"]
        print(f"  Form: {a['home_api_name']} {a['home_form']['form']} | "
              f"{a['away_api_name']} {a['away_form']['form']}")
        print(f"  1: {p['1']}%  X: {p['X']}%  2: {p['2']}%")
        print(f"  Over 2.5: {p['over_2_5']}% | BTTS Yes: {p['btts_yes']}%")
        print(f"  Pick: {a['pick']} ({a['confidence']}%, {a['confidence_label']})")
        print(f"  Expected goals: {a['expected_goals']} | "
              f"most likely score: {a['scoreline'][0]}-{a['scoreline'][1]}")

    print(f"\nSaved {len(output)} fixtures to betika_predictions.json")
    print(f"API-Football calls this run (excluding cache hits): {API_CALLS}")


if __name__ == "__main__":
    try:
        main()
    except requests.HTTPError as exc:
        print(f"HTTP error: {exc}", file=sys.stderr)
        sys.exit(1)
    except Exception as exc:
        print(f"Error: {exc}", file=sys.stderr)
        sys.exit(1)
