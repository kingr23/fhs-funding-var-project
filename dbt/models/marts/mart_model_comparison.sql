with overlapping_tests as (

    select
        br.run_id,

        max(br.p_value) filter (
            where br.test_name =
                'Kupiec unconditional coverage'
        ) as kupiec_p_value,

        bool_or(br.rejected) filter (
            where br.test_name =
                'Kupiec unconditional coverage'
        ) as kupiec_rejected,

        max(br.p_value) filter (
            where br.test_name =
                'Christoffersen independence'
        ) as independence_p_value,

        bool_or(br.rejected) filter (
            where br.test_name =
                'Christoffersen independence'
        ) as independence_rejected,

        max(br.p_value) filter (
            where br.test_name =
                'Conditional coverage'
        ) as conditional_p_value,

        bool_or(br.rejected) filter (
            where br.test_name =
                'Conditional coverage'
        ) as conditional_rejected

    from {{ ref('stg_backtest_results') }} as br

    join {{ ref('int_canonical_runs') }} as cr
        on br.run_id = cr.run_id

    where br.sample_type = 'overlapping'

    group by br.run_id
),


nonoverlapping_tests as (

    select
        br.run_id,

        count(*) filter (
            where br.test_name =
                'Kupiec unconditional coverage'
              and br.rejected = false
        ) as kupiec_offsets_not_rejected,

        count(*) filter (
            where br.test_name =
                'Christoffersen independence'
              and br.rejected = false
        ) as independence_offsets_not_rejected,

        count(*) filter (
            where br.test_name =
                'Conditional coverage'
              and br.rejected = false
        ) as conditional_offsets_not_rejected

    from {{ ref('stg_backtest_results') }} as br

    join {{ ref('int_canonical_runs') }} as cr
        on br.run_id = cr.run_id

    where br.sample_type = 'non_overlapping'

    group by br.run_id
)


select
    mp.run_id,
    mp.tenor,
    mp.model_name,

    mp.forecast_count,
    mp.exceedance_count,

    round(
        mp.exceedance_rate::numeric * 100,
        4
    ) as exceedance_rate_percent,

    round(
        mp.average_var_bp::numeric,
        4
    ) as average_var_bp,

    round(
        mp.maximum_var_bp::numeric,
        4
    ) as maximum_var_bp,

    round(
        mp.mean_quantile_loss::numeric,
        6
    ) as mean_quantile_loss,

    round(
        mp.mean_exceedance_severity_bp::numeric,
        4
    ) as mean_exceedance_severity_bp,

    round(
        mp.maximum_exceedance_severity_bp::numeric,
        4
    ) as maximum_exceedance_severity_bp,

    ot.kupiec_p_value,
    ot.kupiec_rejected,

    ot.independence_p_value,
    ot.independence_rejected,

    ot.conditional_p_value,
    ot.conditional_rejected,

    nt.kupiec_offsets_not_rejected,
    nt.independence_offsets_not_rejected,
    nt.conditional_offsets_not_rejected

from {{ ref('int_model_performance') }} as mp

left join overlapping_tests as ot
    on mp.run_id = ot.run_id

left join nonoverlapping_tests as nt
    on mp.run_id = nt.run_id