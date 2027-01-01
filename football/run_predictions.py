
import logging
import os
import sys
from datetime import datetime, timezone

from utils.db import Db

from football.api_football import APIFootball
from football.fixture_collector import FixtureCollector
from football.prediction_engine import PredictionEngine
from football.prediction_repository import PredictionRepository


logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(message)s"
)

logger = logging.getLogger(__name__)


def print_prediction(item):
    probability = item.get("probability")

    probability_text = (
        f"{probability * 100:.2f}%"
        if probability is not None
        else "N/A"
    )

    print(
        f"\n{item['home_team']} vs {item['away_team']}",
        flush=True
    )
    print(f"Selection:    {item['selection']}", flush=True)
    print(f"Probability:  {probability_text}", flush=True)
    print(f"Recommended:  {item['recommended']}", flush=True)

    if item.get("rejection_reason"):
        print(
            f"Reason:       {item['rejection_reason']}",
            flush=True
        )


def print_report(run_id, collection, analysis, saving, status):
    print("\n")
    print("=" * 65)
    print("                 TIPSPESA AI PREDICTION REPORT")
    print("=" * 65)

    print(f"Run ID:                  {run_id}")
    print(f"Run status:              {status}")

    print("-" * 65)
    print("FIXTURE COLLECTION")

    print(f"Fixtures found:          {collection['fixtures_found']}")
    print(f"Fixtures eligible:       {collection['fixtures_eligible']}")
    print(f"Fixtures saved:          {collection['fixtures_saved']}")
    print(f"Fixture save failures:   {collection['fixtures_failed']}")

    print("-" * 65)
    print("PREDICTION ANALYSIS")

    print(f"Fixtures analysed:       {analysis['fixtures_checked']}")
    print(f"Recommended:             {analysis['recommended_count']}")
    print(f"NO BET:                  {analysis['no_bet_count']}")

    print("-" * 65)
    print("DATABASE")

    print(f"Predictions saved:       {saving['saved']}")
    print(f"Prediction save errors:  {saving['failed']}")

    print("=" * 65)
    print("                 END OF PREDICTION REPORT")
    print("=" * 65)


