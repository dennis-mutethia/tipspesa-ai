--set timezone
ALTER DATABASE postgres SET timezone = 'Africa/Nairobi';

-- Table structure for table matches
CREATE TABLE IF NOT EXISTS matches (
	match_id TEXT PRIMARY KEY,
	kickoff TIMESTAMP,
	home_team TEXT,
	away_team TEXT,
  league TEXT,
	prediction TEXT,
	odd DOUBLE PRECISION,
	home_results INT,
	status TEXT,
	away_results INT,
	overall_prob DOUBLE PRECISION,
	sub_type_id INT,
	parent_match_id INT,
	bet_pick TEXT,
	outcome_id INT,
	special_bet_value TEXT
);

-- Table structure for table subscribers
CREATE TABLE IF NOT EXISTS subscribers (
  id TEXT PRIMARY KEY,
  phone TEXT,
  expires_at TIMESTAMP,
  created_at TIMESTAMP,
  updated_at TIMESTAMP,
  UNIQUE (phone)
);

-- Table structure for table selections
CREATE TABLE IF NOT EXISTS jackpot_selections (
  id BIGINT,
  provider TEXT,
  event_id BIGINT,
  start_date TIMESTAMP,
  home TEXT,
  away TEXT,
  home_odds DOUBLE PRECISION,
  draw_odds DOUBLE PRECISION,
  away_odds DOUBLE PRECISION,
  prediction TEXT,
  created_at TIMESTAMP
);

-- Table structure for table safaricom_callback
CREATE TABLE IF NOT EXISTS safaricom_callback (
  id SERIAL PRIMARY KEY,
  response TEXT,
  status INT DEFAULT 0,
  created_at TIMESTAMP,
  updated_at TIMESTAMP
);

-- Table structure for transactions
CREATE TABLE IF NOT EXISTS transactions (
  id SERIAL PRIMARY KEY,
  ref_id TEXT,
  user_id TEXT,
  phone TEXT,
  amount INT DEFAULT 0,
  status TEXT DEFAULT 'pending',
  confirmation_code TEXT,
  type TEXT,
  created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
  updated_at TIMESTAMP
);

-- Table structure for odds
CREATE TABLE IF NOT EXISTS odds (
  id TEXT PRIMARY KEY,
  parent_match_id INT,
  sub_type_id INT,
  bet_pick TEXT,
  odd_value DOUBLE PRECISION,
  outcome_id INT,
  sport_id INT,
  special_bet_value TEXT,
  bet_type INT,
  created_at TIMESTAMP,
  updated_at TIMESTAMP
);

-- Table structure for table profiles
CREATE TABLE IF NOT EXISTS profiles (
  phone TEXT PRIMARY KEY,
  password TEXT,
  provider TEXT,
  token TEXT,
  is_active BOOLEAN DEFAULT 'TRUE'
);

-- Table structure for table accounts
CREATE TABLE IF NOT EXISTS users (
  id SERIAL PRIMARY KEY,
  phone TEXT UNIQUE,
  password TEXT,
  referral_code TEXT,
  is_active BOOLEAN DEFAULT 'TRUE'
);

-- Table structure for table accounts
CREATE TABLE IF NOT EXISTS referrals (
  id SERIAL PRIMARY KEY,
  user_id INT,
  referral_code TEXT,
  referred_user_id INT,
  bonus DOUBLE PRECISION,
  created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP  
);

-- Table structure for table bets
CREATE TABLE IF NOT EXISTS bets (
  ticket_id TEXT PRIMARY KEY,
  code TEXT UNIQUE,
  stake DOUBLE PRECISION,
  odds DOUBLE PRECISION,
  possible_win DOUBLE PRECISION,
  profile_id INT,
  user_id INT,
  status TEXT DEFAULT 'pending',
  created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
  updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);


-- Table structure for table betslips
CREATE TABLE IF NOT EXISTS betslips (
  id SERIAL PRIMARY KEY,
  code TEXT,
  parent_match_id INT,
  profile_id INT
);

-- Table structure for table source_model
CREATE TABLE IF NOT EXISTS source_model (
  parent_match_id INT PRIMARY KEY,
  model TEXT,
	kickoff TIMESTAMP
);


-- Table structure for table jackpot_matches
CREATE TABLE IF NOT EXISTS jackpot_matches (
  id SERIAL PRIMARY KEY,
  provider TEXT,
  start_time TIMESTAMP,
  event_id BIGINT,
  event_name TEXT,
  parent_match_id BIGINT,
  home_team TEXT,
  away_team TEXT,
  sub_type_id INT,
  bet_pick TEXT,
  outcome_id INT,
  overall_prob DOUBLE PRECISION,
  model TEXT,
  outcome TEXT,
  status TEXT,
  UNIQUE (parent_match_id, model)
);

-- Table structure for table events
DROP TABLE IF EXISTS events;
CREATE TABLE IF NOT EXISTS events (
	id BIGINT PRIMARY KEY,
	start_time TIMESTAMP,
	home_team TEXT,
	away_team TEXT,
	bet_pick TEXT,
	odd DOUBLE PRECISION,
  odd_change DOUBLE PRECISION,
	home_results INT,
	away_results INT,
	status TEXT,
	tournament TEXT,
	category TEXT,
	sport TEXT
);


-- View league_performance
CREATE OR REPLACE VIEW league_performance AS
SELECT 
    league,
    sub_type_id,
    bet_pick,
    COUNT(*)  AS total,
    SUM(
        CASE WHEN status = 'WON' THEN 1 
        ELSE 0 END
    )  AS wins,
    ROUND(
        100.0 * SUM(
            CASE WHEN status = 'WON' THEN 1 
            ELSE 0 END
        ) / COUNT(*), 1
    ) AS win_rate,
    AVG(odd) AS avg_odd
FROM matches
WHERE status IN ('WON', 'LOST')
GROUP BY league, sub_type_id, bet_pick
HAVING COUNT(*) >= 3  -- minimum sample size
ORDER BY win_rate ASC;
