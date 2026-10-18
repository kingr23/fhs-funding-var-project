with ranked_runs as (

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
        created_at,

        row_number() over (
            partition by
                tenor,
                model_name

            order by
                run_id desc
        ) as run_rank

    from {{ ref('stg_model_runs') }}

    where status in (
        'completed',
        'completed_with_warnings'
    )

      and simulations = 10000

      and random_seed = 42

      and tenor in (
        '6M',
        '1Y',
        '2Y',
        '5Y'
      )

      and model_name in (
        'FHS_AR3_GARCH11_T',
        'PARAMETRIC_AR3_GARCH11_T',
        'AR3_GJR_GARCH11_T'
      )
)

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

from ranked_runs

where run_rank = 1