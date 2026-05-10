from datetime import datetime, timedelta
import hashlib
import secrets
import re
from typing import Optional, Dict
import logging

from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from utils.db import Db

logger = logging.getLogger(__name__)

class AuthHelper:
    def __init__(self):
        self.db = Db()
    
    # ============= PASSWORD HASHING =============
    @staticmethod
    def hash_password(password: str) -> str:
        """Hash a password using SHA256 with salt"""
        salt = secrets.token_hex(16)
        hash_obj = hashlib.sha256((password + salt).encode())
        return f"{salt}${hash_obj.hexdigest()}"
    
    @staticmethod
    def verify_password(password: str, hashed_password: str) -> bool:
        """Verify a password against its hash"""
        if not hashed_password or '$' not in hashed_password:
            return False
        salt, stored_hash = hashed_password.split('$')
        hash_obj = hashlib.sha256((password + salt).encode())
        return hash_obj.hexdigest() == stored_hash
    
    @staticmethod
    def validate_phone_number(phone: str) -> bool:
        """Validate phone number format (Kenyan format)"""
        # Remove any non-digit characters
        phone_clean = re.sub(r'\D', '', phone)
        # Check if it's a valid Kenyan number (10 digits starting with 0, or 12 digits with 254)
        pattern = r'^(?:254|\+254|0)?(7\d{8}|1\d{8})$'
        return bool(re.match(pattern, phone_clean))
    
    @staticmethod
    def format_phone_number(phone: str) -> str:
        """Format phone number to international format (254XXXXXXXXX)"""
        phone_clean = re.sub(r'\D', '', phone)
        if phone_clean.startswith('0'):
            phone_clean = '254' + phone_clean[1:]
        elif phone_clean.startswith('+254'):
            phone_clean = phone_clean[1:]
        elif not phone_clean.startswith('254'):
            phone_clean = '254' + phone_clean
        return phone_clean
    
    def generate_unique_referral_code(self) -> str:
        """Generate a unique referral code for a user"""
        import random
        import string
        
        while True:
            # Generate 6-character alphanumeric code
            code = ''.join(random.choices(string.ascii_uppercase + string.digits, k=6))
            # Check if code exists
            existing = self.db.fetch_one(
                "SELECT id FROM users WHERE referral_code = %s",
                (code,)
            )
            if not existing:
                return code
            
    # ============= USER REGISTRATION =============
    def create_user(self, phone: str, password: str, referral_code: Optional[str] = None) -> Optional[Dict]:
        """
        Create a new user account
        Returns user dict if successful, None if failed
        """
    
        # Format and validate phone number
        formatted_phone = self.format_phone_number(phone)
        if not self.validate_phone_number(formatted_phone):
            logger.error("Invalid phone number: %s", phone)
            return None
        
        # Check if user already exists
        existing_user = self.get_user_by_phone(formatted_phone)
        if existing_user:
            logger.warning("User already exists: %s", formatted_phone)
            return None
        
        # Hash password
        hashed_password = self.hash_password(password)
        
        # Insert into database
        query = text("""
            INSERT INTO users(phone, password, referral_code)
            VALUES(:phone, :password_hash, :referral_code)
        """)

        try:
            with self.db.engine.begin() as conn:
                conn.execute(query, {
                    'phone': formatted_phone,
                    'password_hash': hashed_password,
                    'referral_code': self.generate_unique_referral_code()
                })
                logger.info("User created successfully: %s", formatted_phone)
                return self.get_user_by_phone(formatted_phone)
        except SQLAlchemyError as e:
            logger.error("Database error creating user: %s", e)
            return None
  
    # ============= USER AUTHENTICATION =============
    def authenticate_user(self, phone: str, password: str) -> Optional[Dict]:
        """
        Authenticate a user with phone and password
        Returns user dict if successful, None if failed
        """
        try:
            formatted_phone = self.format_phone_number(phone)
            user = self.get_user_by_phone(formatted_phone)
            
            if not user:
                logger.warning("Login failed - user not found: %s", formatted_phone)
                return None
            
            # Verify password
            print(user)
            if not self.verify_password(password, user[1]):
                logger.warning("Login failed - invalid password for: %s", formatted_phone)
                return None
                        
            logger.info("User authenticated successfully: %s", formatted_phone)
            return user
            
        except Exception as e:
            logger.error("Error authenticating user: %s", e)
            return None
        
    def get_user_by_phone(self, phone: str) -> Optional[Dict]:
        """Get user by phone number"""
        query = text("""
            SELECT * FROM users
            WHERE phone = :phone
        """)

        try:
            with self.db.engine.connect() as conn:
                result = conn.execute(query, {'phone': phone})
                return result.fetchone()
        except SQLAlchemyError as e:
            logger.error("Error getting user by phone: %s", e)
            return None
        
    
    @staticmethod
    def validate_password_strength(password: str) -> bool:
        """Validate password strength"""
        if len(password) < 8:
            return False
        if not re.search(r'[A-Z]', password):
            return False
        if not re.search(r'[a-z]', password):
            return False
        if not re.search(r'\d', password):
            return False
        # Optional: Check for special characters
        if not re.search(r'[!@#$%^&*(),.?":{}|<>]', password):
            return False
        return True