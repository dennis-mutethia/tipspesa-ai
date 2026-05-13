
import logging
import os
from dotenv import load_dotenv
import requests

load_dotenv() 

# Configure logging for debugging and monitoring
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

BASE_URL = "https://paynecta.co.ke/api/v1"
HEADERS = {
    "Authorization": f"Basic {os.getenv("PALPLUSS_BASIC")}",
    "Content-Type": "application/json",
    "X-User-Email": f"{os.getenv("PAYNECTA_EMAIL")}",
    "X-API-Key": f"{os.getenv("PAYNECTA_API_KEY")}"
}
    
def verify():
    response = requests.get(
        f"{BASE_URL}/auth/verify", 
        headers=HEADERS, 
        timeout=10
    )
    
    response_json = response.json()
    logger.info(response_json)

def initialize_payment(phone: int, amount: int):
    payload = {
        "code": os.getenv("PATNECTA_CODE"),
        "mobile_number": f"254{phone}",
        "amount": amount
    } 

    response = requests.post(
        f"{BASE_URL}/payment/initialize", 
        headers=HEADERS, 
        json=payload,
        timeout=10
    )

    response_json = response.json()
    logger.info(response_json)
    
    return response_json
    

def query_payment_status(transaction_reference: str):
    response = requests.get(
        f"{BASE_URL}/payment/status?transaction_reference={transaction_reference}", 
        headers=HEADERS, 
        timeout=10
    )
    
    response_json = response.json()
    logger.info(response_json)
    
    return response_json