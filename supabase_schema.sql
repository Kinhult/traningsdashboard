-- =============================================================================
-- Tränings- & Hälsodashboard - Supabase PostgreSQL Schema
-- Kör detta skript i Supabase SQL Editor (idempotent: kan köras flera gånger).
-- =============================================================================

-- 1. Löppass & Strava-data
CREATE TABLE IF NOT EXISTS workouts (
    id BIGSERIAL PRIMARY KEY,
    strava_id BIGINT UNIQUE NOT NULL,
    name TEXT,
    sport_type TEXT DEFAULT 'Run',
    start_date TIMESTAMPTZ NOT NULL,
    distance_m DOUBLE PRECISION DEFAULT 0,
    moving_time_s INTEGER DEFAULT 0,
    elapsed_time_s INTEGER DEFAULT 0,
    total_elevation_gain DOUBLE PRECISION DEFAULT 0,
    average_speed DOUBLE PRECISION,
    max_speed DOUBLE PRECISION,
    gap_speed DOUBLE PRECISION,
    calories DOUBLE PRECISION,
    average_heartrate DOUBLE PRECISION,
    max_heartrate DOUBLE PRECISION,
    average_watts DOUBLE PRECISION,
    weighted_average_watts DOUBLE PRECISION,
    suffer_score INTEGER,
    pr_count INTEGER DEFAULT 0,
    achievement_count INTEGER DEFAULT 0,
    summary_polyline TEXT,
    start_latlng JSONB,
    splits_metric JSONB DEFAULT '[]'::jsonb,
    best_efforts JSONB DEFAULT '[]'::jsonb,
    segment_efforts JSONB DEFAULT '[]'::jsonb,
    streams JSONB DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ DEFAULT NOW(),
    updated_at TIMESTAMPTZ DEFAULT NOW()
);

COMMENT ON TABLE workouts IS 'Synkade löppass, GPS-polylines, deltider, strömmar och PR från Strava API.';

-- 2. Styrketräningsloggar & muskelgrupper
CREATE TABLE IF NOT EXISTS strength_logs (
    id BIGSERIAL PRIMARY KEY,
    workout_date DATE NOT NULL DEFAULT CURRENT_DATE,
    session_name TEXT NOT NULL,
    muscle_groups TEXT[] NOT NULL DEFAULT '{}',
    exercise TEXT NOT NULL,
    sets INTEGER NOT NULL DEFAULT 3,
    reps INTEGER NOT NULL DEFAULT 10,
    weight_kg DOUBLE PRECISION NOT NULL DEFAULT 0,
    notes TEXT,
    created_at TIMESTAMPTZ DEFAULT NOW()
);

COMMENT ON TABLE strength_logs IS 'Styrketräningspass och övningar för spårning och muskelåterhämtning.';

-- 3. Sömnanalys (Apple Hälsa / iOS Genväg eller manuell inmatning)
CREATE TABLE IF NOT EXISTS sleep (
    id BIGSERIAL PRIMARY KEY,
    sleep_date DATE NOT NULL UNIQUE,
    total_hours DOUBLE PRECISION DEFAULT 0,
    deep_hours DOUBLE PRECISION DEFAULT 0,
    rem_hours DOUBLE PRECISION DEFAULT 0,
    core_hours DOUBLE PRECISION DEFAULT 0,
    awake_hours DOUBLE PRECISION DEFAULT 0,
    sleep_score INTEGER,
    resting_hr DOUBLE PRECISION,
    respiratory_rate DOUBLE PRECISION,
    bedtime TIMESTAMPTZ,
    wake_time TIMESTAMPTZ,
    source TEXT DEFAULT 'apple_health',
    created_at TIMESTAMPTZ DEFAULT NOW()
);

COMMENT ON TABLE sleep IS 'Dagliga sömndata inklusive sömnstadier, vilopuls och andningsfrekvens.';

-- 4. Återhämtning, steg & daglig aktivitet (Apple Hälsa / iOS Genväg)
CREATE TABLE IF NOT EXISTS recovery (
    id BIGSERIAL PRIMARY KEY,
    log_date DATE NOT NULL UNIQUE,
    steps INTEGER DEFAULT 0,
    active_calories DOUBLE PRECISION DEFAULT 0,
    hrv_ms DOUBLE PRECISION,
    resting_hr DOUBLE PRECISION,
    recovery_index INTEGER,
    readiness_note TEXT,
    source TEXT DEFAULT 'apple_health',
    created_at TIMESTAMPTZ DEFAULT NOW()
);

COMMENT ON TABLE recovery IS 'Dagliga steg, aktiva kalorier, HRV, vilopuls och återhämtningsindex.';

-- 5. Kroppsdata (längd, vikt, kroppsfett)
CREATE TABLE IF NOT EXISTS body (
    id BIGSERIAL PRIMARY KEY,
    measured_date DATE NOT NULL UNIQUE,
    weight_kg DOUBLE PRECISION,
    height_cm DOUBLE PRECISION,
    body_fat_pct DOUBLE PRECISION,
    notes TEXT,
    created_at TIMESTAMPTZ DEFAULT NOW()
);

COMMENT ON TABLE body IS 'Historik över kroppsvikt, längd och kroppsammansättning.';

-- 6. Träningsmål (Löpning & Styrka)
CREATE TABLE IF NOT EXISTS goals (
    id BIGSERIAL PRIMARY KEY,
    category TEXT NOT NULL CHECK (category IN ('Löpning', 'Styrka')),
    title TEXT NOT NULL,
    target_value TEXT NOT NULL,
    current_value TEXT DEFAULT '',
    progress_pct INTEGER NOT NULL DEFAULT 0 CHECK (progress_pct >= 0 AND progress_pct <= 100),
    target_date DATE,
    status TEXT NOT NULL DEFAULT 'Aktiv' CHECK (status IN ('Aktiv', 'Avklarat', 'Pausat')),
    created_at TIMESTAMPTZ DEFAULT NOW(),
    updated_at TIMESTAMPTZ DEFAULT NOW()
);

COMMENT ON TABLE goals IS 'Personliga träningsmål för löpning och styrketräning.';

-- Index för snabba tidslinje- och kategorifrågor
CREATE INDEX IF NOT EXISTS idx_workouts_start_date ON workouts (start_date DESC);
CREATE INDEX IF NOT EXISTS idx_workouts_sport_type ON workouts (sport_type);
CREATE INDEX IF NOT EXISTS idx_strength_logs_workout_date ON strength_logs (workout_date DESC);
CREATE INDEX IF NOT EXISTS idx_sleep_date ON sleep (sleep_date DESC);
CREATE INDEX IF NOT EXISTS idx_recovery_log_date ON recovery (log_date DESC);
CREATE INDEX IF NOT EXISTS idx_body_measured_date ON body (measured_date DESC);
CREATE INDEX IF NOT EXISTS idx_goals_category_status ON goals (category, status);
