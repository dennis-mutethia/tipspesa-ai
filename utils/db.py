import hashlib
import logging
import os
import re
import secrets
from typing import List, Dict, Any, Set, Optional
from datetime import datetime
from types import SimpleNamespace
import psycopg2
from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine
from sqlalchemy.exc import SQLAlchemyError
from dotenv import load_dotenv

from utils.entities import User

load_dotenv()

logger = logging.getLogger(__name__)


class Db:
    def __init__(self):
        load_dotenv()
        self.engine: Engine = create_engine(
            os.getenv("DATABASE_URL"),
            pool_pre_ping=True,
            pool_size=5,
            max_overflow=10,
            echo=False  # Set to True for SQL logging during debug
        )

    def _get_connection(self):
        return self.engine.connect()

    def insert_matches(self, matches: List[Dict[str, Any]]) -> None:
        query = text("""
            INSERT INTO matches(
                match_id, kickoff, home_team, away_team, league, prediction, odd,
                overall_prob, parent_match_id, sub_type_id, bet_pick, special_bet_value, outcome_id
            )
            VALUES(
                :match_id, :kickoff, :home_team, :away_team, :league, :prediction, :odd,
                :overall_prob, :parent_match_id, :sub_type_id, :bet_pick, :special_bet_value, :outcome_id
            )
            ON CONFLICT (match_id) DO UPDATE SET
                prediction = EXCLUDED.prediction,
                odd = EXCLUDED.odd,
                overall_prob = EXCLUDED.overall_prob,
                parent_match_id = EXCLUDED.parent_match_id,
                sub_type_id = EXCLUDED.sub_type_id,
                special_bet_value = EXCLUDED.special_bet_value,
                bet_pick = EXCLUDED.bet_pick,
                outcome_id = EXCLUDED.outcome_id
        """)

        values = [
            {
                'match_id': str(m['match_id']), #str(uuid.uuid5(uuid.NAMESPACE_DNS, f"{m['match_id']}{m['prediction']}")),
                'kickoff': m['start_time'],
                'home_team': m['home_team'].replace("'", "''"),
                'away_team': m['away_team'].replace("'", "''"),
                'league': f'{m['category'].replace("'", "''")} - {m['competition_name'].replace("'", "''")}',
                'prediction': m['prediction'],
                'odd': m['odd'],
                'overall_prob': m['overall_prob'],
                'parent_match_id': m['parent_match_id'],
                'sub_type_id': m['sub_type_id'],
                'bet_pick': m['bet_pick'],
                'special_bet_value': m['special_bet_value'],
                'outcome_id': m['outcome_id']
            }
            for m in matches
        ]

        try:
            with self.engine.begin() as conn:  # Auto-commit + rollback on error
                conn.execute(query, values)
        except SQLAlchemyError as e:
            logger.error("Error inserting matches: %s", e)

    def fetch_matches(self, day: str, comparator: str, status: str, limit: int = 16) -> List[tuple]:
        query = text(f"""
            WITH m AS (
                SELECT * FROM matches
                WHERE kickoff::date {comparator} CURRENT_DATE{day} {status}
                ORDER BY odd DESC, overall_prob DESC
                LIMIT :limit
            )
            SELECT * FROM m
            ORDER BY kickoff, overall_prob, odd, match_id
        """)
        
        try:
            with self.engine.connect() as conn:
                result = conn.execute(query, {'limit': limit})
                return result.fetchall()
        except SQLAlchemyError as e:
            logger.error("Error fetching matches: %s", e)
            return []

    from types import SimpleNamespace

    def fetch_unplaced_matches(self, user_id: str) -> list[SimpleNamespace]:
        query = text("""
            WITH m AS (
                SELECT 
                    match_id,
                    kickoff,
                    home_team,
                    away_team,
                    odd,
                    parent_match_id,
                    sub_type_id,
                    bet_pick,
                    special_bet_value,
                    outcome_id,
                    overall_prob,
                    league
                FROM matches
                WHERE kickoff > CURRENT_TIMESTAMP
            ),
            placed AS (
                SELECT parent_match_id
                FROM betslips bs
                JOIN bets b ON b.code=bs.code
                WHERE b.user_id = :user_id
            )
            SELECT m.*
            FROM m
            WHERE m.parent_match_id NOT IN (
                SELECT parent_match_id FROM placed 
                WHERE parent_match_id IS NOT NULL
            )
            ORDER BY kickoff
        """)

        try:
            with self.engine.connect() as conn:
                result = conn.execute(query, {'user_id': user_id})
                matches = [
                    SimpleNamespace(
                        match_id          = row[0],
                        kickoff           = row[1],
                        start_time        = row[1],   # alias — same field
                        home_team         = row[2],
                        away_team         = row[3],
                        odd               = float(row[4]),
                        parent_match_id   = row[5],
                        sub_type_id       = row[6],
                        bet_pick          = row[7],
                        special_bet_value = row[8],
                        outcome_id        = row[9],
                        overall_prob      = int(row[10]),
                        league            = row[11] or "",
                    )
                    for row in result
                ]

                logger.info(
                    "Fetched %d unplaced matches for user %s",
                    len(matches), user_id
                )
                return matches

        except SQLAlchemyError as e:
            logger.error("Error fetching unplaced matches for %s: %s", user_id, e)
            return []
    
    
    def fetch_predicted_match_ids(self) -> Set[str]:
        query = text("""
            SELECT parent_match_id
            FROM source_model
        """)

        try:
            with self.engine.connect() as conn:
                result = conn.execute(query)
                return {row[0] for row in result if row[0] is not None}
        except SQLAlchemyError as e:
            logger.error("Error fetching predicted match IDs: %s", e)
            return set()

    def fetch_last_prediction(self) -> None:
        query = text("""
            SELECT MAX(kickoff)
            FROM source_model
            WHERE kickoff > CURRENT_TIMESTAMP
        """)

        try:
            with self.engine.connect() as conn:
                result = conn.execute(query).fetchone()
                return result[0] if result else None
        except SQLAlchemyError as e:
            logger.error("Error fetching last prediction: %s", e)
            return None
        
    def add_bet(self, code: str, ticket_id: str, profile_id: str, user_id: int) -> None:
        query = text("""
            INSERT INTO bets(ticket_id, code, profile_id, user_id)
            VALUES(:ticket_id, :code, :profile_id, :user_id)
        """)

        try:
            with self.engine.begin() as conn:
                conn.execute(query, {
                    'ticket_id': ticket_id,
                    'code': code,
                    'profile_id': profile_id,
                    'user_id': user_id
                })
        except SQLAlchemyError as e:
            logger.error("Error adding bet: %s", e)
    
    def update_bets(self, profile_id: str, bets: List[Dict[str, Any]]) -> None:
        query = text("""
            INSERT INTO bets(ticket_id, code, stake, odds, possible_win, profile_id, status, created_at)
            VALUES(:ticket_id, :code, :stake, :odds, :possible_win, :profile_id, :status, :created_at)
            ON CONFLICT(ticket_id) DO UPDATE SET
                code         = EXCLUDED.code,
                stake        = EXCLUDED.stake,
                odds         = EXCLUDED.odds,
                possible_win = EXCLUDED.possible_win,
                status       = EXCLUDED.status,
                created_at   = EXCLUDED.created_at
        """)

        values = [
            {
                'ticket_id': bet.get('bet_message').split("#")[0],
                'code': bet.get('short_bet_id'),
                'profile_id': profile_id,
                'stake': bet.get('bet_amount'),
                'odds': bet.get('total_odd'),
                'possible_win': bet.get('possible_win'),         
                'status': bet.get('betStatus', {}).get('text'),
                'created_at': bet.get('created')
            }
            for bet in bets
        ]

        try:
            with self.engine.begin() as conn:
                conn.execute(query, values)
        except SQLAlchemyError as e:
            logger.error("Error adding bet slips: %s", e)
            
    def add_bet_slip(self, profile_id: str, slips: List[Dict[str, Any]], code: str) -> None:
        query = text("""
            INSERT INTO betslips(code, profile_id, parent_match_id)
            VALUES(:code, :profile_id, :parent_match_id)
        """)

        values = [
            {
                'code': code,
                'profile_id': profile_id,
                'parent_match_id': slip['parent_match_id']
            }
            for slip in slips
        ]

        try:
            with self.engine.begin() as conn:
                conn.execute(query, values)
        except SQLAlchemyError as e:
            logger.error("Error adding bet slips: %s", e)


    def fetch_profile_summary(self, profile_id: str, user_id: int, day: int) -> None:
        query = text("""
            WITH summary AS(
                SELECT 
                    stake,
                    CASE
                        WHEN status='Won' THEN possible_win ELSE 0    
                    END AS won,
                    CASE
                        WHEN status='Open' THEN stake ELSE 0    
                    END AS open
                FROM bets
                WHERE profile_id = :profile_id
                    AND user_id = :user_id
                  AND created_at::date >= CURRENT_DATE - INTERVAL ':day day'
            )
            SELECT 
            SUM(stake) AS total_stake,
            SUM(won) AS total_won,
            SUM(open) AS total_open
            FROM summary
        """)
        
        try:
            with self.engine.connect() as conn:
                return conn.execute(query, {
                    'profile_id': profile_id,
                    'user_id': user_id,
                    'day': day
                }).fetchone()
        except SQLAlchemyError as e:
            logger.error("Error fetching profile summary: %s", e)
            return None
        
    
    def fetch_user_summary(self, user_id: int) -> None:
        query = text("""
           WITH transactions_summary AS (
                SELECT
                    COALESCE(SUM(CASE WHEN type = 'deposit'    THEN amount ELSE 0 END), 0) AS total_deposits,
                    COALESCE(SUM(CASE WHEN type = 'withdrawal' THEN amount ELSE 0 END), 0) AS total_withdrawals,
                    COUNT(CASE WHEN type = 'deposit'    THEN 1 END) AS deposits_count,
                    COUNT(CASE WHEN type = 'withdrawal' THEN 1 END) AS withdrawals_count
                FROM transactions
                WHERE user_id = :user_id
                    AND status = 'completed'
            ),
            bets_summary AS (
                SELECT
                    COALESCE(SUM(stake), 0) AS total_stake,
                    COALESCE(SUM(CASE WHEN status = 'Won' THEN possible_win ELSE 0 END), 0) AS total_won
                FROM bets
                WHERE user_id = :user_id
            ),
            referrals_summary AS (
                SELECT 
                    COUNT(*) AS referrals_count,
                    COALESCE(SUM(bonus), 0) AS referrals_bonus
                FROM referrals
                WHERE user_id = :user_id
            )

            SELECT
                t.total_deposits,
                t.deposits_count,     
                t.total_withdrawals,
                t.withdrawals_count,  
                t.total_deposits + b.total_won + r.referrals_bonus - t.total_withdrawals - b.total_stake AS balance,
                b.total_stake,
                b.total_won,
                b.total_won - b.total_stake AS net_profit,                
                r.referrals_count,
                r.referrals_bonus
            FROM transactions_summary t
            CROSS JOIN bets_summary b
            CROSS JOIN referrals_summary r
        """)
        
        try:
            with self.engine.connect() as conn:
                return conn.execute(query, {
                    'user_id': user_id
                }).fetchone()
        except SQLAlchemyError as e:
            logger.error("Error fetching profile summary: %s", e)
            return None
       
       
    def fetch_bets(self, user_id, day: int, status: str) -> None:    
        comparator = ">=" if day > 1 else "="        
        query = text(f"""
            SELECT * FROM bets 
            WHERE user_id = :user_id 
            AND created_at::date {comparator} CURRENT_DATE - INTERVAL ':day day'
            AND status LIKE (:status)
            ORDER BY created_at DESC
        """)        
        
        try:
            with self.engine.connect() as conn:
                return conn.execute(query, {
                    'user_id': user_id,
                    'day': day,
                    'status': f'%{status}%'
                }).fetchall()
        except SQLAlchemyError as e:
            logger.error("Error fetching bets: %s", e)
            return []
        
        
    def fetch_transactions(self, user_id, type: str, limit: int=5) -> None:            
        query = text("""
            SELECT * FROM transactions 
            WHERE user_id = :user_id 
            AND type = :type
            AND status='completed'
            ORDER BY created_at DESC
            LIMIT :limit
        """)        
        
        try:
            with self.engine.connect() as conn:
                return conn.execute(query, {
                    'user_id': user_id,
                    'type': type,
                    'limit': limit
                }).fetchall()
        except SQLAlchemyError as e:
            logger.error("Error fetching transactions: %s", e)
            return []
    
    
    def add_transaction(self, ref_id: str, user_id: int, amount: int, type: str) -> None:  
        query = text("""
            INSERT INTO transactions(ref_id, user_id, amount, type)
            VALUES(:ref_id, :user_id, :amount, :type)
        """)

        try:
            with self.engine.begin() as conn:
                conn.execute(query, {
                    'ref_id': ref_id,
                    'user_id': user_id,
                    'amount': amount,
                    'type': type
                })
        except SQLAlchemyError as e:
            logger.error("Error adding transaction: %s", e)
            
            
    def update_transaction(self, ref_id: str, status: str, phone:str, confirmation_code: str) -> None:  
        query = text("""
            UPDATE transactions SET 
                status=:status, 
                phone=:phone,
                confirmation_code=:confirmation_code
            WHERE ref_id=:ref_id
        """)

        try:
            with self.engine.begin() as conn:
                conn.execute(query, {
                    'status': status,
                    'phone': phone,
                    'confirmation_code': confirmation_code,
                    'ref_id': ref_id
                })
        except SQLAlchemyError as e:
            logger.error("Error updating transaction: %s", e)

        
    def fetch_missing_betslips(self, profile_id: str) -> None:                  
        query = text("""
            SELECT b.code
            FROM bets b
            LEFT JOIN betslips bs 
                ON bs.code = b.code 
                AND bs.profile_id = :profile_id
            WHERE b.profile_id = :profile_id
                AND bs.code IS NULL
        """)        
        
        try:
            with self.engine.connect() as conn:
                return conn.execute(query, {
                    'profile_id': profile_id
                }).fetchall()
        except SQLAlchemyError as e:
            logger.error("Error fetching betslip: %s", e)
            return []
        
        
    def fetch_betslip(self, code: str) -> None:            
        query = text("""
            SELECT matches.* 
            FROM bets 
            JOIN betslips ON bets.code = betslips.code
            JOIN matches ON betslips.parent_match_id = matches.parent_match_id
            WHERE bets.code = :code
            ORDER BY matches.kickoff
        """)        
        
        try:
            with self.engine.connect() as conn:
                return conn.execute(query, {
                    'code': code
                }).fetchall()
        except SQLAlchemyError as e:
            logger.error("Error fetching betslip: %s", e)
            return []
    
    
    def update_stake(self, profile_id: str, stake: float) -> None:
        query = text("""
            UPDATE profiles
            SET stake = :stake
            WHERE profile_id = :profile_id 
        """)

        try:
            with self.engine.begin() as conn:
                conn.execute(query, {
                    'stake': stake*1.5,
                    'profile_id': profile_id
                })
        except SQLAlchemyError as e:
            logger.error("Error updating stake: %s", e)

    def update_match_results(self, parent_match_id: str, home_results: int, away_results: int, status: str) -> None:
        query = text("""
            UPDATE matches
            SET home_results = :home_results,
                away_results = :away_results,
                status = :status
            WHERE parent_match_id = :parent_match_id
        """)

        try:
            with self.engine.begin() as conn:
                conn.execute(query, {
                    'home_results': home_results,
                    'away_results': away_results,
                    'status': status,
                    'parent_match_id': parent_match_id
                })
        except SQLAlchemyError as e:
            logger.error("Error updating match results: %s", e)
            
            
    def update_match_results_multigoals(self) -> None:
        query = text("""
            UPDATE matches
            SET status = 'WON'
            WHERE (
                bet_pick = '1-4'
                AND (home_results+away_results) > 0
                AND (home_results+away_results) < 5
            )
            OR (
                status = 'LOST' AND (
                    home_results IS NULL
                    OR away_results IS NULL
                )
            )
        """)

        try:
            with self.engine.begin() as conn:
                conn.execute(query)
        except SQLAlchemyError as e:
            logger.error("Error updating match results: %s", e)

    def get_active_profiles(self) -> List[tuple]:
        query = text("""
            SELECT p.phone, p.password, p.profile_id, p.token, u.id
            FROM profiles p
            LEFT JOIN users u ON u.is_active IS TRUE AND u.profile_id=p.profile_id
            WHERE p.is_active IS TRUE
        """)

        try:
            with self.engine.connect() as conn:
                result = conn.execute(query)
                return result.fetchall()
        except SQLAlchemyError as e:
            logger.error("Error fetching active profiles: %s", e)
            return []

    def get_profile_by_user_id(self, user_id) -> None:
        query = text("""
            SELECT p.phone, p.password, p.profile_id, token
            FROM profiles p
            JOIN users u ON u.profile_id=p.profile_id
            WHERE u.id=:user_id
        """)

        try:
            with self.engine.connect() as conn:
                result = conn.execute(query, {'user_id': user_id })
                return result.fetchone()
        except SQLAlchemyError as e:
            logger.error("Error fetching profile: %s", e)
            return []

    def update_token(self, phone: str, profile_id: str, token: str) -> None:
        query = text("""
            UPDATE profiles
            SET 
                profile_id = :profile_id,
                token = :token
            WHERE phone = :phone
        """)

        try:
            with self.engine.begin() as conn:
                conn.execute(query, {
                    'profile_id': profile_id,
                    'token': token,
                    'phone': phone
                })
        except SQLAlchemyError as e:
            logger.error("Error updating token for %s: %s", phone, e)
    
    def update_source_model(self, parent_match_id: str, model: str, kickoff: datetime) -> None:
        query = text("""
            INSERT INTO source_model(parent_match_id, model, kickoff)
            VALUES(:parent_match_id, :model, :kickoff)
            ON CONFLICT DO NOTHING
        """)

        try:
            with self.engine.begin() as conn:
                conn.execute(query, {
                    'parent_match_id': parent_match_id,
                    'model': model,
                    'kickoff': kickoff
                })
        except SQLAlchemyError as e:
            logger.error("Error updating source model: %s", e)

    def insert_jackpot_match(self, match: Dict[str, Any], model: str, event_id: str, event_name: str, provider: str) -> None:
        query = text("""
            INSERT INTO jackpot_matches(
                provider, start_time, event_id, event_name, parent_match_id,
                home_team, away_team, sub_type_id, bet_pick, outcome_id, overall_prob, model
            )
            VALUES(
                :provider, :start_time, :event_id, :event_name, :parent_match_id,
                :home_team, :away_team, :sub_type_id, :bet_pick, :outcome_id, :overall_prob, :model
            )
            ON CONFLICT (parent_match_id, model) DO UPDATE SET
                bet_pick = EXCLUDED.bet_pick,
                outcome_id = EXCLUDED.outcome_id,
                overall_prob = EXCLUDED.overall_prob
        """)

        params = {
            'provider': provider,
            'start_time': match['start_time'],
            'event_id': event_id,
            'event_name': event_name,
            'parent_match_id': match['parent_match_id'],
            'home_team': match['home_team'],
            'away_team': match['away_team'],
            'sub_type_id': match['sub_type_id'],
            'bet_pick': match['bet_pick'],
            'outcome_id': match['outcome_id'],
            'overall_prob': match['overall_prob'],
            'model': model
        }

        try:
            with self.engine.begin() as conn:
                conn.execute(query, params)
        except SQLAlchemyError as e:
            logger.error("Error inserting jackpot match: %s", e)

    def insert_event(self, event: Dict[str, Any]) -> None:
        query = text("""
            INSERT INTO events(
                id, start_time, home_team, away_team, bet_pick, odd, odd_change,
                tournament, category, sport
            )
            VALUES(
                :id, :start_time, :home_team, :away_team, :bet_pick, :odd, :odd_change,
                :tournament, :category, :sport
            )
            ON CONFLICT (id) DO UPDATE SET
                start_time = EXCLUDED.start_time,
                bet_pick = EXCLUDED.bet_pick,
                odd = EXCLUDED.odd,
                odd_change = EXCLUDED.odd_change
        """)

        try:
            with self.engine.begin() as conn:
                conn.execute(query, {
                    'id': event['id'],
                    'start_time': event['start_time'],
                    'home_team': event['home_team'],
                    'away_team': event['away_team'],
                    'bet_pick': event['bet_pick'],
                    'odd': event['odd'],
                    'odd_change': event['odd_change'],
                    'tournament': event['tournament'],
                    'category': event['category'],
                    'sport': event['sport']
                })
        except SQLAlchemyError as e:
            logger.error("Error inserting event: %s", e)

    def get_started_events(self) -> List[Dict[str, Any]]:
        query = text("""
            SELECT match_id, special_bet_value
            FROM matches
            WHERE kickoff < CURRENT_TIMESTAMP
              AND (status IS NULL OR status IN ('LIVE', 'STARTING'))
        """)

        try:
            with self.engine.connect() as conn:
                result = conn.execute(query)
                events = []
                for row in result:
                    events.append({
                        'id': row[0],
                        'outcome_id': row[1]
                    })
                return events
        except SQLAlchemyError as e:
            logger.error("Error fetching started events: %s", e)
            return []

    def update_event_results(self, id: str, home_results: int, away_results: int, status: str) -> None:
        query = text("""
            UPDATE events
            SET home_results = :home_results,
                away_results = :away_results,
                status = :status
            WHERE id = :id
        """)

        try:
            with self.engine.begin() as conn:
                conn.execute(query, {
                    'home_results': home_results,
                    'away_results': away_results,
                    'status': status,
                    'id': id
                })
        except SQLAlchemyError as e:
            logger.error("Error updating event results: %s", e)

    def update_event_sportybet(self, id: str, _event_id: str, _market_id: str, _outcome_id: str) -> None:
        query = text("""
            UPDATE events
            SET _event_id = :_event_id,
                _market_id = :_market_id,
                _outcome_id = :_outcome_id
            WHERE id = :id
        """)

        try:
            with self.engine.begin() as conn:
                conn.execute(query, {
                    '_event_id': _event_id,
                    '_market_id': _market_id,
                    '_outcome_id': _outcome_id,
                    'id': id
                })
        except SQLAlchemyError as e:
            logger.error("Error updating event results: %s", e)

    def get_upcoming_events(self) -> List[Dict[str, Any]]:
        query = text("""
            SELECT parent_match_id, sub_type_id, outcome_id
            FROM matches
            WHERE status IS NULL AND parent_match_id != match_id::INT
            ORDER BY kickoff
        """)

        try:
            with self.engine.connect() as conn:
                result = conn.execute(query)
                events = []
                for row in result:
                    events.append({
                        '_event_id': row[0],
                        '_market_id': row[1],
                        '_outcome_id': row[2]
                    })
                return events
        except SQLAlchemyError as e:
            logger.error("Error fetching upcoming events: %s", e)
            return []
        
        
    # ============= USER MANAGEMENT =============        
    def get_user_by_id(self, user_id: str) -> Optional[Dict]:
        """Get user by ID"""
        query = text("""
            SELECT * FROM users
            WHERE id = :user_id
        """)

        try:
            with self.engine.connect() as conn:
                result = conn.execute(query, {'user_id': user_id})
                user = result.fetchone()
                return User(id=user[0], phone=user[1], password=user[2], referral_code=user[3]) if user else None
        except SQLAlchemyError as e:
            logger.error("Error getting user by ID: %s", e)
            return None
        
    def get_user_by_phone(self, phone: str) -> Optional[Dict]:
        """Get user by phone number"""
        query = text("""
            SELECT * FROM users
            WHERE phone = :phone
        """)
        
        try:
            with self.engine.connect() as conn:
                result = conn.execute(query, {'phone': phone})
                user = result.fetchone()
                return User(id=user[0], phone=user[1], password=user[2], referral_code=user[3]) if user else None
        except SQLAlchemyError as e:
            logger.error("Error getting user by phone: %s", e)
            return None
        
        
    def generate_unique_referral_code(self) -> str:
        """Generate a unique referral code for a user"""
        import random
        import string
        
        while True:
            # Generate 6-character alphanumeric code
            code = ''.join(random.choices(string.ascii_uppercase + string.digits, k=6))
            try:
                query = text("""
                    SELECT id FROM users 
                    WHERE referral_code = :referral_code
                """)
                
                with self.engine.begin() as conn:
                    result = conn.execute(query, { 'referral_code': code })
                    if not result.fetchone():
                        return code
                    
            except SQLAlchemyError as e:
                logger.error("Error generating unique referral code: %s", e)
                return None
    
    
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
                    
    # ============= USER REGISTRATION =============
    def get_referrer_id(self, referral_code: str) -> Optional[int]:
        """Get referrer ID by referral_code"""
        referral_code = self.format_phone_number(referral_code) if len(referral_code) >= 8 else referral_code
        query = text("""
            SELECT id FROM users
            WHERE referral_code = :referral_code OR phone=:referral_code
        """)
        
        try:
            with self.engine.connect() as conn:
                result = conn.execute(query, {'referral_code': referral_code})
                user = result.fetchone()
                return user[0] if user else None
        except SQLAlchemyError as e:
            logger.error("Error getting referrer by referral code: %s", e)
            return None
        
    def add_referral(self, user_id: int, referral_code: str) -> None:
        """Add referral record when a new user registers with a referral code"""   
        referrer_id = self.get_referrer_id(referral_code)
        if not referrer_id:
            logger.warning("Invalid referral code: %s", referral_code)
            return 
        
        query = text("""
            INSERT INTO referrals(user_id, referral_code, referred_user_id)
            VALUES(:user_id, :referral_code, :referred_user_id)
        """)
        try:
            with self.engine.begin() as conn:
                conn.execute(query, {
                    'user_id': referrer_id,
                    'referral_code': referral_code,
                    'referred_user_id': user_id
                })
        except SQLAlchemyError as e:
            logger.error("Error adding referral: %s", e)
    
    def create_user(self, phone: str, password: str) -> Optional[Dict]:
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
            with self.engine.begin() as conn:
                conn.execute(query, {
                    'phone': formatted_phone,
                    'password_hash': hashed_password,
                    'referral_code': self.generate_unique_referral_code()
                })
                logger.info("User created successfully: %s", formatted_phone)
                return True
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
            if not self.verify_password(password, user.password):
                logger.warning("Login failed - invalid password for: %s", formatted_phone)
                return None
                        
            logger.info("User authenticated successfully: %s", formatted_phone)
            return user
            
        except Exception as e:
            logger.error("Error authenticating user: %s", e)
            return None