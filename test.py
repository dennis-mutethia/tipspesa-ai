

import logging
from tasks.autobet import Autobet
from tasks.live_bet import LiveBet
from tasks.predict import Predict
from tasks.predict_sofascore import PredictSofascore
from tasks.predict_jackpot import PredictJackpot
from tasks.results_sofascore import ResultsSofascore


# Global logging configuration (applies to all modules)
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    datefmt='%Y-%m-%d %H:%M:%S'  # Optional: Custom date format (e.g., 2025-11-04 22:13:45)
)

LiveBet()()