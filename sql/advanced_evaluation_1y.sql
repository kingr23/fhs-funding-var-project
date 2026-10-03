
-- 1Y ADVANCED VaR EVALUATION
-- Run 2 = FHS_AR3_GARCH11_T
-- Run 4 = PARAMETRIC_AR3_GARCH11_T
-- Run 7 = AR3_GJR_GARCH11_T

-- 1. QUANTILE PINBALL LOSS
-- Lower loss indicates better quantile forecast accuracy.

SELECT
    mr.run_id,
    mr.model_name,

    COUNT(*) AS forecast_count,

    AVG(
        CASE
            WHEN vf.realised_loss_bp >= vf.var_bp
            THEN
                0.99 * (
                    vf.realised_loss_bp
                    - vf.var_bp
                )
            ELSE
                0.01 * (
                    vf.var_bp
                    - vf.realised_loss_bp
                )
        END
    ) AS mean_quantile_loss,

    PERCENTILE_CONT(0.5)
    WITHIN GROUP (
        ORDER BY
            CASE
                WHEN vf.realised_loss_bp >= vf.var_bp
                THEN
                    0.99 * (
                        vf.realised_loss_bp
                        - vf.var_bp
                    )
                ELSE
                    0.01 * (
                        vf.var_bp
                        - vf.realised_loss_bp
                    )
            END
    ) AS median_quantile_loss,

    SUM(
        CASE
            WHEN vf.realised_loss_bp >= vf.var_bp
            THEN
                0.99 * (
                    vf.realised_loss_bp
                    - vf.var_bp
                )
            ELSE
                0.01 * (
                    vf.var_bp
                    - vf.realised_loss_bp
                )
        END
    ) AS total_quantile_loss

FROM var_forecasts AS vf

JOIN model_runs AS mr
    ON vf.run_id = mr.run_id

WHERE vf.run_id IN (2, 4, 7)

GROUP BY
    mr.run_id,
    mr.model_name

ORDER BY
    mr.run_id;


-- 2. EXCEEDANCE SEVERITY
-- Exceedance severity tracks how bad a VaR failure is when a breach occurrs.

SELECT
    mr.run_id,
    mr.model_name,

    COUNT(*) FILTER (
        WHERE vf.exceedance = TRUE
    ) AS exceedance_count,

    AVG(
        vf.realised_loss_bp - vf.var_bp
    ) FILTER (
        WHERE vf.exceedance = TRUE
    ) AS mean_exceedance_severity_bp,

    PERCENTILE_CONT(0.5)
    WITHIN GROUP (
        ORDER BY
            vf.realised_loss_bp - vf.var_bp
    ) FILTER (
        WHERE vf.exceedance = TRUE
    ) AS median_exceedance_severity_bp,

    MAX(
        vf.realised_loss_bp - vf.var_bp
    ) FILTER (
        WHERE vf.exceedance = TRUE
    ) AS maximum_exceedance_severity_bp,

    SUM(
        vf.realised_loss_bp - vf.var_bp
    ) FILTER (
        WHERE vf.exceedance = TRUE
    ) AS total_exceedance_severity_bp

FROM var_forecasts AS vf

JOIN model_runs AS mr
    ON vf.run_id = mr.run_id

WHERE vf.run_id IN (2, 4, 7)

GROUP BY
    mr.run_id,
    mr.model_name

ORDER BY
    mr.run_id;


-- 3. NON-OVERLAPPING BACKTEST SUMMARY
-- Summarises the 10 non-overlapping offsets for each model."Not rejected" means the statistical test did not reject the VaR model at the 5% significance level.


SELECT
    mr.run_id,
    mr.model_name,
    br.test_name,

    COUNT(*) AS offsets_tested,

    SUM(
        CASE
            WHEN br.rejected = FALSE
            THEN 1
            ELSE 0
        END
    ) AS offsets_not_rejected,

    SUM(
        CASE
            WHEN br.rejected = TRUE
            THEN 1
            ELSE 0
        END
    ) AS offsets_rejected,

    AVG(br.p_value) AS average_p_value,

    MIN(br.p_value) AS minimum_p_value,

    MAX(br.p_value) AS maximum_p_value

FROM backtest_results AS br

JOIN model_runs AS mr
    ON br.run_id = mr.run_id

WHERE br.run_id IN (2, 4, 7)

  AND br.sample_type = 'non_overlapping'

GROUP BY
    mr.run_id,
    mr.model_name,
    br.test_name

ORDER BY
    mr.run_id,
    br.test_name;


