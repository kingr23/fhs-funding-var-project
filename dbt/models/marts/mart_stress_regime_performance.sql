with rolling_volatility as (

    select
        tenor,
        date,

        stddev_samp(
            spread_change_bp
        ) over (
            partition by tenor
            order by date
            rows between
                59 preceding
                and current row
        ) as rolling_60d_vol_bp

    from {{ ref('stg_funding_spreads') }}

    where spread_change_bp is not null
),


forecast_with_volatility as (

    select
        cr.run_id,
        cr.tenor,
        cr.model_name,

        vf.forecast_date,
        vf.var_bp,
        vf.realised_loss_bp,
        vf.exceedance,

        rv.rolling_60d_vol_bp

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

    from forecast_with_volatility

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
),


classified as (

    select
        fwv.*,
        st.stress_threshold_bp,

        case
            when fwv.rolling_60d_vol_bp
                 >= st.stress_threshold_bp
            then 'Stress'

            else 'Normal'
        end as volatility_regime

    from forecast_with_volatility as fwv

    join stress_thresholds as st
        on fwv.tenor = st.tenor

    where fwv.rolling_60d_vol_bp is not null
)


select
    run_id,
    tenor,
    model_name,
    volatility_regime,

    count(*) as forecast_count,

    count(*) filter (
        where exceedance = true
    ) as exceedance_count,

    round(
        avg(exceedance::int)::numeric * 100,
        4
    ) as exceedance_rate_percent,

    round(
        avg(var_bp)::numeric,
        4
    ) as average_var_bp,

    round(
        avg(rolling_60d_vol_bp)::numeric,
        4
    ) as average_rolling_volatility_bp,

    round(
        avg(
            case
                when realised_loss_bp >= var_bp
                then
                    0.99 * (
                        realised_loss_bp - var_bp
                    )
                else
                    0.01 * (
                        var_bp - realised_loss_bp
                    )
            end
        )::numeric,
        6
    ) as mean_quantile_loss,

    round(
        avg(
            realised_loss_bp - var_bp
        ) filter (
            where exceedance = true
        )::numeric,
        4
    ) as mean_exceedance_severity_bp,

    round(
        max(
            realised_loss_bp - var_bp
        ) filter (
            where exceedance = true
        )::numeric,
        4
    ) as maximum_exceedance_severity_bp,

    round(
        max(stress_threshold_bp)::numeric,
        4
    ) as stress_threshold_bp

from classified

group by
    run_id,
    tenor,
    model_name,
    volatility_regime