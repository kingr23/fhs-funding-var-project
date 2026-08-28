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