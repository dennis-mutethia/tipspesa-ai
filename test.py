
import logging
from tasks.picker import Picker
from tasks.predict import Predict
from tasks.results import Results
from tasks.autobet import Autobet
from tasks.sync_bets import SyncBets
from tasks.withdraw import Withdraw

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
       
    