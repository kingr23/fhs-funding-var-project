with ranked_forecasts as (

    select
        cr.run_id,
        cr.tenor,
        cr.model_name,
        vf.forecast_date,
        vf.var_bp,
        vf.realised_loss_bp,
        vf.exceedance,

        ntile(3) over (
            partition by cr.run_id
            order by vf.forecast_date
        ) as subperiod_number

    from {{ ref('int_canonical_runs') }} as cr

    join {{ ref('stg_var_forecasts') }} as vf
        on cr.run_id = vf.run_id
),

labelled as (

    select
        *,

        case
            when subperiod_number = 1 then 'Early period'
            when subperiod_number = 2 then 'Middle period'
            when subperiod_number = 3 then 'Late period'
        end as subperiod

    from ranked_forecasts
)

select
    run_id,
    tenor,
    model_name,
    subperiod_number,
    subperiod,

    min(forecast_date) as period_start,
    max(forecast_date) as period_end,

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
        avg(
            case
                when realised_loss_bp >= var_bp
                then 0.99 * (
                    realised_loss_bp - var_bp
                )
                else 0.01 * (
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
    ) as maximum_exceedance_severity_bp

from labelled

group by
    run_id,
    tenor,
    model_name,
    subperiod_number,
    subperiod