
import logging
from tasks.predict import Predict
from tasks.results import Results
from tasks.autobet import Autobet
from tasks.sync_bets import SyncBets
from tasks.withdraw import Withdraw
from utils.pesapal import Pesapal

# Global logging configuration (applies to all modules)
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    datefmt='%Y-%m-%d %H:%M:%S'  # Optional: Custom date format (e.g., 2025-11-04 22:13:45)
)

if __name__ == "__main__":
    # SyncBets()()
    # Withdraw()()
    #Predict()()
    #Autobet()()        
    # Results()()
       
    
    pesapal = Pesapal()
    # response = pesapal.submit_order_request(phone="105565532", amount=1)
    tx = pesapal.get_transaction_status(order_tracking_id="f1c4725b-1a44-4a23-ac5a-da658121e88a")
    print(tx)
    #tx.payment_status_description