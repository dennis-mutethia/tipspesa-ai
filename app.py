from datetime import datetime, timedelta
import logging
import os
from dotenv import load_dotenv
import pytz

from flask import Flask, render_template, request, redirect, url_for, flash
from flask_login import current_user, logout_user

from utils.db import Db
from utils.helper import Helper

app = Flask(__name__)
app.config['SEND_FILE_MAX_AGE_DEFAULT'] = 31536000
app.config['SECRET_KEY'] = os.getenv('SECRET_KEY', 'dev-secret-key')

load_dotenv()

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    datefmt='%Y-%m-%d %H:%M:%S'
)
logger = logging.getLogger(__name__)

helper = Helper()


# Jinja2 globals
app.jinja_env.globals.update(min=min, max=max)

@app.route('/', methods=['GET'])
def index():
    completed_limit = request.args.get('completed_limit', 5, type=int)
    upcoming_limit = request.args.get('upcoming_limit', 5, type=int)
    current_time = datetime.now(pytz.timezone('Africa/Nairobi'))
    today = current_time.strftime("%A")
    tomorrow = (current_time + timedelta(days=1)).strftime("%A")

    matches = helper.fetch_matches(
        day='',
        comparator='>=',
        status="",
        limit=1000,
    )
    logger.info("Fetched %d matches", len(matches))
    matches.sort(key=lambda x: x.kickoff, reverse=True)

    nairobi = pytz.timezone('Africa/Nairobi')
    completed_matches = [
        m for m in matches
        if m.kickoff.replace(tzinfo=nairobi) < current_time
        and m.status
        and 'mins' not in m.status.lower()
    ]
    live_matches = [
        m for m in matches
        if m.status and 'mins' in m.status.lower()
    ]
    upcoming_matches = [
        m for m in matches
        if m.kickoff.replace(tzinfo=nairobi) > current_time
    ]

    return render_template(
        'index.html',
        matches=matches,
        live_matches=live_matches,
        completed_matches=completed_matches,
        upcoming_matches=upcoming_matches,
        today=today,
        tomorrow=tomorrow,
        completed_limit=completed_limit,
        upcoming_limit=upcoming_limit,
        page='home'
    )


@app.route('/investment', methods=['GET'])
def investment():
    return render_template('investment.html', page='investment')


@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        email = request.form.get('email', '').strip()
        password = request.form.get('password', '')

        if not email or not password:
            flash('Please fill in all fields.', 'error')
            return render_template('login.html', page='login')

        # TODO: authenticate user
        # user = helper.get_user_by_email(email)
        # if user and user.check_password(password):
        #     login_user(user)
        #     return redirect(url_for('index'))

        flash('Invalid email or password.', 'error')

    return render_template('login.html', page='login')


@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        first_name = request.form.get('first_name', '').strip()
        last_name = request.form.get('last_name', '').strip()
        email = request.form.get('email', '').strip()
        phone = request.form.get('phone', '').strip()
        password = request.form.get('password', '')
        confirm_password = request.form.get('confirm_password', '')
        referral = request.form.get('referral', '').strip()

        # Basic server-side validation
        if not all([first_name, last_name, email, phone, password]):
            flash('Please fill in all required fields.', 'error')
            return render_template('register.html', page='register')

        if password != confirm_password:
            flash('Passwords do not match.', 'error')
            return render_template('register.html', page='register')

        if len(password) < 8:
            flash('Password must be at least 8 characters.', 'error')
            return render_template('register.html', page='register')

        # TODO: create user
        # user = helper.create_user(first_name, last_name, email, f'+254{phone}', password, referral)
        # if user:
        #     flash('Account created! Please log in.', 'success')
        #     return redirect(url_for('login'))
        # else:
        #     flash('An account with that email already exists.', 'error')

        flash('Account created! Please log in.', 'success')
        return redirect(url_for('login'))

    return render_template('register.html', page='register')


@app.route('/forgot-password', methods=['GET', 'POST'])
def forgot_password():
    if request.method == 'POST':
        email = request.form.get('email', '').strip()
        if not email:
            flash('Please enter your email address.', 'error')
        else:
            # TODO: send reset email
            flash('If that email exists, a reset link has been sent.', 'success')
            return redirect(url_for('login'))

    return render_template('forgot-password.html', page='forgot-password')

@app.route('/account', methods=['GET'])
def account():
    return render_template('account.html', page='account')

@app.route('/logout', methods=['GET'])
def logout():
    logout_user()
    return redirect(url_for('index'))

if __name__ == '__main__':
    debug_mode = os.getenv('IS_DEBUG', 'False') in ['True', '1', 't']
    app.run(debug=debug_mode)