-- =========================================================
-- MULTI-TENOR ADVANCED VaR EVALUATION
--
-- Canonical production runs:
--
--           FHS   Parametric   GJR
-- 6M         14       18        22
-- 1Y          2        4         7
-- 2Y         15       19        23
-- 5Y         16       20        24
--
-- =========================================================


WITH production_runs AS (

    SELECT
        run_id,
        model_name,
        tenor

    FROM model_runs

    WHERE run_id IN (
        14, 18, 22,
         2,  4,  7,
        15, 19, 23,
        16, 20, 24
    )
),


-- =========================================================
-- 1. HEADLINE FORECAST PERFORMANCE
-- =========================================================

base_summary AS (

    SELECT
        vf.run_id,
        pr.tenor,
        pr.model_name,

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

        MAX(
            vf.var_bp
        ) AS maximum_var_bp,


        -- Quantile / pinball loss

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


        -- Exceedance severity

        AVG(
            vf.realised_loss_bp
            - vf.var_bp
        ) FILTER (
            WHERE vf.exceedance = TRUE
        ) AS mean_exceedance_severity_bp,

        MAX(
            vf.realised_loss_bp
            - vf.var_bp
        ) FILTER (
            WHERE vf.exceedance = TRUE
        ) AS maximum_exceedance_severity_bp

    FROM var_forecasts AS vf

    JOIN production_runs AS pr
        ON vf.run_id = pr.run_id

    GROUP BY
        vf.run_id,
        pr.tenor,
        pr.model_name
),


-- =========================================================
-- 2. OVERLAPPING BACKTESTS
-- =========================================================

overlapping_summary AS (

    SELECT
        br.run_id,

        MAX(br.p_value) FILTER (
            WHERE br.test_name =
                'Kupiec unconditional coverage'
        ) AS kupiec_p_value,

        BOOL_OR(br.rejected) FILTER (
            WHERE br.test_name =
                'Kupiec unconditional coverage'
        ) AS kupiec_rejected,


        MAX(br.p_value) FILTER (
            WHERE br.test_name =
                'Christoffersen independence'
        ) AS independence_p_value,

        BOOL_OR(br.rejected) FILTER (
            WHERE br.test_name =
                'Christoffersen independence'
        ) AS independence_rejected,


        MAX(br.p_value) FILTER (
            WHERE br.test_name =
                'Conditional coverage'
        ) AS conditional_p_value,

        BOOL_OR(br.rejected) FILTER (
            WHERE br.test_name =
                'Conditional coverage'
        ) AS conditional_rejected

    FROM backtest_results AS br

    WHERE br.run_id IN (
        14, 18, 22,
         2,  4,  7,
        15, 19, 23,
        16, 20, 24
    )

      AND br.sample_type = 'overlapping'

    GROUP BY
        br.run_id
),


-- =========================================================
-- 3. NON-OVERLAPPING BACKTEST SUMMARY
-- =========================================================

nonoverlap_summary AS (

    SELECT
        br.run_id,

        COUNT(*) FILTER (
            WHERE br.test_name =
                'Kupiec unconditional coverage'
              AND br.rejected = FALSE
        ) AS kupiec_offsets_not_rejected,

        COUNT(*) FILTER (
            WHERE br.test_name =
                'Christoffersen independence'
              AND br.rejected = FALSE
        ) AS independence_offsets_not_rejected,

        COUNT(*) FILTER (
            WHERE br.test_name =
                'Conditional coverage'
              AND br.rejected = FALSE
        ) AS conditional_offsets_not_rejected

    FROM backtest_results AS br

    WHERE br.run_id IN (
        14, 18, 22,
         2,  4,  7,
        15, 19, 23,
        16, 20, 24
    )

      AND br.sample_type = 'non_overlapping'

    GROUP BY
        br.run_id
),


-- =========================================================
-- 4. ROLLING VOLATILITY FOR EACH TENOR
-- =========================================================

rolling_volatility AS (

    SELECT
        tenor,
        date,

        STDDEV_SAMP(
            spread_change_bp
        ) OVER (
            PARTITION BY tenor
            ORDER BY date
            ROWS BETWEEN
                59 PRECEDING
                AND CURRENT ROW
        ) AS rolling_60d_vol_bp

    FROM funding_spreads

    WHERE tenor IN (
        '6M',
        '1Y',
        '2Y',
        '5Y'
    )

      AND spread_change_bp IS NOT NULL
),


