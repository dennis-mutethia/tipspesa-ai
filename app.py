from datetime import datetime, timedelta
import logging
import os
import time
import uuid
from zoneinfo import ZoneInfo
from dotenv import load_dotenv

from flask import Flask, jsonify, make_response, render_template, request, redirect, url_for, flash
from flask_login import LoginManager, current_user, login_user, login_required, logout_user
from flask_jwt_extended import JWTManager, create_access_token, create_refresh_token, get_jwt, get_jwt_identity, set_access_cookies, set_refresh_cookies


# Add these imports
from utils.auth_helper import AuthHelper 

from utils.db import Db
from utils.helper import Helper
from utils.pesapal import Pesapal
from utils.paynecta import initialize_payment, query_payment_status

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
auth_helper = AuthHelper()


# Jinja2 globals
app.jinja_env.globals.update(min=min, max=max)


# Load environment variables from .env file
load_dotenv()
# JWT Configuration
app.config['SECRET_KEY'] = os.getenv('SECRET_KEY')
app.config['JWT_SECRET_KEY'] = os.getenv('JWT_SECRET_KEY', os.getenv('SECRET_KEY'))
app.config['JWT_TOKEN_LOCATION'] = ['cookies']
app.config['JWT_COOKIE_SECURE'] = True          # HTTPS only (Vercel uses HTTPS)
app.config['JWT_COOKIE_HTTPONLY'] = True         # No JS access to cookie
app.config['JWT_COOKIE_SAMESITE'] = 'Lax'
app.config['JWT_COOKIE_CSRF_PROTECT'] = True     # CSRF protection for cookie-based JWT
app.config['JWT_ACCESS_TOKEN_EXPIRES'] = timedelta(minutes=30)
app.config['JWT_REFRESH_TOKEN_EXPIRES'] = timedelta(days=7)

jwt = JWTManager(app)
login_manager = LoginManager()
login_manager.init_app(app)
login_manager.login_view = 'login'

db = Db()

NAIROBI_TZ = ZoneInfo("Africa/Nairobi")

def _redirect_with_jwt(user, endpoint):
    access_token  = create_access_token(identity=str(user.id))
    refresh_token = create_refresh_token(identity=str(user.id))
    response = make_response(redirect(url_for(endpoint)))
    set_access_cookies(response, access_token)
    set_refresh_cookies(response, refresh_token)
    return response
    
@app.after_request
def refresh_token_if_expiring_soon(response):
    try:
        jwt_data = get_jwt()
        exp_timestamp = jwt_data.get("exp")
        if not exp_timestamp:
            return response

        now = datetime.now(NAIROBI_TZ)
        expire_time = datetime.fromtimestamp(exp_timestamp, NAIROBI_TZ)
        time_remaining = expire_time - now

        if time_remaining < timedelta(minutes=10):
            identity = get_jwt_identity()
            new_token = create_access_token(identity=identity)
            set_access_cookies(response, new_token)

    except (RuntimeError, KeyError):
        pass

    return response


# Callback to reload the user object
@login_manager.user_loader
def load_user(user_id):
    return db.get_user_by_id(user_id)


def get_matches():
    current_time = datetime.now(NAIROBI_TZ)
    
    matches = helper.fetch_matches(
        day='-1',
        comparator='>=',
        status="",
        limit=1000,
    )
    logger.info("Fetched %d matches", len(matches))
    matches.sort(key=lambda x: x.kickoff, reverse=True)
    
    live_matches = [
        m for m in matches
        if m.status and 'mins' in m.status.lower()
    ]
    
    upcoming_matches = [
        m for m in matches
        if m.kickoff.replace(tzinfo=NAIROBI_TZ) > current_time
    ]
    upcoming_matches.sort(key=lambda x: x.kickoff, reverse=False)
    
    completed_matches = [
        m for m in matches
        if m.kickoff.replace(tzinfo=NAIROBI_TZ) < current_time
        and m.status
        and 'mins' not in m.status.lower()
    ]
    
    return live_matches, upcoming_matches, completed_matches


