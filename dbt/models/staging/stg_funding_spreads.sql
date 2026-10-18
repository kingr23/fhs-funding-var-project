select
    id,
    date,
    tenor,
    bank_yield,
    ois_yield,
    spread_bp,
    spread_change_bp,
    realised_10d_loss_bp,
    created_at

from {{ source('postgres_source', 'funding_spreads') }}