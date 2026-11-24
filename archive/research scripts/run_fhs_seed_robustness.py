import pandas as pd

from sqlalchemy import text

from src.database import get_database_engine
from src.fhs_model import (
    prepare_fhs_model_data,
    run_rolling_fhs,
)


# =========================================================
# 1. CONFIGURATION
# =========================================================

MODEL_NAME = "FHS_AR3_GARCH11_T"

TENOR = "1Y"

WINDOW_SIZE = 750
FORECAST_HORIZON = 10
CONFIDENCE_LEVEL = 0.99
N_SIMULATIONS = 10_000

SEEDS = [
    42,
    123,
    777,
    999,
    2024,
]

PROGRESS_INTERVAL = 25


# =========================================================
# 2. HELPER:
#    STANDARDISE FHS RESULT COLUMN NAMES
# =========================================================

def standardise_fhs_result_columns(results):
    """
    Standardise the output column names returned by
    run_rolling_fhs() so the seed-robustness pipeline
    can use a common structure.
    """

    if not isinstance(results, pd.DataFrame):
        results = pd.DataFrame(results)

    if results.empty:
        raise ValueError(
            "run_rolling_fhs returned an empty DataFrame."
        )

    print(
        "\nFHS result columns returned:"
    )

    print(
        results.columns.tolist()
    )

    # -----------------------------------------------------
    # Known possible names
    # -----------------------------------------------------

    aliases = {

        "forecast_date": [
            "forecast_date",
            "date",
        ],

        "var_bp": [
            "var_bp",
            "fhs_var_bp",
            "fhs_var_99_bp",
            "fhs_var_10d_99_bp",
            "var_99_bp",
            "var_10d_99_bp",
            "VaR_99",
            "VaR_99_bp",
        ],

        "realised_loss_bp": [
            "realised_loss_bp",
            "realised_10d_loss_bp",
            "realized_loss_bp",
            "realized_10d_loss_bp",
        ],

        "exceedance": [
            "exceedance",
            "exceedance_flag",
            "breach",
            "violation",
        ],
    }


    # -----------------------------------------------------
    # First try exact aliases
    # -----------------------------------------------------

    rename_map = {}

    for target_column, possible_names in aliases.items():

        if target_column in results.columns:
            continue

        match = next(
            (
                column
                for column in possible_names
                if column in results.columns
            ),
            None,
        )

        if match is not None:
            rename_map[match] = target_column


    if rename_map:

        results = results.rename(
            columns=rename_map
        )


    # -----------------------------------------------------
    # Fuzzy fallback:
    # useful if the existing FHS module uses a slightly
    # different descriptive column name.
    # -----------------------------------------------------

    columns = list(results.columns)


    if "forecast_date" not in results.columns:

        date_candidates = [
            column
            for column in columns
            if "date" in str(column).lower()
        ]

        if len(date_candidates) == 1:

            results = results.rename(
                columns={
                    date_candidates[0]:
                        "forecast_date"
                }
            )


    if "var_bp" not in results.columns:

        var_candidates = [
            column
            for column in results.columns
            if (
                "var" in str(column).lower()
                and "variance"
                not in str(column).lower()
            )
        ]

        if len(var_candidates) == 1:

            results = results.rename(
                columns={
                    var_candidates[0]:
                        "var_bp"
                }
            )


    if "realised_loss_bp" not in results.columns:

        realised_candidates = [
            column
            for column in results.columns
            if (
                (
                    "realised"
                    in str(column).lower()
                    or
                    "realized"
                    in str(column).lower()
                )
                and
                "loss"
                in str(column).lower()
            )
        ]

        if len(realised_candidates) == 1:

            results = results.rename(
                columns={
                    realised_candidates[0]:
                        "realised_loss_bp"
                }
            )


    if "exceedance" not in results.columns:

        exceedance_candidates = [
            column
            for column in results.columns
            if (
                "exceed"
                in str(column).lower()
                or
                "breach"
                in str(column).lower()
                or
                "violation"
                in str(column).lower()
            )
        ]

        if len(exceedance_candidates) == 1:

            results = results.rename(
                columns={
                    exceedance_candidates[0]:
                        "exceedance"
                }
            )


    # -----------------------------------------------------
    # Validate required columns
    # -----------------------------------------------------

    required_columns = [
        "forecast_date",
        "var_bp",
        "realised_loss_bp",
        "exceedance",
    ]

    missing_columns = [
        column
        for column in required_columns
        if column not in results.columns
    ]

    if missing_columns:

        raise ValueError(
            "Could not standardise the FHS output. "
            f"Missing columns: {missing_columns}. "
            f"Available columns: "
            f"{results.columns.tolist()}"
        )


    print(
        "\nStandardised result columns:"
    )

    print(
        results.columns.tolist()
    )


    return results


