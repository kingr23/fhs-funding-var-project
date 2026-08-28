CREATE TABLE IF NOT EXISTS funding_spreads (
    id BIGSERIAL PRIMARY KEY,
    date DATE NOT NULL,
    tenor VARCHAR(20) NOT NULL,

    bank_yield DOUBLE PRECISION NOT NULL,
    ois_yield DOUBLE PRECISION NOT NULL,

    spread_bp DOUBLE PRECISION NOT NULL,
    spread_change_bp DOUBLE PRECISION,
    realised_10d_loss_bp DOUBLE PRECISION,

    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,

    UNIQUE (date, tenor)
);
-- =========================================================
-- Model runs
-- =========================================================

CREATE TABLE IF NOT EXISTS model_runs (
    run_id BIGSERIAL PRIMARY KEY,

    model_name VARCHAR(50) NOT NULL,
    tenor VARCHAR(20) NOT NULL,

    window_size INTEGER NOT NULL,
    horizon_days INTEGER NOT NULL,
    confidence_level DOUBLE PRECISION NOT NULL,
    simulations INTEGER,
    random_seed INTEGER,

    status VARCHAR(20) NOT NULL DEFAULT 'completed',

    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);


-- =========================================================
-- VaR forecasts
-- =========================================================

CREATE TABLE IF NOT EXISTS var_forecasts (
    forecast_id BIGSERIAL PRIMARY KEY,

    run_id BIGINT NOT NULL,

    forecast_date DATE NOT NULL,

    var_bp DOUBLE PRECISION NOT NULL,
    realised_loss_bp DOUBLE PRECISION,
    exceedance BOOLEAN,

    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,

    CONSTRAINT fk_model_run
        FOREIGN KEY (run_id)
        REFERENCES model_runs(run_id)
        ON DELETE CASCADE,

    UNIQUE (run_id, forecast_date)
);
-- =========================================================
-- Backtesting results
-- =========================================================

CREATE TABLE IF NOT EXISTS backtest_results (
    backtest_id BIGSERIAL PRIMARY KEY,

    run_id BIGINT NOT NULL,

    sample_type VARCHAR(30) NOT NULL,
    offset INTEGER,

    test_name VARCHAR(100) NOT NULL,
    statistic DOUBLE PRECISION,
    p_value DOUBLE PRECISION,

    rejected BOOLEAN,

    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,

    CONSTRAINT fk_backtest_model_run
        FOREIGN KEY (run_id)
        REFERENCES model_runs(run_id)
        ON DELETE CASCADE
);