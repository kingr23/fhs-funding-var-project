select
    forecast_id,
    run_id,
    forecast_date,
    var_bp,
    realised_loss_bp,
    exceedance,
    created_at

from {{ source('postgres_source', 'var_forecasts') }}