-- 4. SUBPERIOD ANALYSIS
-- Splits each model's forecast history into three approximately equal chronological periods.


WITH ranked_forecasts AS (

    SELECT
        vf.run_id,
        mr.model_name,
        vf.forecast_date,
        vf.var_bp,
        vf.realised_loss_bp,
        vf.exceedance,

        NTILE(3) OVER (
            PARTITION BY vf.run_id
            ORDER BY vf.forecast_date
        ) AS subperiod_number

    FROM var_forecasts AS vf

    JOIN model_runs AS mr
        ON vf.run_id = mr.run_id

    WHERE vf.run_id IN (2, 4, 7)
),

subperiod_data AS (

    SELECT
        *,

        CASE
            WHEN subperiod_number = 1
                THEN 'Early period'

            WHEN subperiod_number = 2
                THEN 'Middle period'

            WHEN subperiod_number = 3
                THEN 'Late period'
        END AS subperiod

    FROM ranked_forecasts
)

SELECT
    run_id,
    model_name,
    subperiod_number,
    subperiod,

    MIN(forecast_date) AS period_start,
    MAX(forecast_date) AS period_end,

    COUNT(*) AS forecast_count,

    COUNT(*) FILTER (
        WHERE exceedance = TRUE
    ) AS exceedance_count,

    AVG(
        exceedance::int
    ) AS exceedance_rate,

    AVG(var_bp) AS average_var_bp,

    AVG(
        CASE
            WHEN realised_loss_bp >= var_bp
            THEN
                0.99 * (
                    realised_loss_bp - var_bp
                )
            ELSE
                0.01 * (
                    var_bp - realised_loss_bp
                )
        END
    ) AS mean_quantile_loss,

    AVG(
        realised_loss_bp - var_bp
    ) FILTER (
        WHERE exceedance = TRUE
    ) AS mean_exceedance_severity_bp,

    MAX(
        realised_loss_bp - var_bp
    ) FILTER (
        WHERE exceedance = TRUE
    ) AS maximum_exceedance_severity_bp

FROM subperiod_data

GROUP BY
    run_id,
    model_name,
    subperiod_number,
    subperiod

ORDER BY
    run_id,
    subperiod_number;


-- 5. STRESS-REGIME ANALYSIS
-- Stress is defined as dates where the rolling 60-observation standard deviation of the 1Y funding spread change is in the highest 25% of the forecast sample.
-- This is an ex-post robustness classification used to compare model performance in high- and lower-volatility environments.


WITH rolling_volatility AS (

    SELECT
        date,

        STDDEV_SAMP(
            spread_change_bp
        ) OVER (
            ORDER BY date
            ROWS BETWEEN
                59 PRECEDING
                AND CURRENT ROW
        ) AS rolling_60d_vol_bp

    FROM funding_spreads

    WHERE tenor = '1Y'
      AND spread_change_bp IS NOT NULL
),


forecast_data AS (

    SELECT
        vf.run_id,
        mr.model_name,
        vf.forecast_date,
        vf.var_bp,
        vf.realised_loss_bp,
        vf.exceedance,
        rv.rolling_60d_vol_bp

    FROM var_forecasts AS vf

    JOIN model_runs AS mr
        ON vf.run_id = mr.run_id

    LEFT JOIN rolling_volatility AS rv
        ON vf.forecast_date = rv.date

    WHERE vf.run_id IN (2, 4, 7)
),


stress_threshold AS (

    SELECT

        PERCENTILE_CONT(0.75)
        WITHIN GROUP (
            ORDER BY rolling_60d_vol_bp
        ) AS volatility_threshold

    FROM (

        SELECT DISTINCT
            forecast_date,
            rolling_60d_vol_bp

        FROM forecast_data

        WHERE rolling_60d_vol_bp IS NOT NULL

    ) AS unique_dates
),


classified_data AS (

    SELECT
        fd.*,
        st.volatility_threshold,

        CASE

            WHEN fd.rolling_60d_vol_bp
                 >= st.volatility_threshold
            THEN 'Stress'

            ELSE 'Normal'

        END AS volatility_regime

    FROM forecast_data AS fd

    CROSS JOIN stress_threshold AS st

    WHERE fd.rolling_60d_vol_bp IS NOT NULL
)


