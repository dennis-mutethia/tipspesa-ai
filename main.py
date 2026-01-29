import logging
import time
import signal
import sys

from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.cron import CronTrigger
import pytz  # pip install pytz if not installed

from tasks.autobet import Autobet
from tasks.live_bet import LiveBet
from tasks.live_results import LiveResults
from tasks.predict import Predict
from tasks.predict_sofascore import PredictSofascore
from tasks.predict_jackpot import PredictJackpot
from tasks.results import Results
from tasks.results_sofascore import ResultsSofascore
from tasks.withdraw import Withdraw
from utils.db import Db
from utils.helper import Helper

# Global logging configuration (applies to all modules)
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    datefmt='%Y-%m-%d %H:%M:%S'  # Optional: Custom date format (e.g., 2025-11-04 22:13:45)
)
logger = logging.getLogger(__name__)

profiles = [Helper(phone=profile[0], password=profile[1], investment=profile[2]) for profile in Db().get_active_profiles()]

# Wrapper functions to ensure proper callable passing (avoids instant instantiation)
def results_task():
    results_instance = Results()
    results_instance()  # Assuming __call__ or run method

def predict_task():
    predict_instance = Predict()
    predict_instance()  # Assuming __call__ or run method
    
    
def results_sofascore_task():
    results_sofascore_instance = ResultsSofascore()
    results_sofascore_instance()  # Assuming __call__ or run method

def predict_sofascore_task():
    predict_sofascore_instance = PredictSofascore()
    predict_sofascore_instance()  # Assuming __call__ or run method
    

def withdraw_task():
    withdraw_instance = Withdraw()
    withdraw_instance()  # Assuming __call__ or run method

def autobet_task():
    autobet_instance = Autobet()
    autobet_instance()  # Assuming __call__ or run method (includes Withdraw if needed)
    

def predict_jackpot_task():
    predict_jackpot_instance = PredictJackpot()
    predict_jackpot_instance()  # Assuming __call__ or run method



# Wrapper functions to ensure proper callable passing (avoids instant instantiation)
def live_results_task():
    results_instance = LiveResults()
    results_instance()  # Assuming __call__ or run method

def live_bet_task():    
    live_bet_instance = LiveBet(profiles)
    live_bet_instance()  # Assuming __call__ or run method

if __name__ == "__main__":
    # Start the scheduler with explicit timezone
    scheduler = BackgroundScheduler(timezone=pytz.timezone('Africa/Nairobi'))  # EAT/UTC+3 for Meru, KE
    
    # Add jobs with explicit CronTrigger for absolute wall-clock scheduling
    scheduler.add_job(
        func=live_results_task,
        trigger=CronTrigger(
            hour="*",            
            minute="*/5",  # Every 5 minutes
            second="0"
        ),
        id="live_results_live",
        replace_existing=True,
        misfire_grace_time=30,  # 30s grace for delays
        coalesce=True  # Skip missed runs if piled up
    )
        
    # scheduler.add_job(
    #     func=predict_task,
    #     trigger=CronTrigger(
    #         hour="*",      # Every hour            
    #         minute="0", 
    #         second="0"
    #     ),
    #     id="predict_task",
    #     replace_existing=True,
    #     misfire_grace_time=60,  # 1min grace
    #     coalesce=True
    # )
    
    scheduler.add_job(
        func=live_bet_task,
        trigger=CronTrigger(
            hour="*",            
            minute="*/5",  # Every 5 minutes
            second="0"
        ),
        id="live_bet_task",
        replace_existing=True,
        misfire_grace_time=30,  # 30sec grace
        coalesce=True
    )
    
            
    scheduler.start()
    
    # Graceful shutdown handler
    def shutdown_handler(signum, frame):
        logger.info("Shutting down scheduler...")
        scheduler.shutdown(wait=True)
        sys.exit(0)

    signal.signal(signal.SIGINT, shutdown_handler)
    signal.signal(signal.SIGTERM, shutdown_handler)
    
    # Keep the main thread alive to allow background tasks to run
    try:
        logger.info("Scheduler started. Press Ctrl+C to stop.")
        while True:
            time.sleep(1)
    except (KeyboardInterrupt, SystemExit):
        logger.info("Received interrupt. Shutting down...")
        scheduler.shutdown(wait=True)