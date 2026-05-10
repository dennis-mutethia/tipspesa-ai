import logging
import time
import signal
import sys

from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.cron import CronTrigger
import pytz 

from tasks.smart_autobet import SmartAutobet
from tasks.predict import Predict
from tasks.results import Results
from tasks.sync_bets import SyncBets
from tasks.withdraw import Withdraw

# Global logging configuration (applies to all modules)
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    datefmt='%Y-%m-%d %H:%M:%S'  # Optional: Custom date format (e.g., 2025-11-04 22:13:45)
)
logger = logging.getLogger(__name__)


# Wrapper functions to ensure proper callable passing (avoids instant instantiation)
def results_task():
    results_instance = Results()
    results_instance()  

def predict_task():
    predict_instance = Predict()
    predict_instance()   
    
    autobet_task()  # Trigger autobet immediately after predictions are made    
    sync_bets_task()  # Trigger sync bets immediately after predictions are made
    
def autobet_task():
    autobet_instance = SmartAutobet()   # Autobet()
    autobet_instance()     
    
def sync_bets_task():
    sync_bets_instance = SyncBets()
    sync_bets_instance()  
    
def withdraw_task():
    withdraw_instance = Withdraw()
    withdraw_instance()      

if __name__ == "__main__":
    # Start the scheduler with explicit timezone
    scheduler = BackgroundScheduler(timezone=pytz.timezone('Africa/Nairobi'))  # EAT/UTC+3 for Meru, KE
    
    # Add jobs with explicit CronTrigger for absolute wall-clock scheduling
    scheduler.add_job(
        func=results_task,
        trigger=CronTrigger(
            hour="*",   # Every hour
            minute="*", # Every minute
            second="0"  
        ),
        id="results_cron",
        replace_existing=True,
        misfire_grace_time=30,  # 30s grace for delays
        coalesce=True           # Skip missed runs if piled up
    )
        
    scheduler.add_job(
        func=predict_task,
        trigger=CronTrigger(
            hour="*",   # Every hour
            minute="0/30", # At minute 0 and 30 of every hour
            second="0"
        ),
        id="predict_task",
        replace_existing=True,
        misfire_grace_time=60,  # 1min grace
        coalesce=True
    )
     
    # scheduler.add_job(
    #     func=autobet_task,
    #     trigger=CronTrigger(
    #         hour="*",         # Every hour
    #         minute="15, 45",      # At 15th minute of every hour
    #         second="0"
    #     ),
    #     id="autobet_task",
    #     replace_existing=True,
    #     misfire_grace_time=60,  # 1min grace
    #     coalesce=True
    # )
    
    scheduler.add_job(
        func=sync_bets_task,
        trigger=CronTrigger(
            hour="*",           # Every hour
            minute="*/5",      # At 5 mins intervals (0, 5, 10, 15, 20, 25, 30, 35, 40, 45, 50, 55)
            second="0"
        ),
        id="sync_bets_task",
        replace_existing=True,
        misfire_grace_time=60,  # 1min grace
        coalesce=True   
    )
        
    scheduler.add_job(
        func=withdraw_task,
        trigger=CronTrigger(
            hour="6",   # At 6am daily
            minute="0", 
            second="0"
        ),
        id="withdraw_task",
        replace_existing=True,
        misfire_grace_time=60,  # 1min grace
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