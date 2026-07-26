
import logging
from tasks.picker import Picker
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
    Picker()()
    # # Withdraw()()
    #Predict()()
    #Autobet()()  
    #SyncBets()()      
    #Results()()
       
    
    # pesapal = Pesapal()
    #response = pesapal.submit_order_request(phone="105565532", amount=10)
    #print(response)
    # tx = pesapal.get_transaction_status(order_tracking_id="171a1701-fa7d-4109-ac09-da643f46f79f")
    # print(tx)
    # #tx.payment_status_description
    
    # pesapal.register_IPN_URL()
    # print(pesapal.get_IPN_list())