@app.route('/api/matches', methods=['GET'])
def matches():    
    live_matches, upcoming_matches, completed_matches = get_matches()  # use your actual class name
    
    return jsonify({
        'live_matches': [m.to_dict() for m in live_matches],
        'upcoming_matches': [m.to_dict() for m in upcoming_matches],
        'completed_matches': [m.to_dict() for m in completed_matches]
    })
    
    
@app.route("/api/bets", methods=["GET"])
@login_required
def api_bets():
    day    = request.args.get("day", "0")
    status = request.args.get("status", "")

    rows = db.fetch_bets(current_user.id, int(day), status)

    bets = []
    for row in rows:
        bet = dict(row._mapping)
        if bet.get("created_at"):
            bet["created_at"] = bet["created_at"].replace(tzinfo=NAIROBI_TZ).isoformat()
        bets.append(bet)

    return jsonify(bets)

@app.route("/api/betslip/<code>", methods=['GET'])
@login_required
def api_betslip(code):

    rows = db.fetch_betslip(code)

    matches = []
    for row in rows:
        match = dict(row._mapping)
        if match.get("kickoff"):
            match["kickoff"] = match["kickoff"].replace(tzinfo=NAIROBI_TZ).isoformat()
        matches.append(match)

    return jsonify(matches)


@app.route("/api/transactions/summary", methods=['GET'])
@login_required
def api_summary():
    summary = db.fetch_user_summary(current_user.id)
    
    summary_dict = dict(summary._mapping) if summary else {}
    return jsonify(summary_dict)
    

@app.route("/api/transactions/<type>", methods=['GET'])
@login_required
def api_transactions(type):
    limit = request.args.get("limit", "5")
    
    rows = db.fetch_transactions(current_user.id, type=type[:-1], limit=int(limit))

    transactions = []
    for row in rows:
        transaction = dict(row._mapping)
        if transaction.get("created_at"):
            transaction["status"] = transaction["status"].upper()
            transaction["created_at"] = transaction["created_at"].replace(tzinfo=NAIROBI_TZ).isoformat()
        transactions.append(transaction)

    return jsonify(transactions)

    
@app.route('/', methods=['GET'])
def index():    
    return render_template('index.html')


@app.route('/investment', methods=['GET'])
def investment():
    return render_template('investment.html')


@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        phone = request.form.get('phone', '').strip()
        password = request.form.get('password', '')

        if not phone or not password:
            flash('Please fill in all fields.', 'error')
            return render_template('login.html')

        # Authenticate user using helper
        user = db.authenticate_user(phone, password)
        
        if user:
            login_user(user)
            
            # Redirect to next page or bets
            next_page = request.args.get('next')
            if next_page:
                return _redirect_with_jwt(user, next_page)
            return _redirect_with_jwt(user, 'account')
        else:
            flash('Invalid phone number or password.', 'error')

    return render_template('login.html')

@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        phone = request.form.get('phone', '').strip()
        password = request.form.get('password', '')
        confirm_password = request.form.get('confirm_password', '')
        referral = request.form.get('referral', '').strip()

        # Basic server-side validation
        if not all([phone, password]):
            flash('Please fill in all required fields.', 'error')
            return render_template('register.html')

        if password != confirm_password:
            flash('Passwords do not match.', 'error')
            return render_template('register.html')

        if not auth_helper.validate_password_strength(password):
            flash('Password must be at least 8 characters with uppercase, lowercase, numbers and special characters.', 'error')
            return render_template('register.html')

        # Create user using helper
        if db.create_user(phone, password):
            user = db.authenticate_user(phone, password)
        
            if user:
                if referral:
                    db.add_referral(user.id, referral)
                    
                login_user(user)
                
                # Redirect to next page or index
                next_page = request.args.get('next')
                if next_page:
                    return _redirect_with_jwt(user, next_page)
                return _redirect_with_jwt(user, 'account')
        
        else:
            flash('An account with that phone number already exists or invalid phone number.', 'error')

    return render_template('register.html')