def run_predictions(
    days_ahead=0,
    cutoff_hours=6,
    trigger_type="manual"
):

    db = None
    api = None
    repository = None
    run_id = None

    collection = {
        "fixtures_found": 0,
        "fixtures_eligible": 0,
        "fixtures_saved": 0,
        "fixtures_failed": 0,
        "fixtures": []
    }

    analysis = {
        "fixtures_checked": 0,
        "recommended_count": 0,
        "no_bet_count": 0,
        "predictions": []
    }

    saving = {
        "saved": 0,
        "failed": 0,
        "prediction_ids": []
    }

    started_at = datetime.now(timezone.utc)
    error_message = None

    try:
        logger.info("Starting TipsPesa AI pipeline")

        if not os.getenv("API_FOOTBALL_KEY"):
            raise ValueError(
                "API_FOOTBALL_KEY environment variable is missing."
            )

        if not os.getenv("DATABASE_URL"):
            raise ValueError(
                "DATABASE_URL environment variable is missing."
            )

        db = Db()
        api = APIFootball()

        repository = PredictionRepository(db)

        run_id = repository.create_run(
            cutoff_hours=cutoff_hours,
            trigger_type=trigger_type,
            started_at=started_at
        )

        logger.info("Created prediction run %s", run_id)

        # STEP 1: Collect today's fixtures.

        collector = FixtureCollector(
            db=db,
            api=api,
            cutoff_hours=cutoff_hours
        )

        collection = collector.collect(
            days_ahead=days_ahead,
            now=started_at,
            save=True
        )

        logger.info(
            "Found %s fixtures; %s passed the cutoff.",
            collection["fixtures_found"],
            collection["fixtures_eligible"]
        )

        # STEP 2: Process and save each match independently.

        engine = PredictionEngine(
            api=api,
            min_probability=60,
            min_probability_gap=10
        )

        total = len(collection["fixtures"])

        logger.info(
            "Starting individual analysis of %s eligible fixtures.",
            total
        )

        for index, fixture in enumerate(
            collection["fixtures"],
            start=1
        ):

            home = fixture.get("home_team", "Unknown")
            away = fixture.get("away_team", "Unknown")

            logger.info(
                "[%s/%s] Analysing %s vs %s",
                index,
                total,
                home,
                away
            )

            try:
                # One API-Football prediction request for this fixture.
                prediction = engine.predict_fixture(fixture)

                analysis["fixtures_checked"] += 1
                analysis["predictions"].append(prediction)

                if prediction.get("recommended", False):
                    analysis["recommended_count"] += 1
                else:
                    analysis["no_bet_count"] += 1

                # Print immediately, before processing the next fixture.
                print_prediction(prediction)

                # Persist immediately, before processing the next fixture.
                result = repository.save_predictions(
                    run_id,
                    [prediction]
                )

                saving["saved"] += result.get("saved", 0)
                saving["failed"] += result.get("failed", 0)

                saving["prediction_ids"].extend(
                    result.get("prediction_ids", [])
                )

                logger.info(
                    "[%s/%s] Database save complete: saved=%s failed=%s",
                    index,
                    total,
                    result.get("saved", 0),
                    result.get("failed", 0)
                )

            except Exception:
                saving["failed"] += 1

                logger.exception(
                    "[%s/%s] Failed processing %s vs %s. "
                    "Continuing with next fixture.",
                    index,
                    total,
                    home,
                    away
                )

        # STEP 3: Record final run statistics.

        if collection["fixtures_failed"] > 0:
            error_message = (
                f"{collection['fixtures_failed']} fixtures "
                "could not be saved."
            )

        if saving["failed"] > 0:
            error_message = (
                (error_message + " ")
                if error_message else ""
            ) + (
                f"{saving['failed']} prediction operations "
                "failed."
            )

        status = repository.finish_run(
            run_id=run_id,
            fixtures_found=collection["fixtures_found"],
            fixtures_eligible=collection["fixtures_eligible"],
            fixtures_analysed=analysis["fixtures_checked"],
            predictions_created=saving["saved"],
            fixtures_rejected=analysis["no_bet_count"],
            error_message=error_message
        )

        print_report(
            run_id,
            collection,
            analysis,
            saving,
            status
        )

        return status == "completed"

    except Exception as exc:

        logger.exception("TipsPesa AI pipeline failed")

        error_message = str(exc)

        if repository and run_id:

            try:
                repository.finish_run(
                    run_id=run_id,
                    fixtures_found=collection["fixtures_found"],
                    fixtures_eligible=collection["fixtures_eligible"],
                    fixtures_analysed=analysis["fixtures_checked"],
                    predictions_created=saving["saved"],
                    fixtures_rejected=analysis["no_bet_count"],
                    error_message=error_message
                )

            except Exception:
                logger.exception(
                    "Could not update failed prediction run."
                )

        return False

    finally:

        if api:
            try:
                api.close()
            except Exception:
                logger.exception("Could not close API client.")

        if db:
            try:
                db.engine.dispose()
            except Exception:
                logger.exception("Could not dispose database engine.")


if __name__ == "__main__":

    days_ahead = int(
        os.getenv("FIXTURE_DAYS_AHEAD", "0")
    )

    cutoff_hours = int(
        os.getenv("FIXTURE_CUTOFF_HOURS", "6")
    )

    trigger_type = os.getenv(
        "PREDICTION_TRIGGER",
        "manual"
    )

    success = run_predictions(
        days_ahead=days_ahead,
        cutoff_hours=cutoff_hours,
        trigger_type=trigger_type
    )

    sys.exit(0 if success else 1)
