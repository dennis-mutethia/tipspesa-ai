
import re
from difflib import SequenceMatcher

from football.api_football import APIFootball


class TeamMapper:

    def __init__(self, api=None):
        self.api = api or APIFootball()

    @staticmethod
    def normalise(name):
        if not name:
            return ""

        name = str(name).casefold()

        name = re.sub(
            r"\b(fc|cf|sc|afc|club|football club)\b",
            " ",
            name
        )

        name = re.sub(r"[^a-z0-9 ]", " ", name)

        return " ".join(name.split())

    @staticmethod
    def similarity(first, second):
        first = TeamMapper.normalise(first)
        second = TeamMapper.normalise(second)

        if not first or not second:
            return 0.0

        return SequenceMatcher(
            None,
            first,
            second
        ).ratio()

    def find_candidates(self, team_name, country=None):

        results = self.api.search_teams(
            team_name,
            country=country
        )

        candidates = []

        for item in results:

            team = item.get("team") or {}
            venue = item.get("venue") or {}

            api_name = team.get("name")

            if not api_name or not team.get("id"):
                continue

            score = self.similarity(
                team_name,
                api_name
            )

            candidates.append({
                "betika_name": team_name,
                "api_football_id": team.get("id"),
                "api_football_name": api_name,
                "country": team.get("country"),
                "code": team.get("code"),
                "logo": team.get("logo"),
                "venue": venue.get("name"),
                "similarity": round(score, 3)
            })

        candidates.sort(
            key=lambda item: item["similarity"],
            reverse=True
        )

        return candidates

    def resolve(self, team_name, country=None):

        candidates = self.find_candidates(
            team_name,
            country
        )

        if not candidates:
            return {
                "status": "not_found",
                "team_name": team_name,
                "candidates": []
            }

        best = candidates[0]

        # Require a strong match and a clear margin over
        # the second candidate before automatic acceptance.
        second_score = (
            candidates[1]["similarity"]
            if len(candidates) > 1
            else 0.0
        )

        if (
            best["similarity"] >= 0.95
            and best["similarity"] - second_score >= 0.08
        ):
            return {
                "status": "matched",
                "team": best,
                "candidates": candidates
            }

        return {
            "status": "manual_review",
            "team_name": team_name,
            "candidates": candidates
        }
