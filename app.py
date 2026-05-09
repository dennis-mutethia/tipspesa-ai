from datetime import datetime, timedelta
import logging
import os
from dotenv import load_dotenv

from flask import Flask, render_template, request
import pytz

from utils.db import Db
from utils.helper import Helper

app = Flask(__name__)
app.config['SEND_FILE_MAX_AGE_DEFAULT'] = 31536000  # One year in seconds

# Load environment variables from .env file
load_dotenv()

# JWT Configuration
# app.config['SECRET_KEY'] = os.getenv('SECRET_KEY')
# app.config['JWT_SECRET_KEY'] = os.getenv('JWT_SECRET_KEY', os.getenv('SECRET_KEY'))
# app.config['JWT_TOKEN_LOCATION'] = ['cookies']
# app.config['JWT_COOKIE_SECURE'] = True          # HTTPS only (Vercel uses HTTPS)
# app.config['JWT_COOKIE_HTTPONLY'] = True         # No JS access to cookie
# app.config['JWT_COOKIE_SAMESITE'] = 'Lax'
# app.config['JWT_COOKIE_CSRF_PROTECT'] = True     # CSRF protection for cookie-based JWT
# app.config['JWT_ACCESS_TOKEN_EXPIRES'] = timedelta(minutes=30)
# app.config['JWT_REFRESH_TOKEN_EXPIRES'] = timedelta(days=7)

# jwt = JWTManager(app)
# login_manager = LoginManager()
# login_manager.init_app(app)
# login_manager.login_view = 'login'

# Global logging configuration (applies to all modules)
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    datefmt='%Y-%m-%d %H:%M:%S'  # Optional: Custom date format (e.g., 2025-11-04 22:13:45)
)
logger = logging.getLogger(__name__)

helper = Helper()

@app.route('/', methods=['GET'])
def index():    
    completed_limit = request.args.get('completed_limit', 5, type=int)
    upcoming_limit = request.args.get('upcoming_limit', 5, type=int)
    current_time = datetime.now(pytz.timezone('Africa/Nairobi'))
    yesterday = (current_time - timedelta(days=1)).strftime("%A")
    today = (current_time).strftime("%A")
    tomorrow = (current_time + timedelta(days=1)).strftime("%A")
    
    matches = helper.fetch_matches(
        day='', 
        comparator='=',
        status="AND kickoff::date >= CURRENT_DATE",
        limit=1000,
    )
    logger.info("Fetched %d today matches", len(matches))
    #sort matches by kickoff time descending
    matches.sort(key=lambda x: x.kickoff, reverse=True)
        
    completed_matches = [match for match in matches if match.kickoff.replace(tzinfo=pytz.timezone('Africa/Nairobi')) < current_time and match.status and 'mins' not in match.status.lower() ]
    live_matches = [match for match in matches if match.status and 'mins' in match.status.lower() ]
    upcoming_matches = [match for match in matches if match.kickoff.replace(tzinfo=pytz.timezone('Africa/Nairobi')) > current_time ]

    return render_template('index.html', 
                           matches=matches, live_matches=live_matches, completed_matches=completed_matches, upcoming_matches=upcoming_matches, 
                           yesterday=yesterday, today=today, tomorrow=tomorrow, completed_limit=completed_limit, upcoming_limit=upcoming_limit,
                           page='home'
                    )


if __name__ == '__main__':
    debug_mode = os.getenv('IS_DEBUG', 'False') in ['True', '1', 't']
    if debug_mode:
        app.run(debug=debug_mode)
    else:
        app.run()
