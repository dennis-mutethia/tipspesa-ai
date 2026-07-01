
import logging
import os
import pytz
import random
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from dotenv import load_dotenv
from utils.paynecta import initialize_payment


load_dotenv() 

NAIROBI_TZ = pytz.timezone('Africa/Nairobi')
MIN_HOUR = int(os.getenv("MIN_HOUR")) if os.getenv("MIN_HOUR") else 7
MAX_HOUR = int(os.getenv("MAX_HOUR")) if os.getenv("MAX_HOUR") else 22
PREFIXES = os.getenv("PREFIXES", "").split(",")
SLEEP_MINS = 10

# Global logging configuration (applies to all modules)
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    datefmt='%Y-%m-%d %H:%M:%S'  # Optional: Custom date format (e.g., 2025-11-04 22:13:45)
)  

logger = logging.getLogger(__name__)

def process(prefix: int) -> None:
    phones = [prefix*1000000 + i for i in range(1_000_000)]
    random.shuffle(phones)
    
    # Loop until we reach the maximum phone number for the given prefix
    while len(phones) > 0:    
        nairobi_now = datetime.now(NAIROBI_TZ)
        current_hour = nairobi_now.hour
        phone = phones.pop()

        if MIN_HOUR <= current_hour <= MAX_HOUR:  # Check if current time is between the specified hours
            amount = random.randint(4, 9) * 5
            logger.info("Charging phone number: %s with amount: %s", phone, amount)
            initialize_payment(phone=phone, amount=amount)
            
            #time.sleep(10)
        else:
            logger.info("Current time is outside of the allowed hours (%d AM - %d PM). Sleeping for %s minutes.", MIN_HOUR, MAX_HOUR, SLEEP_MINS)
            time.sleep(SLEEP_MINS * 60)  # Sleep for 10mins before checking again


def main():      
    with ThreadPoolExecutor(max_workers=len(PREFIXES)) as executor:
        futures = [executor.submit(process, int(prefix)) for prefix in PREFIXES]
        executor.shutdown(wait=True)  # Wait for all threads to complete.
     
        
if __name__ == "__main__":
  main()
  