import sys
import pandas as pd

from sqlalchemy import text

from src.database import get_database_engine
from src.fhs_model import (
    prepare_fhs_model_data,
    run_rolling_fhs,
)


# ---------------------------------------------------------
# 1. Model settings
# ---------------------------------------------------------

if len(sys.argv) > 1:
    TENOR = sys.argv[1]
else:
    TENOR = "1Y"

WINDOW_SIZE = 750
FORECAST_HORIZON = 10
CONFIDENCE_LEVEL = 0.99

FINAL_SIMULATIONS = 10_000
RANDOM_SEED = 42


# ---------------------------------------------------------
# 2. Test mode
# ---------------------------------------------------------
#
# Keep this True for the first run.
#
# Test mode:
#     20 forecasts
#     1,000 simulations each
#
# Full mode:
#     2,523 forecasts
#     10,000 simulations each
#
# ---------------------------------------------------------

TEST_MODE = False


if TEST_MODE:
    N_SIMULATIONS = 1_000
    MAX_FORECASTS = 20
    PROGRESS_INTERVAL = 5
    RUN_STATUS = "test"
else:
    N_SIMULATIONS = FINAL_SIMULATIONS
    MAX_FORECASTS = None
    PROGRESS_INTERVAL = 25
    RUN_STATUS = "running"


print("\n========================================")
print("FHS MODEL PIPELINE")
print("========================================")

print(f"Test mode: {TEST_MODE}")
print(f"Tenor: {TENOR}")
print(f"Window size: {WINDOW_SIZE}")
print(f"Forecast horizon: {FORECAST_HORIZON}")
print(f"Confidence level: {CONFIDENCE_LEVEL:.2%}")
print(f"Simulations: {N_SIMULATIONS:,}")

if MAX_FORECASTS is not None:
    print(f"Maximum forecasts: {MAX_FORECASTS}")


# ---------------------------------------------------------
# 3. Connect to PostgreSQL
# ---------------------------------------------------------

print("\nConnecting to PostgreSQL...")

engine = get_database_engine()

print("Database connection created.")


# ---------------------------------------------------------
# 4. Read funding-spread data from PostgreSQL
# ---------------------------------------------------------

print(
    f"\nReading {TENOR} funding-spread data "
    "from PostgreSQL..."
)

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


print(
    f"Rows read from PostgreSQL: "
    f"{len(funding_data):,}"
)


if funding_data.empty:
    raise ValueError(
        "No funding-spread data was found "
        "in PostgreSQL."
    )


# ---------------------------------------------------------
# 5. Prepare modelling data
# ---------------------------------------------------------

print("\nPreparing FHS modelling data...")

model_data = prepare_fhs_model_data(
    funding_data
)

print(
    f"Model observations: "
    f"{len(model_data):,}"
)

print(
    "Model start date:",
    model_data["date"].min(),
)

print(
    "Model end date:",
    model_data["date"].max(),
)


# ---------------------------------------------------------
# 6. Create model run record
# ---------------------------------------------------------

print(
    "\nCreating model run record "
    "in PostgreSQL..."
)

model_name = "FHS_AR3_GARCH11_T"