# =========================================================
# 3. START PIPELINE
# =========================================================

print("\n========================================")
print("FHS SEED ROBUSTNESS")
print("========================================")

print(f"Model: {MODEL_NAME}")
print(f"Tenor: {TENOR}")
print(f"Window: {WINDOW_SIZE}")
print(f"Horizon: {FORECAST_HORIZON}")
print(f"Confidence: {CONFIDENCE_LEVEL:.2%}")
print(f"Simulations: {N_SIMULATIONS:,}")
print(f"Seeds: {SEEDS}")


# =========================================================
# 4. CONNECT TO POSTGRESQL
# =========================================================

engine = get_database_engine()

print(
    "\nConnected to PostgreSQL."
)


# =========================================================
# 5. READ FUNDING-SPREAD DATA
# =========================================================

funding_query = text(
    """
    SELECT
        date,
        spread_change_bp,
        realised_10d_loss_bp
    FROM funding_spreads
    WHERE tenor = :tenor
    ORDER BY date
    """
)


with engine.connect() as connection:

    funding_data = pd.read_sql(
        funding_query,
        connection,
        params={
            "tenor": TENOR
        },
    )


if funding_data.empty:

    raise ValueError(
        "No funding-spread data found."
    )


model_data = prepare_fhs_model_data(
    funding_data
)


print(
    f"Model observations: "
    f"{len(model_data):,}"
)


# =========================================================
# 6. CALCULATE EXPECTED NUMBER OF FORECASTS
# =========================================================

valid_forecast_indices = [
    index
    for index in range(
        WINDOW_SIZE,
        len(model_data),
    )
    if pd.notna(
        model_data.loc[
            index,
            "realised_10d_loss_bp",
        ]
    )
]


EXPECTED_FORECASTS = len(
    valid_forecast_indices
)


print(
    f"Expected forecasts per seed: "
    f"{EXPECTED_FORECASTS:,}"
)


# =========================================================
# 7. RUN EACH SEED
# =========================================================

completed_runs = []


