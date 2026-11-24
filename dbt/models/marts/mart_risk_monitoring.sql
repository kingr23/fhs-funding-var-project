with rolling_volatility as (

    select
        tenor,
        date,
        spread_change_bp,

        stddev_samp(spread_change_bp) over (
            partition by tenor
            order by date
            rows between 59 preceding and current row
        ) as rolling_60d_vol_bp

    from {{ ref('stg_funding_spreads') }}
),


base_monitoring as (

    select
        cr.run_id,
        cr.tenor,
        cr.model_name,
        cr.window_size,
        cr.horizon_days,
        cr.confidence_level,
        cr.simulations,
        cr.random_seed,

        vf.forecast_date,
        vf.var_bp,
        vf.realised_loss_bp,
        vf.exceedance,
        vf.created_at as forecast_created_at,

        rv.spread_change_bp,
        rv.rolling_60d_vol_bp,

        count(*) over (
            partition by cr.run_id
            order by vf.forecast_date
            rows between 59 preceding and current row
        ) as rolling_60obs_count,

        avg(vf.exceedance::int) over (
            partition by cr.run_id
            order by vf.forecast_date
            rows between 59 preceding and current row
        ) * 100 as rolling_60obs_exceedance_rate_percent

    from {{ ref('int_canonical_runs') }} as cr

    join {{ ref('stg_var_forecasts') }} as vf
        on cr.run_id = vf.run_id

    left join rolling_volatility as rv
        on cr.tenor = rv.tenor
       and vf.forecast_date = rv.date
),


unique_forecast_volatility as (

    select distinct
        tenor,
        forecast_date,
        rolling_60d_vol_bp

    from base_monitoring

    where rolling_60d_vol_bp is not null
),


stress_thresholds as (

    select
        tenor,

        percentile_cont(0.75)
        within group (
            order by rolling_60d_vol_bp
        ) as stress_threshold_bp

    from unique_forecast_volatility

    group by tenor
)


select
    bm.run_id::text
        || '_'
        || bm.forecast_date::text
        as monitoring_key,

    bm.run_id,
    bm.tenor,
    bm.model_name,

    bm.window_size,
    bm.horizon_days,
    bm.confidence_level,
    bm.simulations,
    bm.random_seed,

    bm.forecast_date,

    round(
        bm.var_bp::numeric,
        4
    ) as var_bp,

    round(
        bm.realised_loss_bp::numeric,
        4
    ) as realised_loss_bp,

    bm.exceedance as var_breach_flag,

    case
        when bm.exceedance = true
        then round(
            (
                bm.realised_loss_bp
                - bm.var_bp
            )::numeric,
            4
        )

        else 0
    end as exceedance_severity_bp,

    round(
        bm.spread_change_bp::numeric,
        4
    ) as spread_change_bp,

    round(
        bm.rolling_60d_vol_bp::numeric,
        4
    ) as rolling_60d_vol_bp,

    round(
        st.stress_threshold_bp::numeric,
        4
    ) as stress_threshold_bp,

    case
        when bm.rolling_60d_vol_bp
             >= st.stress_threshold_bp
        then 'Stress'

        else 'Normal'
    end as volatility_regime,

    bm.rolling_60obs_count,

    round(
        bm.rolling_60obs_exceedance_rate_percent::numeric,
        4
    ) as rolling_60obs_exceedance_rate_percent,

    bm.forecast_created_at

from base_monitoring as bm

left join stress_thresholds as st
    on bm.tenor = st.tenor