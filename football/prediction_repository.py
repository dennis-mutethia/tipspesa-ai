
import json
import logging

from datetime import datetime, timedelta, timezone


logger = logging.getLogger(__name__)


class PredictionRepository:

    PROVIDER = "api_football"

    def __init__(self, db):
        self.db = db

    @staticmethod
    def utc_now():
        return datetime.now(timezone.utc)

    def create_run(
        self,
        cutoff_hours=6,
        trigger_type="scheduled",
        started_at=None
    ):
        """
        Create a new prediction run.

        Returns the database run ID.
        """

        started_at = started_at or self.utc_now()

        if started_at.tzinfo is None:
            started_at = started_at.replace(
                tzinfo=timezone.utc
            )
        else:
            started_at = started_at.astimezone(
                timezone.utc
            )

        cutoff_at = started_at + timedelta(
            hours=cutoff_hours
        )

        with self.db.conn.cursor() as cursor:

            cursor.execute(
                """
                INSERT INTO tp_prediction_runs (
                    trigger_type,
                    started_at,
                    execution_timezone,
                    cutoff_hours,
                    cutoff_at,
                    status
                )
                VALUES (
                    %s, %s, 'UTC', %s, %s, 'running'
                )
                RETURNING id
                """,
                (
                    trigger_type,
                    started_at,
                    cutoff_hours,
                    cutoff_at
                )
            )

            result = cursor.fetchone()

            if not result:
                raise RuntimeError(
                    "Failed to create prediction run."
                )

            run_id = result[0]

        logger.info(
            "Created prediction run: %s",
            run_id
        )

        return run_id

    def get_fixture_database_id(self, provider_fixture_id):

        if not provider_fixture_id:
            return None

        with self.db.conn.cursor() as cursor:

            cursor.execute(
                """
                SELECT id
                FROM tp_fixtures
                WHERE provider = %s
                  AND provider_fixture_id = %s
                LIMIT 1
                """,
                (
                    self.PROVIDER,
                    provider_fixture_id
                )
            )

            result = cursor.fetchone()

            return result[0] if result else None

    def save_prediction(
        self,
        run_id,
        prediction
    ):
        """
        Save one prediction.

        NO BET predictions are saved too.
        Missing probabilities remain NULL.
        """

        fixture_id = self.get_fixture_database_id(
            prediction.get("fixture_id")
        )

        if not fixture_id:

            logger.warning(
                "Fixture not found in database: %s",
                prediction.get("fixture_id")
            )

            return None

        probability = prediction.get("probability")

        if probability is not None:

            probability = float(probability)

            if not 0 <= probability <= 1:
                raise ValueError(
                    "Prediction probability must be between 0 and 1."
                )

        prediction_data = (
            prediction.get("prediction_data") or {}
        )

        with self.db.conn.cursor() as cursor:

            cursor.execute(
                """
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
                    recommended,
                    rejection_reason,
                    rationale,
                    prediction_data
                )
                VALUES (
                    %s, %s, %s, %s, %s, %s, %s,
                    %s, %s, %s, %s, %s, %s, %s::jsonb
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
                    recommended = EXCLUDED.recommended,
                    rejection_reason = EXCLUDED.rejection_reason,
                    rationale = EXCLUDED.rationale,
                    prediction_data = EXCLUDED.prediction_data
                RETURNING id
                """,
                (
                    run_id,
                    fixture_id,
                    prediction.get("model") or "unknown",
                    prediction.get("model_version") or "1.0.0",
                    prediction.get("market_key") or "unknown",
                    prediction.get("market_name") or "Unknown",
                    prediction.get("selection") or "NO BET",
                    probability,
                    prediction.get("confidence"),
                    prediction.get("data_quality"),
                    bool(prediction.get("recommended", False)),
                    prediction.get("rejection_reason"),
                    prediction.get("rationale"),
                    json.dumps(prediction_data)
                )
            )

            result = cursor.fetchone()

            return result[0] if result else None

    def save_predictions(
        self,
        run_id,
        predictions
    ):
        """
        Save all predictions for a run.

        Returns counts for successful and failed saves.
        """

        saved_count = 0
        failed_count = 0
        saved_ids = []

        for prediction in predictions:

            try:

                prediction_id = self.save_prediction(
                    run_id,
                    prediction
                )

                if prediction_id is not None:
                    saved_count += 1
                    saved_ids.append(prediction_id)
                else:
                    failed_count += 1

            except Exception:

                failed_count += 1

                logger.exception(
                    "Failed to save prediction for fixture %s",
                    prediction.get("fixture_id")
                )

        return {
            "saved_count": saved_count,
            "failed_count": failed_count,
            "prediction_ids": saved_ids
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
        """
        Complete a prediction run and save its statistics.
        """

        if error_message:

            status = (
                "partial"
                if predictions_created > 0
                else "failed"
            )

        else:
            status = "completed"

        with self.db.conn.cursor() as cursor:

            cursor.execute(
                """
                UPDATE tp_prediction_runs
                SET
                    completed_at = NOW(),
                    fixtures_found = %s,
                    fixtures_eligible = %s,
                    fixtures_analysed = %s,
                    fixtures_rejected = %s,
                    predictions_created = %s,
                    status = %s,
                    error_message = %s
                WHERE id = %s
                RETURNING id
                """,
                (
                    fixtures_found,
                    fixtures_eligible,
                    fixtures_analysed,
                    fixtures_rejected,
                    predictions_created,
                    status,
                    error_message,
                    run_id
                )
            )

            result = cursor.fetchone()

            if not result:
                raise ValueError(
                    f"Prediction run {run_id} was not found."
                )

        logger.info(
            "Prediction run %s finished with status %s",
            run_id,
            status
        )

        return status

    def get_run(self, run_id):

        with self.db.conn.cursor() as cursor:

            cursor.execute(
                """
                SELECT
                    id,
                    run_reference,
                    trigger_type,
                    started_at,
                    completed_at,
                    cutoff_hours,
                    cutoff_at,
                    fixtures_found,
                    fixtures_eligible,
                    fixtures_analysed,
                    fixtures_rejected,
                    predictions_created,
                    status,
                    error_message
                FROM tp_prediction_runs
                WHERE id = %s
                """,
                (run_id,)
            )

            result = cursor.fetchone()

            if not result:
                return None

            columns = [
                description[0]
                for description in cursor.description
            ]

            return dict(zip(columns, result))

    def get_run_predictions(self, run_id):

        with self.db.conn.cursor() as cursor:

            cursor.execute(
                """
                SELECT
                    p.id,
                    f.provider_fixture_id,
                    f.kickoff_at,
                    home.name AS home_team,
                    away.name AS away_team,
                    c.name AS competition,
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
                    p.rationale
                FROM tp_predictions p

                JOIN tp_fixtures f
                    ON f.id = p.fixture_id

                LEFT JOIN tp_teams home
                    ON home.id = f.home_team_id

                LEFT JOIN tp_teams away
                    ON away.id = f.away_team_id

                LEFT JOIN tp_competitions c
                    ON c.id = f.competition_id

                WHERE p.run_id = %s

                ORDER BY f.kickoff_at ASC
                """,
                (run_id,)
            )

            columns = [
                description[0]
                for description in cursor.description
            ]

            return [
                dict(zip(columns, row))
                for row in cursor.fetchall()
            ]