SELECT
    run_id,
    model_name,
    volatility_regime,

    COUNT(*) AS forecast_count,

    COUNT(*) FILTER (
        WHERE exceedance = TRUE
    ) AS exceedance_count,

    AVG(
        exceedance::int
    ) AS exceedance_rate,

    AVG(
        var_bp
    ) AS average_var_bp,

    AVG(
        rolling_60d_vol_bp
    ) AS average_rolling_volatility_bp,

    AVG(
        CASE

            WHEN realised_loss_bp >= var_bp

            THEN
                0.99 * (
                    realised_loss_bp
                    - var_bp
                )

            ELSE
                0.01 * (
                    var_bp
                    - realised_loss_bp
                )

        END
    ) AS mean_quantile_loss,

    AVG(
        realised_loss_bp - var_bp
    ) FILTER (
        WHERE exceedance = TRUE
    ) AS mean_exceedance_severity_bp,

    MAX(
        realised_loss_bp - var_bp
    ) FILTER (
        WHERE exceedance = TRUE
    ) AS maximum_exceedance_severity_bp,

    MAX(
        volatility_threshold
    ) AS stress_volatility_threshold_bp

FROM classified_data

GROUP BY
    run_id,
    model_name,
    volatility_regime

ORDER BY
    run_id,
    volatility_regime;


-- 6. CONSOLIDATED 1Y ADVANCED EVALUATION SUMMARY
-- Combines the main headline, quantile-loss, severity, non-overlapping, and stress-regime metrics.


WITH base_summary AS (

    SELECT
        vf.run_id,
        mr.model_name,

        COUNT(*) AS forecast_count,

        COUNT(*) FILTER (
            WHERE vf.exceedance = TRUE
        ) AS exceedance_count,

        AVG(
            vf.exceedance::int
        ) AS exceedance_rate,

        AVG(
            vf.var_bp
        ) AS average_var_bp,

        AVG(
            CASE
                WHEN vf.realised_loss_bp >= vf.var_bp
                THEN
                    0.99 * (
                        vf.realised_loss_bp - vf.var_bp
                    )
                ELSE
                    0.01 * (
                        vf.var_bp - vf.realised_loss_bp
                    )
            END
        ) AS mean_quantile_loss,

        AVG(
            vf.realised_loss_bp - vf.var_bp
        ) FILTER (
            WHERE vf.exceedance = TRUE
        ) AS mean_exceedance_severity_bp,

        MAX(
            vf.realised_loss_bp - vf.var_bp
        ) FILTER (
            WHERE vf.exceedance = TRUE
        ) AS maximum_exceedance_severity_bp

    FROM var_forecasts AS vf

    JOIN model_runs AS mr
        ON vf.run_id = mr.run_id

    WHERE vf.run_id IN (2, 4, 7)

    GROUP BY
        vf.run_id,
        mr.model_name
),


nonoverlap_summary AS (

    SELECT
        run_id,

        COUNT(*) FILTER (
            WHERE test_name = 'Kupiec unconditional coverage'
              AND rejected = FALSE
        ) AS kupiec_offsets_not_rejected,

        COUNT(*) FILTER (
            WHERE test_name = 'Christoffersen independence'
              AND rejected = FALSE
        ) AS independence_offsets_not_rejected,

        COUNT(*) FILTER (
            WHERE test_name = 'Conditional coverage'
              AND rejected = FALSE
        ) AS conditional_offsets_not_rejected

    FROM backtest_results

    WHERE run_id IN (2, 4, 7)
      AND sample_type = 'non_overlapping'

    GROUP BY run_id
),


rolling_volatility AS (

    SELECT
        date,

        STDDEV_SAMP(
            spread_change_bp
        ) OVER (
            ORDER BY date
            ROWS BETWEEN
                59 PRECEDING
                AND CURRENT ROW
        ) AS rolling_60d_vol_bp

    FROM funding_spreads

    WHERE tenor = '1Y'
      AND spread_change_bp IS NOT NULL
),


forecast_with_volatility AS (

    SELECT
        vf.run_id,
        vf.forecast_date,
        vf.var_bp,
        vf.realised_loss_bp,
        vf.exceedance,
        rv.rolling_60d_vol_bp

    FROM var_forecasts AS vf

    LEFT JOIN rolling_volatility AS rv
        ON vf.forecast_date = rv.date

    WHERE vf.run_id IN (2, 4, 7)
),


stress_threshold AS (

    SELECT

        PERCENTILE_CONT(0.75)
        WITHIN GROUP (
            ORDER BY rolling_60d_vol_bp
        ) AS volatility_threshold

    FROM (

        SELECT DISTINCT
            forecast_date,
            rolling_60d_vol_bp

        FROM forecast_with_volatility

        WHERE rolling_60d_vol_bp IS NOT NULL

    ) AS unique_dates
),