-- =========================================================
-- 5. JOIN FORECASTS TO TENOR-SPECIFIC VOLATILITY
-- =========================================================

forecast_with_volatility AS (

    SELECT
        vf.run_id,
        pr.tenor,
        pr.model_name,
        vf.forecast_date,
        vf.var_bp,
        vf.realised_loss_bp,
        vf.exceedance,
        rv.rolling_60d_vol_bp

    FROM var_forecasts AS vf

    JOIN production_runs AS pr
        ON vf.run_id = pr.run_id

    LEFT JOIN rolling_volatility AS rv
        ON pr.tenor = rv.tenor
       AND vf.forecast_date = rv.date
),


-- =========================================================
-- 6. TENOR-SPECIFIC STRESS THRESHOLD
--
-- Highest 25% of rolling volatility for each tenor
-- is classified as Stress.
-- =========================================================

unique_forecast_volatility AS (

    SELECT DISTINCT
        tenor,
        forecast_date,
        rolling_60d_vol_bp

    FROM forecast_with_volatility

    WHERE rolling_60d_vol_bp IS NOT NULL
),


stress_threshold AS (

    SELECT
        tenor,

        PERCENTILE_CONT(0.75)
        WITHIN GROUP (
            ORDER BY rolling_60d_vol_bp
        ) AS volatility_threshold

    FROM unique_forecast_volatility

    GROUP BY tenor
),


-- =========================================================
-- 7. NORMAL VS STRESS PERFORMANCE
-- =========================================================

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

                WHEN fwv.realised_loss_bp
                     >= fwv.var_bp

                THEN
                    0.99 * (
                        fwv.realised_loss_bp
                        - fwv.var_bp
                    )

                ELSE
                    0.01 * (
                        fwv.var_bp
                        - fwv.realised_loss_bp
                    )

            END
        ) FILTER (
            WHERE fwv.rolling_60d_vol_bp
                  < st.volatility_threshold
        ) AS normal_quantile_loss,


        AVG(
            CASE

                WHEN fwv.realised_loss_bp
                     >= fwv.var_bp

                THEN
                    0.99 * (
                        fwv.realised_loss_bp
                        - fwv.var_bp
                    )

                ELSE
                    0.01 * (
                        fwv.var_bp
                        - fwv.realised_loss_bp
                    )

            END
        ) FILTER (
            WHERE fwv.rolling_60d_vol_bp
                  >= st.volatility_threshold
        ) AS stress_quantile_loss

    FROM forecast_with_volatility AS fwv

    JOIN stress_threshold AS st
        ON fwv.tenor = st.tenor

    GROUP BY
        fwv.run_id
)


-- =========================================================
-- 8. FINAL MULTI-TENOR COMPARISON
-- =========================================================

SELECT
    bs.run_id,
    bs.tenor,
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
        bs.maximum_var_bp::numeric,
        4
    ) AS maximum_var_bp,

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


    -- Overlapping tests

    os.kupiec_p_value,
    os.kupiec_rejected,

    os.independence_p_value,
    os.independence_rejected,

    os.conditional_p_value,
    os.conditional_rejected,


    -- Non-overlapping tests

    ns.kupiec_offsets_not_rejected,
    ns.independence_offsets_not_rejected,
    ns.conditional_offsets_not_rejected,


    -- Stress analysis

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

LEFT JOIN overlapping_summary AS os
    ON bs.run_id = os.run_id

LEFT JOIN nonoverlap_summary AS ns
    ON bs.run_id = ns.run_id

LEFT JOIN stress_summary AS ss
    ON bs.run_id = ss.run_id


ORDER BY

    CASE bs.tenor
        WHEN '6M' THEN 1
        WHEN '1Y' THEN 2
        WHEN '2Y' THEN 3
        WHEN '5Y' THEN 4
    END,

    CASE bs.model_name
        WHEN 'FHS_AR3_GARCH11_T' THEN 1
        WHEN 'PARAMETRIC_AR3_GARCH11_T' THEN 2
        WHEN 'AR3_GJR_GARCH11_T' THEN 3
    END;