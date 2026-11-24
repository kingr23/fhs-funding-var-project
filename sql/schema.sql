-- =========================================================
-- Backtesting results
-- =========================================================

CREATE TABLE IF NOT EXISTS backtest_results (
    backtest_id BIGSERIAL PRIMARY KEY,

    run_id BIGINT NOT NULL,

    sample_type VARCHAR(30) NOT NULL,
    sample_offset INTEGER,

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