insert_run_query = text(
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
        :status
    )
    RETURNING run_id
    """
)


with engine.begin() as connection:

    result = connection.execute(
        insert_run_query,
        {
            "model_name": model_name,
            "tenor": TENOR,
            "window_size": WINDOW_SIZE,
            "horizon_days": FORECAST_HORIZON,
            "confidence_level": CONFIDENCE_LEVEL,
            "simulations": N_SIMULATIONS,
            "random_seed": RANDOM_SEED,
            "status": RUN_STATUS,
        },
    )

    run_id = result.scalar_one()


print(
    f"Created model run ID: {run_id}"
)


# ---------------------------------------------------------
# 7. Run rolling FHS model
# ---------------------------------------------------------

print("\nRunning FHS model...")

try:

    fhs_results = run_rolling_fhs(
        data=model_data,
        window_size=WINDOW_SIZE,
        horizon=FORECAST_HORIZON,
        confidence_level=CONFIDENCE_LEVEL,
        n_simulations=N_SIMULATIONS,
        base_seed=RANDOM_SEED,
        max_forecasts=MAX_FORECASTS,
        progress_interval=PROGRESS_INTERVAL,
    )

except Exception:

    # Mark the model run as failed if something
    # unexpected stops the entire model.
    with engine.begin() as connection:

        connection.execute(
            text(
                """
                UPDATE model_runs
                SET status = 'failed'
                WHERE run_id = :run_id
                """
            ),
            {
                "run_id": run_id
            },
        )

    raise


# ---------------------------------------------------------
# 8. Check model results
# ---------------------------------------------------------

print("\nChecking FHS results...")

print(
    "Forecast records produced:",
    len(fhs_results),
)


status_counts = (
    fhs_results["status"]
    .value_counts(dropna=False)
)

print("\nForecast status counts:")

print(status_counts)


successful_results = (
    fhs_results[
        fhs_results[
            "fhs_var_99_bp"
        ].notna()
    ]
    .copy()
)


failed_results = (
    fhs_results[
        fhs_results[
            "fhs_var_99_bp"
        ].isna()
    ]
    .copy()
)


print(
    "\nSuccessful forecasts:",
    len(successful_results),
)

print(
    "Failed forecasts:",
    len(failed_results),
)


if successful_results.empty:

    with engine.begin() as connection:

        connection.execute(
            text(
                """
                UPDATE model_runs
                SET status = 'failed'
                WHERE run_id = :run_id
                """
            ),
            {
                "run_id": run_id
            },
        )

    raise ValueError(
        "The FHS model produced "
        "no successful forecasts."
    )


# ---------------------------------------------------------
# 9. Prepare forecasts for PostgreSQL
# ---------------------------------------------------------

database_forecasts = (
    successful_results[
        [
            "forecast_date",
            "fhs_var_99_bp",
            "realised_10d_loss_bp",
            "exceedance",
        ]
    ]
    .copy()
)


database_forecasts = (
    database_forecasts.rename(
        columns={
            "fhs_var_99_bp":
                "var_bp",

            "realised_10d_loss_bp":
                "realised_loss_bp",
        }
    )
)


database_forecasts[
    "run_id"
] = run_id


# Put columns in the same logical order
# as the PostgreSQL table.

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


# Convert exceedance from 0/1 to Boolean
database_forecasts[
    "exceedance"
] = (
    database_forecasts[
        "exceedance"
    ]
    .astype(int)
    .astype(bool)
)


# ---------------------------------------------------------
# 10. Store forecasts in PostgreSQL
# ---------------------------------------------------------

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


print(
    f"Inserted "
    f"{len(database_forecasts):,} "
    f"forecasts into var_forecasts."
)


# ---------------------------------------------------------
# 11. Update model-run status
# ---------------------------------------------------------

if TEST_MODE:

    final_status = "test_completed"

elif len(failed_results) > 0:

    final_status = (
        "completed_with_warnings"
    )

else:

    final_status = "completed"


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
            "status": final_status,
            "run_id": run_id,
        },
    )


print(
    f"Model run status: "
    f"{final_status}"
)


# ---------------------------------------------------------
# 12. Verify PostgreSQL forecast count
# ---------------------------------------------------------

with engine.connect() as connection:

    stored_forecast_count = (
        connection.execute(
            text(
                """
                SELECT COUNT(*)
                FROM var_forecasts
                WHERE run_id = :run_id
                """
            ),
            {
                "run_id": run_id
            },
        )
        .scalar_one()
    )


print(
    "\nStored forecast count:",
    stored_forecast_count,
)


if (
    stored_forecast_count
    != len(database_forecasts)
):

    raise ValueError(
        "PostgreSQL forecast count "
        "does not match the number "
        "of successful forecasts."
    )


print(
    "PostgreSQL forecast-count "
    "validation passed."
)


# ---------------------------------------------------------
# 13. Model summary
# ---------------------------------------------------------

number_of_forecasts = len(
    successful_results
)

number_of_exceedances = int(
    successful_results[
        "exceedance"
    ].sum()
)

exceedance_rate = float(
    successful_results[
        "exceedance"
    ].mean()
)

average_var = float(
    successful_results[
        "fhs_var_99_bp"
    ].mean()
)

maximum_var = float(
    successful_results[
        "fhs_var_99_bp"
    ].max()
)


print("\n========================================")
print("FHS MODEL SUMMARY")
print("========================================")

print(
    f"Run ID: {run_id}"
)

print(
    f"Forecasts: "
    f"{number_of_forecasts:,}"
)

print(
    f"Exceedances: "
    f"{number_of_exceedances:,}"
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
    f"Maximum VaR: "
    f"{maximum_var:.4f} bp"
)

print(
    "\nModel pipeline "
    "completed successfully."
)