@app.route('/forgot-password', methods=['GET', 'POST'])
def forgot_password():
    if request.method == 'POST':
        phone = request.form.get('phone', '').strip()
        
        if not phone:
            flash('Please enter your phone number.', 'error')
        else:
            # Generate reset token
            token = auth_helper.generate_password_reset_token(phone)
            
            if token:
                # Here you would send the reset link via WhatsApp/SMS
                # For now, we'll just show the token (in production, send via WhatsApp)
                reset_link = url_for('reset_password', token=token, _external=True)
                logger.info(f"Reset link for {phone}: {reset_link}")
                
                # TODO: Send reset link via WhatsApp using your WhatsApp API
                # send_whatsapp_message(phone, f"Reset your password: {reset_link}")
                
                flash('Password reset link has been sent to your phone number.', 'success')
                return redirect(url_for('login'))
            else:
                # Don't reveal if user exists or not for security
                flash('If that phone number exists, a reset link has been sent.', 'success')
                return redirect(url_for('login'))
    
    return render_template('forgot-password.html')

@app.route('/reset-password/<token>', methods=['GET', 'POST'])
def reset_password(token):
    """Handle password reset with token"""
    if request.method == 'POST':
        new_password = request.form.get('password', '')
        confirm_password = request.form.get('confirm_password', '')
        
        if not new_password or not confirm_password:
            flash('Please fill in all fields.', 'error')
            return render_template('reset-password.html', token=token)
        
        if new_password != confirm_password:
            flash('Passwords do not match.', 'error')
            return render_template('reset-password.html', token=token)
        
        if not auth_helper.validate_password_strength(new_password):
            flash('Password must be at least 8 characters with uppercase, lowercase, and numbers.', 'error')
            return render_template('reset-password.html', token=token)
        
        # Reset password
        if auth_helper.reset_password(token, new_password):
            flash('Password reset successfully! Please log in with your new password.', 'success')
            return redirect(url_for('login'))
        else:
            flash('Invalid or expired reset link. Please request a new one.', 'error')
            return redirect(url_for('forgot_password'))
    
    # Verify token is valid before showing form
    user = auth_helper.verify_reset_token(token)
    if not user:
        flash('Invalid or expired reset link. Please request a new one.', 'error')
        return redirect(url_for('forgot_password'))
    
    return render_template('reset-password.html', token=token)


@app.route('/bets', methods=['GET'])
@login_required
def bets():
    return render_template('bets.html')


@app.route('/account', methods=['GET', 'POST'])
@login_required
def account():   
    return render_template('account.html')


@app.route("/api/deposit", methods=['POST'])
@login_required
def deposit():
    data = request.get_json()

    if not data:
        return jsonify({"error": "No JSON body provided"}), 400
    
    amount = int(data.get('amount'))
    phone = data.get('phone')

    if amount is None:
        return jsonify({"error": "Missing 'amount' or 'phone'"}), 422
    
    response = Pesapal().submit_order_request(phone='254', amount=amount)
    order_tracking_id = response.get('order_tracking_id')
    
    db.add_transaction(
        ref_id=order_tracking_id,
        user_id=current_user.id, 
        amount=amount, 
        type='deposit'
    )    
    
    Pesapal().trigger_stk_push(order_tracking_id, phone)
    
    while True:
        time.sleep(5)    
        tx = Pesapal().get_transaction_status(order_tracking_id=order_tracking_id)
        print(tx)
        status = tx.get('payment_status_description').lower()
        failure_reason = tx.get('error').get('code').replace('_', ' ').capitalize()
        
        if status in ["pending", "processing"]:
            continue
        else:     
            confirmation_code = tx.get('confirmation_code')
            phone = tx.get('payment_account')   
            db.update_transaction(
                ref_id=order_tracking_id,
                status=status, 
                phone=phone,
                confirmation_code=confirmation_code
            )  
            break

    return jsonify({
        "status": status,
        "order_tracking_id": order_tracking_id,
        "failure_reason": failure_reason if status != "completed" else None 
    }), 201

# @app.route("/api/paynecta-callback", methods=['POST'])
# def paynecta_callback():
#     event = request.get_json()
#     transaction = event.get("data").get("transaction")
#     ref_id = transaction.get("reference")
#     status = transaction.get("status")
#     phone = transaction.get("mobile_number")
#     confirmation_code = event.get("data").get("MpesaReceiptNumber")
#     db.update_transaction(
#         ref_id=ref_id,
#         status=status, 
#         phone=phone,
#         confirmation_code=confirmation_code
#     )       

