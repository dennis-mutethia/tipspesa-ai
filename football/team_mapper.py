
import logging
import re
from difflib import SequenceMatcher


logger = logging.getLogger(__name__)


class TeamMapper:

    def __init__(self, api):
        self.api = api

    @staticmethod
    def normalize(name):
        if not name:
            return ""

        name = name.casefold()

        # Remove common generic suffixes, but preserve
        # AFC because it can identify a different club.
        name = re.sub(
            r"\b(football club|fc|cf)\b",
            " ",
            name,
        )

        name = re.sub(r"[^a-z0-9]", "", name)

        return name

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

        # Deduplicate by API-Football team ID.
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

        # Exact normalized matches are safer than approximate matches.
        exact_matches = [
            candidate
            for candidate in candidates
            if candidate["exact_match"]
        ]

        # Accept only one unique exact match.
        if len(exact_matches) == 1:
            return {
                "status": "matched",
                "team_name": team_name,
                "team": exact_matches[0],
                "candidates": candidates[:5],
            }

        # If there are multiple exact matches, don't guess.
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
