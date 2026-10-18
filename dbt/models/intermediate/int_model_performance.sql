select
    cr.run_id,
    cr.tenor,
    cr.model_name,

    count(vf.forecast_id)
        as forecast_count,

    count(*) filter (
        where vf.exceedance = true
    ) as exceedance_count,

    avg(
        vf.exceedance::int
    ) as exceedance_rate,

    avg(
        vf.var_bp
    ) as average_var_bp,

    max(
        vf.var_bp
    ) as maximum_var_bp,

    avg(
        case

            when vf.realised_loss_bp >= vf.var_bp

            then
                0.99 * (
                    vf.realised_loss_bp
                    - vf.var_bp
                )

            else
                0.01 * (
                    vf.var_bp
                    - vf.realised_loss_bp
                )

        end
    ) as mean_quantile_loss,

    avg(
        vf.realised_loss_bp
        - vf.var_bp
    ) filter (
        where vf.exceedance = true
    ) as mean_exceedance_severity_bp,

    max(
        vf.realised_loss_bp
        - vf.var_bp
    ) filter (
        where vf.exceedance = true
    ) as maximum_exceedance_severity_bp

from {{ ref('int_canonical_runs') }} as cr

join {{ ref('stg_var_forecasts') }} as vf
    on cr.run_id = vf.run_id

group by
    cr.run_id,
    cr.tenor,
    cr.model_name