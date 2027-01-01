
-- ============================================================
-- TIPSPESA AI
-- Independent Football Prediction System
-- Schema Version: 1
-- ============================================================

-- 1. COMPETITIONS
CREATE TABLE IF NOT EXISTS tp_competitions (
    id BIGSERIAL PRIMARY KEY,

    provider TEXT NOT NULL DEFAULT 'api_football',
    provider_competition_id BIGINT NOT NULL,

    name TEXT NOT NULL,
    country TEXT,
    logo TEXT,

    competition_type TEXT,
    current_season INTEGER,

    active BOOLEAN NOT NULL DEFAULT TRUE,

    raw_data JSONB,

    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),

    UNIQUE (provider, provider_competition_id)
);


-- 2. TEAMS
CREATE TABLE IF NOT EXISTS tp_teams (
    id BIGSERIAL PRIMARY KEY,

    provider TEXT NOT NULL DEFAULT 'api_football',
    provider_team_id BIGINT NOT NULL,

    name TEXT NOT NULL,
    country TEXT,
    code TEXT,
    logo TEXT,

    active BOOLEAN NOT NULL DEFAULT TRUE,

    raw_data JSONB,

    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),

    UNIQUE (provider, provider_team_id)
);


-- 3. FIXTURES
CREATE TABLE IF NOT EXISTS tp_fixtures (
    id BIGSERIAL PRIMARY KEY,

    provider TEXT NOT NULL DEFAULT 'api_football',
    provider_fixture_id BIGINT NOT NULL,

    competition_id BIGINT REFERENCES tp_competitions(id),
    home_team_id BIGINT REFERENCES tp_teams(id),
    away_team_id BIGINT REFERENCES tp_teams(id),

    season INTEGER,
    round TEXT,

    kickoff_at TIMESTAMPTZ NOT NULL,
    kickoff_timestamp BIGINT NOT NULL,

    venue_name TEXT,
    venue_city TEXT,

    status TEXT NOT NULL DEFAULT 'NS',

    home_score INTEGER,
    away_score INTEGER,

    is_neutral BOOLEAN DEFAULT FALSE,

    raw_data JSONB,

    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),

    UNIQUE (provider, provider_fixture_id),

    CHECK (
        home_team_id IS NULL
        OR away_team_id IS NULL
        OR home_team_id <> away_team_id
    )
);


-- 4. PREDICTION RUNS
-- One record for every scheduled or manually triggered analysis.

CREATE TABLE IF NOT EXISTS tp_prediction_runs (
    id BIGSERIAL PRIMARY KEY,

    run_reference UUID NOT NULL UNIQUE DEFAULT gen_random_uuid(),

    trigger_type TEXT NOT NULL DEFAULT 'scheduled',

    started_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    completed_at TIMESTAMPTZ,

    execution_timezone TEXT NOT NULL DEFAULT 'UTC',

    cutoff_hours INTEGER NOT NULL DEFAULT 6,
    cutoff_at TIMESTAMPTZ NOT NULL,

    fixtures_found INTEGER NOT NULL DEFAULT 0,
    fixtures_eligible INTEGER NOT NULL DEFAULT 0,
    fixtures_analysed INTEGER NOT NULL DEFAULT 0,
    fixtures_rejected INTEGER NOT NULL DEFAULT 0,

    predictions_created INTEGER NOT NULL DEFAULT 0,

    status TEXT NOT NULL DEFAULT 'running',

    error_message TEXT,

    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),

    CHECK (cutoff_hours > 0),

    CHECK (
        status IN (
            'running',
            'completed',
            'partial',
            'failed'
        )
    )
);


-- 5. PREDICTIONS
-- Each row represents one market selection for one fixture.

CREATE TABLE IF NOT EXISTS tp_predictions (
    id BIGSERIAL PRIMARY KEY,

    run_id BIGINT NOT NULL
        REFERENCES tp_prediction_runs(id),

    fixture_id BIGINT NOT NULL
        REFERENCES tp_fixtures(id),

    model_name TEXT NOT NULL,
    model_version TEXT NOT NULL,

    market_key TEXT NOT NULL,
    market_name TEXT NOT NULL,

    selection TEXT NOT NULL,

    probability NUMERIC(7,6) NOT NULL,

    confidence_label TEXT,
    data_quality TEXT,

    offered_odds NUMERIC(10,4),
    expected_value NUMERIC(12,6),

    recommended BOOLEAN NOT NULL DEFAULT FALSE,

    rejection_reason TEXT,
    rationale TEXT,

    prediction_data JSONB,

    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),

    CHECK (
        probability >= 0
        AND probability <= 1
    ),

    CHECK (
        offered_odds IS NULL
        OR offered_odds > 1
    ),

    UNIQUE (
        run_id,
        fixture_id,
        model_name,
        model_version,
        market_key,
        selection
    )
);


-- 6. PREDICTION RESULTS
-- Actual outcomes are recorded after matches finish.

CREATE TABLE IF NOT EXISTS tp_prediction_results (
    id BIGSERIAL PRIMARY KEY,

    prediction_id BIGINT NOT NULL UNIQUE
        REFERENCES tp_predictions(id),

    actual_outcome TEXT,

    won BOOLEAN,

    settled BOOLEAN NOT NULL DEFAULT FALSE,

    simulated_stake NUMERIC(12,2),
    simulated_return NUMERIC(12,2),
    simulated_profit NUMERIC(12,2),

    settled_at TIMESTAMPTZ,

    settlement_data JSONB,

    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);


-- ============================================================
-- INDEXES
-- ============================================================

CREATE INDEX IF NOT EXISTS idx_tp_fixtures_kickoff
    ON tp_fixtures(kickoff_at);

CREATE INDEX IF NOT EXISTS idx_tp_fixtures_status
    ON tp_fixtures(status);

CREATE INDEX IF NOT EXISTS idx_tp_fixtures_competition
    ON tp_fixtures(competition_id);

CREATE INDEX IF NOT EXISTS idx_tp_fixtures_home_team
    ON tp_fixtures(home_team_id);

CREATE INDEX IF NOT EXISTS idx_tp_fixtures_away_team
    ON tp_fixtures(away_team_id);

CREATE INDEX IF NOT EXISTS idx_tp_runs_started
    ON tp_prediction_runs(started_at DESC);

CREATE INDEX IF NOT EXISTS idx_tp_predictions_fixture
    ON tp_predictions(fixture_id);

CREATE INDEX IF NOT EXISTS idx_tp_predictions_run
    ON tp_predictions(run_id);

CREATE INDEX IF NOT EXISTS idx_tp_predictions_recommended
    ON tp_predictions(recommended, probability DESC);

CREATE INDEX IF NOT EXISTS idx_tp_results_settled
    ON tp_prediction_results(settled, settled_at);



-- Allow NO BET predictions without fabricated probabilities.
ALTER TABLE tp_predictions
ALTER COLUMN probability DROP NOT NULL;

-- ============================================================
-- END OF SCHEMA
-- ============================================================