#     return jsonify({
#         "status": "success"
#     }), 200

# @app.route("/api/deposit", methods=['POST'])
# @login_required
# def deposit():
#     data = request.get_json()

#     if not data:
#         return jsonify({"error": "No JSON body provided"}), 400
    
#     phone = int(data.get('phone'))
#     amount = int(data.get('amount'))

#     if phone is None or amount is None:
#         return jsonify({"error": "Missing 'amount' or 'phone'"}), 422
    
#     response = initialize_payment(phone=phone, amount=amount)   
    
#     if not response.get("success"):
#         return jsonify({
#             "status": "failed",
#             "failure_reason": response.get("errors").get("mobile_number")
#         }), 201
     
#     transaction_reference = response.get("data").get("transaction_reference")
    
#     db.add_transaction(
#         ref_id=transaction_reference,
#         user_id=current_user.id, 
#         amount=amount, 
#         type='deposit'
#     )   
    
#     while True:
#         time.sleep(5)    
#         response = query_payment_status(transaction_reference)
#         status = response.get("status")
#         if status in ["pending", "processing"]:
#             continue
#         else:        
#             mpesa_transaction_id = response.get("data").get("mpesa_transaction_id")
            
#             db.update_transaction(
#                 ref_id=transaction_reference,
#                 status=status, 
#                 phone=phone,
#                 confirmation_code=mpesa_transaction_id
#             )    
            
#             break

#     return jsonify({
#         "status": status,
#         "transaction_reference": transaction_reference,
#         "failure_reason": response.get("data").get("failure_reason") if status != "completed" else None 
#     }), 201
        

@app.route("/api/withdraw", methods=['POST'])
@login_required
def withdraw():
    data = request.get_json()

    if not data:
        return jsonify({"error": "No JSON body provided"}), 400
    
    amount = int(data.get('amount'))

    if amount is None:
        return jsonify({"error": "Missing 'amount'"}), 422
    
    if amount < 50:
        return jsonify({"error": "Withdraw Amount should be more than Ksh. 50"}), 422
    
    summary = db.fetch_user_summary(current_user.id)
    balance = summary[4]
    if balance < amount:
        return jsonify({"error": "Balance too Low"}), 422
    
    profile = db.get_profile_by_user_id(current_user.id)
    transaction_reference = str(uuid.uuid4())
          
    db.add_transaction(
        ref_id=transaction_reference,
        user_id=current_user.id, 
        amount=amount, 
        type='withdrawal'
    )   
        
    helper   = Helper(phone=profile[0], password=profile[1], profile_id=profile[2], token=profile[3], user_id=current_user.id)
    response = helper.betika.withdraw(amount)
    confirmation_code = str(uuid.uuid4())
    
    if response.get('success'):
        message = response.get('success').get('message')  
        db.update_transaction(
            ref_id=transaction_reference,
            status='completed', 
            phone=current_user.phone,
            confirmation_code=confirmation_code
        )    
    else:
        message = 'Request could not be processed. Try again later'
    
    return jsonify({
        "success": True,
        "message": message
    }), 201
    
        
@app.route("/payment/<order_tracking_id>", methods=['GET'])
@login_required
def payment(order_tracking_id):
    return render_template('pesapal.html', order_tracking_id=order_tracking_id)

@app.route('/pesapal-ipn', methods=['POST'])
def pesapal_ipn():        
    data = request.get_json()
    order_tracking_id = data.get('OrderTrackingId')
    if order_tracking_id:
        tx = Pesapal().get_transaction_status(order_tracking_id=order_tracking_id)
        status = tx.get('payment_status_description').lower()
        confirmation_code = tx.get('confirmation_code')
        phone = tx.get('payment_account')
        db.update_transaction(
            ref_id=order_tracking_id,
            status=status, 
            phone=phone,
            confirmation_code=confirmation_code
        )    
    
    return jsonify({
        "success": True,
        "message": "received"
    }), 200       

@app.route('/logout', methods=['GET'])
@login_required
def logout():
    logout_user()
    return redirect(url_for('index'))


if __name__ == '__main__':
    debug_mode = os.getenv('IS_DEBUG', 'False') in ['True', '1', 't']
    app.run(debug=debug_mode, port=8000)