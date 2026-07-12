
import logging
import os
import time
from dotenv import load_dotenv
import requests

load_dotenv() 

# Configure logging for debugging and monitoring
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

BASE_URL = os.getenv("PAYNECTA_BASE_URL", "https://paynecta.co.ke/api/v1")
HEADERS = {
    "Content-Type": "application/json",
    "X-User-Email": f"{os.getenv("PAYNECTA_EMAIL")}",
    "X-API-Key": f"{os.getenv("PAYNECTA_API_KEY")}"
}
TIMEOUT_SEC = 60
SLEEP_SEC = 10
    
def verify():
    try:
        response = requests.get(
            f"{BASE_URL}/auth/verify", 
            headers=HEADERS, 
            timeout=TIMEOUT_SEC
        )
        
        response_json = response.json()
        logger.info(response_json)
    except Exception as e:
        logger.error("Error verifying Paynecta credentials: %s", e)

def initialize_payment(phone: int, amount: int):
    payload = {
        "code": os.getenv("PAYNECTA_CODE"),
        "mobile_number": f"254{phone}",
        "amount": amount
    } 
    
    try:
        response = requests.post(
            f"{BASE_URL}/payment/initialize", 
            headers=HEADERS, 
            json=payload,
            timeout=TIMEOUT_SEC
        )
        
        logger.info(response.text)

        response_json = response.json()
        
        return response_json
    except Exception as e:
        logger.error("Error initializing payment: %s", e)
        time.sleep(SLEEP_SEC)
        return None
    

def query_payment_status(transaction_reference: str):
    try:
        response = requests.get(
            f"{BASE_URL}/payment/status?transaction_reference={transaction_reference}", 
            headers=HEADERS, 
            timeout=TIMEOUT_SEC
        )
        
        response_json = response.json()
        logger.info(response_json)
        
        return response_json
    except Exception as e:
        logger.error("Error querying payment status: %s", e)
        return None