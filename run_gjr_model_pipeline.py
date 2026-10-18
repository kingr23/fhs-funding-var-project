import sys
import pandas as pd

from sqlalchemy import text

from src.database import get_database_engine
from src.gjr_garch_model import (
    prepare_gjr_model_data,
    run_rolling_gjr_garch,
)


# ---------------------------------------------------------
# 1. Settings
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


MODEL_NAME = "AR3_GJR_GARCH11_T"


print("\n========================================")
print("GJR-GARCH-T MODEL PIPELINE")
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
# 2. Connect to PostgreSQL
# ---------------------------------------------------------

print("\nConnecting to PostgreSQL...")

engine = get_database_engine()

print("Database connection created.")


# ---------------------------------------------------------
# 3. Read funding-spread data
# ---------------------------------------------------------

print(
    "\nReading funding-spread data "
    "from PostgreSQL..."
)

query = text(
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
        query,
        connection,
        params={
            "tenor": TENOR
        },
    )


if funding_data.empty:
    raise ValueError(
        "No funding-spread data was found "
        "in PostgreSQL."
    )


print(
    f"Rows read from PostgreSQL: "
    f"{len(funding_data):,}"
)


# ---------------------------------------------------------
# 4. Prepare modelling data
# ---------------------------------------------------------

print(
    "\nPreparing GJR-GARCH modelling data..."
)

model_data = prepare_gjr_model_data(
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
# 5. Create model-run record
# ---------------------------------------------------------

print(
    "\nCreating model run record..."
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
        :status
    )
    RETURNING run_id
    """
)


with engine.begin() as connection:

    result = connection.execute(
        insert_run,
        {
            "model_name": MODEL_NAME,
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
# 6. Run rolling GJR-GARCH model
# ---------------------------------------------------------

print("\nRunning GJR-GARCH model...")


try:

    results = run_rolling_gjr_garch(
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
# 7. Check model results
# ---------------------------------------------------------

print("\nChecking GJR-GARCH results...")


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
    f"Successful forecasts: "
    f"{len(successful):,}"
)

print(
    f"Failed forecasts: "
    f"{len(failed):,}"
)


if successful.empty:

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
        "The GJR-GARCH model produced "
        "no successful forecasts."
    )


# ---------------------------------------------------------
# 8. Prepare forecasts for PostgreSQL
# ---------------------------------------------------------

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
    "exceedance"
] = (
    database_forecasts[
        "exceedance"
    ]
    .astype(int)
    .astype(bool)
)


database_forecasts = database_forecasts[
    [
        "run_id",
        "forecast_date",
        "var_bp",
        "realised_loss_bp",
        "exceedance",
    ]
]


# ---------------------------------------------------------
# 9. Store forecasts
# ---------------------------------------------------------

print(
    "\nWriting GJR-GARCH forecasts "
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
    "forecasts into var_forecasts."
)


# ---------------------------------------------------------
# 10. Update run status
# ---------------------------------------------------------

if TEST_MODE:

    final_status = "test_completed"

elif len(failed) > 0:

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
# 11. Verify forecast count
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
    "Stored forecast count:",
    stored_forecast_count,
)


if (
    stored_forecast_count
    != len(database_forecasts)
):

    raise ValueError(
        "Stored forecast count does not "
        "match successful forecasts."
    )


print(
    "PostgreSQL forecast-count "
    "validation passed."
)


# ---------------------------------------------------------
# 12. Summary
# ---------------------------------------------------------

number_of_forecasts = len(
    successful
)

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

maximum_var = float(
    successful[
        "var_bp"
    ].max()
)


print("\n========================================")
print("GJR-GARCH-T SUMMARY")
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
    f"Status: {final_status}"
)

print(
    "\nGJR-GARCH model pipeline "
    "completed successfully."
)