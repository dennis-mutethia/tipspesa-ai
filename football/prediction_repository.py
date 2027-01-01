
import json
import logging
from datetime import datetime, timedelta, timezone

from sqlalchemy import text


logger = logging.getLogger(__name__)


class PredictionRepository:

    def __init__(self, db):
        self.db = db

    @staticmethod
    def to_utc(value):
        if value is None:
            return datetime.now(timezone.utc)

        if value.tzinfo is None:
            return value.replace(tzinfo=timezone.utc)

        return value.astimezone(timezone.utc)

    @staticmethod
    def json_value(value):
        return json.dumps(value or {}, default=str)

    def create_run(
        self,
        cutoff_hours=6,
        trigger_type="scheduled",
        started_at=None
    ):
        started_at = self.to_utc(started_at)

        cutoff_at = started_at + timedelta(
            hours=cutoff_hours
        )

        query = text("""
            INSERT INTO tp_prediction_runs (
                trigger_type,
                started_at,
                execution_timezone,
                cutoff_hours,
                cutoff_at,
                status
            )
            VALUES (
                :trigger_type,
                :started_at,
                'UTC',
                :cutoff_hours,
                :cutoff_at,
                'running'
            )
            RETURNING id
        """)

        with self.db.engine.begin() as conn:
            result = conn.execute(query, {
                "trigger_type": trigger_type,
                "started_at": started_at,
                "cutoff_hours": cutoff_hours,
                "cutoff_at": cutoff_at
            })

            return result.scalar_one()

    def get_fixture_database_id(self, provider_fixture_id):
        query = text("""
            SELECT id
            FROM tp_fixtures
            WHERE provider = 'api_football'
              AND provider_fixture_id = :provider_fixture_id
            LIMIT 1
        """)

        with self.db.engine.connect() as conn:
            result = conn.execute(query, {
                "provider_fixture_id": provider_fixture_id
            })

            row = result.fetchone()

            return row[0] if row else None

    def save_prediction(self, run_id, prediction):
        fixture_id = self.get_fixture_database_id(
            prediction["fixture_id"]
        )

        if fixture_id is None:
            raise ValueError(
                "Fixture not found in tp_fixtures: "
                f"{prediction['fixture_id']}"
            )

        probability = prediction.get("probability")

        if probability is not None:
            probability = float(probability)

            if not 0 <= probability <= 1:
                raise ValueError(
                    f"Invalid probability: {probability}"
                )

        query = text("""
            INSERT INTO tp_predictions (
                run_id,
                fixture_id,
                model_name,
                model_version,
                market_key,
                market_name,
                selection,
                probability,
                confidence_label,
                data_quality,
                offered_odds,
                expected_value,
                recommended,
                rejection_reason,
                rationale,
                prediction_data
            )
            VALUES (
                :run_id,
                :fixture_id,
                :model_name,
                :model_version,
                :market_key,
                :market_name,
                :selection,
                :probability,
                :confidence_label,
                :data_quality,
                :offered_odds,
                :expected_value,
                :recommended,
                :rejection_reason,
                :rationale,
                CAST(:prediction_data AS JSONB)
            )
            ON CONFLICT (
                run_id,
                fixture_id,
                model_name,
                model_version,
                market_key,
                selection
            )
            DO UPDATE SET
                probability = EXCLUDED.probability,
                confidence_label = EXCLUDED.confidence_label,
                data_quality = EXCLUDED.data_quality,
                offered_odds = EXCLUDED.offered_odds,
                expected_value = EXCLUDED.expected_value,
                recommended = EXCLUDED.recommended,
                rejection_reason = EXCLUDED.rejection_reason,
                rationale = EXCLUDED.rationale,
                prediction_data = EXCLUDED.prediction_data
            RETURNING id
        """)

        with self.db.engine.begin() as conn:
            result = conn.execute(query, {
                "run_id": run_id,
                "fixture_id": fixture_id,
                "model_name": prediction["model"],
                "model_version": prediction["model_version"],
                "market_key": prediction["market_key"],
                "market_name": prediction["market_name"],
                "selection": prediction["selection"],
                "probability": probability,
                "confidence_label": prediction.get("confidence"),
                "data_quality": prediction.get("data_quality"),
                "offered_odds": prediction.get("offered_odds"),
                "expected_value": prediction.get("expected_value"),
                "recommended": bool(
                    prediction.get("recommended", False)
                ),
                "rejection_reason": prediction.get(
                    "rejection_reason"
                ),
                "rationale": prediction.get("rationale"),
                "prediction_data": self.json_value(
                    prediction.get("prediction_data")
                )
            })

            return result.scalar_one()

    def save_predictions(self, run_id, predictions):
        saved = 0
        failed = 0
        prediction_ids = []

        for prediction in predictions:
            try:
                prediction_id = self.save_prediction(
                    run_id,
                    prediction
                )

                prediction_ids.append(prediction_id)
                saved += 1

            except Exception:
                failed += 1

                logger.exception(
                    "Failed saving prediction for fixture %s",
                    prediction.get("fixture_id")
                )

        return {
            "saved": saved,
            "failed": failed,
            "prediction_ids": prediction_ids
        }

    def finish_run(
        self,
        run_id,
        fixtures_found,
        fixtures_eligible,
        fixtures_analysed,
        predictions_created,
        fixtures_rejected=0,
        error_message=None
    ):
        if error_message:
            status = (
                "partial"
                if predictions_created > 0
                else "failed"
            )
        else:
            status = "completed"

        query = text("""
            UPDATE tp_prediction_runs
            SET
                completed_at = NOW(),
                fixtures_found = :fixtures_found,
                fixtures_eligible = :fixtures_eligible,
                fixtures_analysed = :fixtures_analysed,
                fixtures_rejected = :fixtures_rejected,
                predictions_created = :predictions_created,
                status = :status,
                error_message = :error_message
            WHERE id = :run_id
        """)

        with self.db.engine.begin() as conn:
            conn.execute(query, {
                "run_id": run_id,
                "fixtures_found": fixtures_found,
                "fixtures_eligible": fixtures_eligible,
                "fixtures_analysed": fixtures_analysed,
                "fixtures_rejected": fixtures_rejected,
                "predictions_created": predictions_created,
                "status": status,
                "error_message": error_message
            })

        return status

    def get_run(self, run_id):
        query = text("""
            SELECT *
            FROM tp_prediction_runs
            WHERE id = :run_id
        """)

        with self.db.engine.connect() as conn:
            result = conn.execute(query, {
                "run_id": run_id
            })

            row = result.mappings().first()

            return dict(row) if row else None

    def get_run_predictions(self, run_id):
        query = text("""
            SELECT
                p.id AS prediction_id,
                p.model_name,
                p.model_version,
                p.market_key,
                p.market_name,
                p.selection,
                p.probability,
                p.confidence_label,
                p.data_quality,
                p.recommended,
                p.rejection_reason,
                p.rationale,
                p.prediction_data,

                f.provider_fixture_id,
                f.kickoff_at,
                f.status,

                ht.name AS home_team,
                at.name AS away_team,

                c.name AS competition,
                c.country AS competition_country

            FROM tp_predictions p

            JOIN tp_fixtures f
                ON f.id = p.fixture_id

            LEFT JOIN tp_teams ht
                ON ht.id = f.home_team_id

            LEFT JOIN tp_teams at
                ON at.id = f.away_team_id

            LEFT JOIN tp_competitions c
                ON c.id = f.competition_id

            WHERE p.run_id = :run_id

            ORDER BY f.kickoff_at ASC
        """)

        with self.db.engine.connect() as conn:
            result = conn.execute(query, {
                "run_id": run_id
            })

            return [
                dict(row)
                for row in result.mappings().all()
            ]
