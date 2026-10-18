select
    backtest_id,
    run_id,
    sample_type,
    sample_offset,
    test_name,
    statistic,
    p_value,
    rejected,
    created_at

from {{ source('postgres_source', 'backtest_results') }}