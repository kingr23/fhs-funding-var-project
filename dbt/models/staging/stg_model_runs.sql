select
    run_id,
    model_name,
    tenor,
    window_size,
    horizon_days,
    confidence_level,
    simulations,
    random_seed,
    status,
    created_at

from {{ source('postgres_source', 'model_runs') }}