stress_summary AS (

    SELECT
        fwv.run_id,

        AVG(
            fwv.exceedance::int
        ) FILTER (
            WHERE fwv.rolling_60d_vol_bp
                  < st.volatility_threshold
        ) AS normal_exceedance_rate,

        AVG(
            fwv.exceedance::int
        ) FILTER (
            WHERE fwv.rolling_60d_vol_bp
                  >= st.volatility_threshold
        ) AS stress_exceedance_rate,

        AVG(
            CASE
                WHEN fwv.realised_loss_bp >= fwv.var_bp
                THEN
                    0.99 * (
                        fwv.realised_loss_bp - fwv.var_bp
                    )
                ELSE
                    0.01 * (
                        fwv.var_bp - fwv.realised_loss_bp
                    )
            END
        ) FILTER (
            WHERE fwv.rolling_60d_vol_bp
                  < st.volatility_threshold
        ) AS normal_quantile_loss,

        AVG(
            CASE
                WHEN fwv.realised_loss_bp >= fwv.var_bp
                THEN
                    0.99 * (
                        fwv.realised_loss_bp - fwv.var_bp
                    )
                ELSE
                    0.01 * (
                        fwv.var_bp - fwv.realised_loss_bp
                    )
            END
        ) FILTER (
            WHERE fwv.rolling_60d_vol_bp
                  >= st.volatility_threshold
        ) AS stress_quantile_loss

    FROM forecast_with_volatility AS fwv

    CROSS JOIN stress_threshold AS st

    GROUP BY
        fwv.run_id
)


SELECT
    bs.run_id,
    bs.model_name,

    bs.forecast_count,
    bs.exceedance_count,

    ROUND(
        bs.exceedance_rate::numeric * 100,
        4
    ) AS exceedance_rate_percent,

    ROUND(
        bs.average_var_bp::numeric,
        4
    ) AS average_var_bp,

    ROUND(
        bs.mean_quantile_loss::numeric,
        6
    ) AS mean_quantile_loss,

    ROUND(
        bs.mean_exceedance_severity_bp::numeric,
        4
    ) AS mean_exceedance_severity_bp,

    ROUND(
        bs.maximum_exceedance_severity_bp::numeric,
        4
    ) AS maximum_exceedance_severity_bp,

    ns.kupiec_offsets_not_rejected,
    ns.independence_offsets_not_rejected,
    ns.conditional_offsets_not_rejected,

    ROUND(
        ss.normal_exceedance_rate::numeric * 100,
        4
    ) AS normal_exceedance_rate_percent,

    ROUND(
        ss.stress_exceedance_rate::numeric * 100,
        4
    ) AS stress_exceedance_rate_percent,

    ROUND(
        ss.normal_quantile_loss::numeric,
        6
    ) AS normal_quantile_loss,

    ROUND(
        ss.stress_quantile_loss::numeric,
        6
    ) AS stress_quantile_loss

FROM base_summary AS bs

LEFT JOIN nonoverlap_summary AS ns
    ON bs.run_id = ns.run_id

LEFT JOIN stress_summary AS ss
    ON bs.run_id = ss.run_id

ORDER BY
    bs.run_id;


-- 7. FHS SEED ROBUSTNESS
-- Compares the production FHS result across five
-- Monte Carlo random seeds.


SELECT
    mr.random_seed,
    mr.run_id,

    COUNT(vf.forecast_id) AS forecast_count,

    COUNT(*) FILTER (
        WHERE vf.exceedance = TRUE
    ) AS exceedance_count,

    ROUND(
        AVG(vf.exceedance::int)::numeric * 100,
        4
    ) AS exceedance_rate_percent,

    ROUND(
        AVG(vf.var_bp)::numeric,
        6
    ) AS average_var_bp,

    ROUND(
        MAX(vf.var_bp)::numeric,
        6
    ) AS maximum_var_bp,

    ROUND(
        AVG(
            CASE
                WHEN vf.realised_loss_bp >= vf.var_bp
                THEN
                    0.99 * (
                        vf.realised_loss_bp - vf.var_bp
                    )
                ELSE
                    0.01 * (
                        vf.var_bp - vf.realised_loss_bp
                    )
            END
        )::numeric,
        6
    ) AS mean_quantile_loss

FROM model_runs AS mr

JOIN var_forecasts AS vf
    ON mr.run_id = vf.run_id

WHERE mr.run_id IN (
    2,
    9,
    10,
    11,
    12
)

GROUP BY
    mr.random_seed,
    mr.run_id

ORDER BY
    mr.random_seed;