for seed in SEEDS:

    print("\n========================================")
    print(f"CHECKING SEED {seed}")
    print("========================================")


    # -----------------------------------------------------
    # 7A. Look for an existing completed run
    # -----------------------------------------------------

    existing_query = text(
        """
        SELECT
            mr.run_id,
            mr.status,
            COUNT(vf.forecast_id) AS forecast_count

        FROM model_runs AS mr

        LEFT JOIN var_forecasts AS vf
            ON mr.run_id = vf.run_id

        WHERE mr.model_name = :model_name
          AND mr.tenor = :tenor
          AND mr.window_size = :window_size
          AND mr.horizon_days = :horizon_days
          AND mr.confidence_level = :confidence_level
          AND mr.simulations = :simulations
          AND mr.random_seed = :random_seed
          AND mr.status IN (
              'completed',
              'completed_with_warnings'
          )

        GROUP BY
            mr.run_id,
            mr.status

        ORDER BY
            mr.run_id DESC

        LIMIT 1
        """
    )


    with engine.connect() as connection:

        existing = (
            connection.execute(
                existing_query,
                {
                    "model_name":
                        MODEL_NAME,

                    "tenor":
                        TENOR,

                    "window_size":
                        WINDOW_SIZE,

                    "horizon_days":
                        FORECAST_HORIZON,

                    "confidence_level":
                        CONFIDENCE_LEVEL,

                    "simulations":
                        N_SIMULATIONS,

                    "random_seed":
                        seed,
                },
            )
            .mappings()
            .first()
        )


    if (
        existing is not None
        and existing["forecast_count"]
        == EXPECTED_FORECASTS
    ):

        run_id = existing["run_id"]

        print(
            f"Seed {seed} already has "
            "a complete production run."
        )

        print(
            f"Reusing run ID: {run_id}"
        )

        completed_runs.append(
            {
                "seed": seed,
                "run_id": run_id,
            }
        )

        continue


    # -----------------------------------------------------
    # 7B. Mark any previous empty 'running' run as failed
    #
    # This cleans up the run left by the earlier
    # KeyError crash.
    # -----------------------------------------------------

    cleanup_query = text(
        """
        UPDATE model_runs AS mr

        SET status = 'failed'

        WHERE mr.model_name = :model_name
          AND mr.tenor = :tenor
          AND mr.window_size = :window_size
          AND mr.horizon_days = :horizon_days
          AND mr.confidence_level = :confidence_level
          AND mr.simulations = :simulations
          AND mr.random_seed = :random_seed
          AND mr.status = 'running'

          AND NOT EXISTS (

              SELECT 1

              FROM var_forecasts AS vf

              WHERE vf.run_id = mr.run_id
          )
        """
    )


    with engine.begin() as connection:

        cleanup_result = connection.execute(
            cleanup_query,
            {
                "model_name":
                    MODEL_NAME,

                "tenor":
                    TENOR,

                "window_size":
                    WINDOW_SIZE,

                "horizon_days":
                    FORECAST_HORIZON,

                "confidence_level":
                    CONFIDENCE_LEVEL,

                "simulations":
                    N_SIMULATIONS,

                "random_seed":
                    seed,
            },
        )


    if cleanup_result.rowcount > 0:

        print(
            f"Marked "
            f"{cleanup_result.rowcount} "
            f"incomplete run(s) for seed "
            f"{seed} as failed."
        )


    # -----------------------------------------------------
    # 7C. Create new model run
    # -----------------------------------------------------

    print(
        f"No complete run found "
        f"for seed {seed}."
    )

    print(
        "Creating new model run..."
    )


    insert_run = text(
        """
        INSERT INTO model_runs (
            model_name,
            tenor,
            window_size,
            horizon_days,
            confidence_level,
            simulations,
            random_seed,
            status
        )

        VALUES (
            :model_name,
            :tenor,
            :window_size,
            :horizon_days,
            :confidence_level,
            :simulations,
            :random_seed,
            'running'
        )

        RETURNING run_id
        """
    )


    with engine.begin() as connection:

        run_id = (
            connection.execute(
                insert_run,
                {
                    "model_name":
                        MODEL_NAME,

                    "tenor":
                        TENOR,

                    "window_size":
                        WINDOW_SIZE,

                    "horizon_days":
                        FORECAST_HORIZON,

                    "confidence_level":
                        CONFIDENCE_LEVEL,

                    "simulations":
                        N_SIMULATIONS,

                    "random_seed":
                        seed,
                },
            )
            .scalar_one()
        )


    print(
        f"Created run ID: {run_id}"
    )


    # -----------------------------------------------------
    # 7D. Run FHS and process output
    # -----------------------------------------------------

    try:

        results = run_rolling_fhs(
            data=model_data,
            window_size=WINDOW_SIZE,
            horizon=FORECAST_HORIZON,
            confidence_level=CONFIDENCE_LEVEL,
            n_simulations=N_SIMULATIONS,
            base_seed=seed,
            max_forecasts=None,
            progress_interval=PROGRESS_INTERVAL,
        )


        # ---------------------------------------------
        # IMPORTANT FIX:
        # standardise whatever column names the
        # existing FHS module returns.
        # ---------------------------------------------

        results = (
            standardise_fhs_result_columns(
                results
            )
        )


        # ---------------------------------------------
        # Separate successful / failed forecasts
        # ---------------------------------------------

        successful = (
            results[
                results["var_bp"].notna()
            ]
            .copy()
        )


        failed = (
            results[
                results["var_bp"].isna()
            ]
            .copy()
        )


        print(
            f"\nSuccessful forecasts: "
            f"{len(successful):,}"
        )

        print(
            f"Failed forecasts: "
            f"{len(failed):,}"
        )


        if successful.empty:

            raise ValueError(
                f"Seed {seed} produced "
                "no successful forecasts."
            )


        # ---------------------------------------------
        # Validate expected forecast count
        # ---------------------------------------------

        if len(successful) != EXPECTED_FORECASTS:

            print(
                "WARNING:"
            )

            print(
                f"Expected "
                f"{EXPECTED_FORECASTS:,} "
                f"forecasts but received "
                f"{len(successful):,} "
                f"successful forecasts."
            )


        # ---------------------------------------------
        # Prepare forecasts for PostgreSQL
        # ---------------------------------------------

        database_forecasts = successful[
            [
                "forecast_date",
                "var_bp",
                "realised_loss_bp",
                "exceedance",
            ]
        ].copy()


        database_forecasts[
            "run_id"
        ] = run_id


        database_forecasts[
            "forecast_date"
        ] = pd.to_datetime(
            database_forecasts[
                "forecast_date"
            ]
        )


        database_forecasts[
            "exceedance"
        ] = (
            database_forecasts[
                "exceedance"
            ]
            .astype(int)
            .astype(bool)
        )


        database_forecasts = (
            database_forecasts[
                [
                    "run_id",
                    "forecast_date",
                    "var_bp",
                    "realised_loss_bp",
                    "exceedance",
                ]
            ]
        )


        # ---------------------------------------------
        # Store forecasts
        # ---------------------------------------------

        print(
            "\nWriting forecasts "
            "to PostgreSQL..."
        )


        with engine.begin() as connection:

            database_forecasts.to_sql(
                name="var_forecasts",
                con=connection,
                if_exists="append",
                index=False,
            )


        # ---------------------------------------------
        # Determine final status
        # ---------------------------------------------

        if len(failed) > 0:

            final_status = (
                "completed_with_warnings"
            )

        else:

            final_status = "completed"


        # ---------------------------------------------
        # Update model run
        # ---------------------------------------------

        with engine.begin() as connection:

            connection.execute(
                text(
                    """
                    UPDATE model_runs
                    SET status = :status
                    WHERE run_id = :run_id
                    """
                ),
                {
                    "status":
                        final_status,

                    "run_id":
                        run_id,
                },
            )


        # ---------------------------------------------
        # Verify stored count
        # ---------------------------------------------

        with engine.connect() as connection:

            stored_count = (
                connection.execute(
                    text(
                        """
                        SELECT COUNT(*)

                        FROM var_forecasts

                        WHERE run_id = :run_id
                        """
                    ),
                    {
                        "run_id":
                            run_id
                    },
                )
                .scalar_one()
            )


        print(
            f"Stored forecasts: "
            f"{stored_count:,}"
        )


        if stored_count != len(successful):

            raise ValueError(
                f"Forecast-count mismatch "
                f"for seed {seed}. "
                f"Calculated "
                f"{len(successful):,}, "
                f"stored "
                f"{stored_count:,}."
            )


        # ---------------------------------------------
        # Seed summary
        # ---------------------------------------------

        number_of_exceedances = int(
            successful[
                "exceedance"
            ].sum()
        )


        exceedance_rate = float(
            successful[
                "exceedance"
            ].mean()
        )


        average_var = float(
            successful[
                "var_bp"
            ].mean()
        )


        print("\n----------------------------------------")
        print(f"SEED {seed} SUMMARY")
        print("----------------------------------------")

        print(
            f"Run ID: {run_id}"
        )

        print(
            f"Forecasts: "
            f"{len(successful):,}"
        )

        print(
            f"Exceedances: "
            f"{number_of_exceedances}"
        )

        print(
            f"Exceedance rate: "
            f"{exceedance_rate:.4%}"
        )

        print(
            f"Average VaR: "
            f"{average_var:.4f} bp"
        )

        print(
            f"Status: "
            f"{final_status}"
        )


        completed_runs.append(
            {
                "seed": seed,
                "run_id": run_id,
            }
        )


    # -----------------------------------------------------
    # 7E. If anything fails after the run was created,
    #     mark the model run as failed.
    # -----------------------------------------------------

    except Exception:

        with engine.begin() as connection:

            connection.execute(
                text(
                    """
                    UPDATE model_runs

                    SET status = 'failed'

                    WHERE run_id = :run_id
                      AND status = 'running'
                    """
                ),
                {
                    "run_id":
                        run_id
                },
            )

        raise


# =========================================================
# 8. FINAL SUMMARY
# =========================================================

print("\n========================================")
print("FHS SEED ROBUSTNESS COMPLETE")
print("========================================")


for item in completed_runs:

    print(
        f"Seed "
        f"{item['seed']}: "
        f"run_id="
        f"{item['run_id']}"
    )


print(
    "\nAll requested seed runs "
    "have been processed."
)