
class DataQualityChecker:
    """
    Checks historical-data sufficiency before prediction.

    Insufficient evidence means no selection.
    """

    def __init__(
        self,
        minimum_overall_matches=5,
        minimum_venue_matches=3
    ):
        self.minimum_overall_matches = minimum_overall_matches
        self.minimum_venue_matches = minimum_venue_matches

    def check(self, analysis):

        if not isinstance(analysis, dict):
            return {
                "approved": False,
                "reasons": ["Invalid analysis."]
            }

        form = analysis.get("team_form") or {}

        home_form = form.get("home_form") or {}
        away_form = form.get("away_form") or {}

        home_overall = home_form.get("overall") or {}
        away_overall = away_form.get("overall") or {}

        home_venue = home_form.get("at_home") or {}
        away_venue = away_form.get("away") or {}

        reasons = []

        if (
            home_overall.get("matches_played", 0)
            < self.minimum_overall_matches
        ):
            reasons.append(
                "Insufficient recent home-team match history."
            )

        if (
            away_overall.get("matches_played", 0)
            < self.minimum_overall_matches
        ):
            reasons.append(
                "Insufficient recent away-team match history."
            )

        if (
            home_venue.get("matches_played", 0)
            < self.minimum_venue_matches
        ):
            reasons.append(
                "Insufficient home-team home-match history."
            )

        if (
            away_venue.get("matches_played", 0)
            < self.minimum_venue_matches
        ):
            reasons.append(
                "Insufficient away-team away-match history."
            )

        statistics = analysis.get("statistics") or {}

        if not statistics.get("available"):
            reasons.append(
                "Statistical model could not calculate probabilities."
            )

        return {
            "approved": len(reasons) == 0,
            "reasons": reasons,
            "sample_sizes": {
                "home_overall": home_overall.get(
                    "matches_played", 0
                ),
                "away_overall": away_overall.get(
                    "matches_played", 0
                ),
                "home_at_home": home_venue.get(
                    "matches_played", 0
                ),
                "away_away": away_venue.get(
                    "matches_played", 0
                )
            }
        }
