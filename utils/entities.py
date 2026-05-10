
from flask_login import UserMixin


class User(UserMixin):
    def __init__(self, id, phone, password, referral_code):  
        self.id = id
        self.phone = phone
        self.password = password
        self.referral_code = referral_code
        
class Match():     
    def __init__(self):
        self.match_id = None
        self.kickoff = None
        self.home_team = None
        self.away_team = None
        self.league = None
        self.prediction = None
        self.odd = 0
        self.home_results = None
        self.status = None
        self.away_results = None
        self.overall_prob = 0
        self.sub_type_id = 0
        self.parent_match_id = None
        self.bet_pick = None
        self.outcome_id = 0
        self.special_bet_value = None
        self.league = None
     