
import json
import logging
import re
from pathlib import Path
from difflib import SequenceMatcher


logger = logging.getLogger(__name__)


class TeamMapper:

    def __init__(self, api, mappings_file="data/team_mappings.json"):
        self.api = api
        self.mappings_file = Path(mappings_file)
        self.manual_mappings = self._load_mappings()

    def _load_mappings(self):
        try:
            if not self.mappings_file.exists():
                return {}

            with self.mappings_file.open(
                "r",
                encoding="utf-8",
            ) as file:
                payload = json.load(file)

            teams = payload.get("teams", {})

            if not isinstance(teams, dict):
                return {}

            return {
                self.normalize(name): details
                for name, details in teams.items()
                if isinstance(details, dict)
            }

        except (OSError, json.JSONDecodeError):
            logger.exception("Could not load team mappings.")
            return {}

    @staticmethod
    def normalize(name):
        if not name:
            return ""

        name = name.casefold()

        name = re.sub(
            r"\b(football club|fc|cf)\b",
            " ",
            name,
        )

        return re.sub(r"[^a-z0-9]", "", name)

    @staticmethod
    def _extract_response(payload):
        if isinstance(payload, list):
            return payload

        if isinstance(payload, dict):
            response = payload.get("response")

            if isinstance(response, list):
                return response

            data = payload.get("data")

            if isinstance(data, list):
                return data

        return []

    def _manual_match(self, team_name):
        details = self.manual_mappings.get(
            self.normalize(team_name)
        )

        if not details:
            return None

        try:
            team_id = int(details["id"])
        except (KeyError, TypeError, ValueError):
            logger.warning(
                "Invalid saved team mapping for %s",
                team_name,
            )
            return None

        return {
            "id": team_id,
            "name": details.get("name", team_name),
            "country": details.get("country"),
            "similarity": 1.0,
            "exact_match": True,
            "source": "manual_mapping",
        }

    def find_candidates(self, team_name, country=None):
        if not team_name:
            return []

        try:
            payload = self.api.search_teams(
                team_name,
                country=country,
            )

        except Exception:
            logger.exception(
                "Team search failed for %s",
                team_name,
            )
            return []

        results = self._extract_response(payload)

        target = self.normalize(team_name)
        candidates = []

        for item in results:
            if not isinstance(item, dict):
                continue

            team = item.get("team") or {}

            if not isinstance(team, dict):
                team = {}

            venue = item.get("venue") or {}

            if not isinstance(venue, dict):
                venue = {}

            name = team.get("name") or item.get("name")
            team_id = team.get("id") or item.get("id")

            if not name or not team_id:
                continue

            team_country = (
                team.get("country")
                or item.get("country")
            )

            if country and team_country:
                if team_country.casefold() != country.casefold():
                    continue

            normalized_name = self.normalize(name)

            similarity = SequenceMatcher(
                None,
                target,
                normalized_name,
            ).ratio()

            candidates.append({
                "id": team_id,
                "name": name,
                "country": team_country,
                "code": team.get("code"),
                "logo": team.get("logo"),
                "venue": venue,
                "similarity": round(similarity, 4),
                "exact_match": normalized_name == target,
            })

        unique = {}

        for candidate in candidates:
            unique[candidate["id"]] = candidate

        candidates = list(unique.values())

        candidates.sort(
            key=lambda item: item["similarity"],
            reverse=True,
        )

        return candidates

    def resolve(self, team_name, country=None):

        # First check verified manual mappings.
        manual = self._manual_match(team_name)

        if manual:
            if country and manual.get("country"):
                if manual["country"].casefold() != country.casefold():
                    return {
                        "status": "manual_review",
                        "team_name": team_name,
                        "team": None,
                        "candidates": [],
                    }

            return {
                "status": "matched",
                "team_name": team_name,
                "team": manual,
                "candidates": [manual],
            }

        candidates = self.find_candidates(
            team_name,
            country=country,
        )

        if not candidates:
            return {
                "status": "not_found",
                "team_name": team_name,
                "team": None,
                "candidates": [],
            }

        exact_matches = [
            candidate
            for candidate in candidates
            if candidate["exact_match"]
        ]

        if len(exact_matches) == 1:
            return {
                "status": "matched",
                "team_name": team_name,
                "team": exact_matches[0],
                "candidates": candidates[:5],
            }

        if len(exact_matches) > 1:
            return {
                "status": "manual_review",
                "team_name": team_name,
                "team": None,
                "candidates": candidates[:5],
            }

        best = candidates[0]

        second_score = (
            candidates[1]["similarity"]
            if len(candidates) > 1
            else 0
        )

        if (
            best["similarity"] >= 0.95
            and best["similarity"] - second_score >= 0.08
        ):
            return {
                "status": "matched",
                "team_name": team_name,
                "team": best,
                "candidates": candidates[:5],
            }

        return {
            "status": "manual_review",
            "team_name": team_name,
            "team": None,
            "candidates": candidates[:5],
        }
