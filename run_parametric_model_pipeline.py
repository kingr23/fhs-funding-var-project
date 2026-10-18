import sys
import pandas as pd

from sqlalchemy import text

from src.database import get_database_engine
from src.parametric_garch_model import (
    prepare_parametric_model_data,
    run_rolling_parametric_garch,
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


MODEL_NAME = "PARAMETRIC_AR3_GARCH11_T"


print("\n========================================")
print("PARAMETRIC GARCH-T PIPELINE")
print("========================================")

print(f"Test mode: {TEST_MODE}")
print(f"Window: {WINDOW_SIZE}")
print(f"Horizon: {FORECAST_HORIZON}")
print(f"Confidence: {CONFIDENCE_LEVEL:.2%}")
print(f"Simulations: {N_SIMULATIONS:,}")


# ---------------------------------------------------------
# 2. Database
# ---------------------------------------------------------

engine = get_database_engine()


# ---------------------------------------------------------
# 3. Read funding-spread data
# ---------------------------------------------------------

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


model_data = prepare_parametric_model_data(
    funding_data
)


print(
    f"Model observations: "
    f"{len(model_data):,}"
)


# ---------------------------------------------------------
# 4. Create model run
# ---------------------------------------------------------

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
    f"Created run ID: {run_id}"
)


# ---------------------------------------------------------
# 5. Run model
# ---------------------------------------------------------

try:

    results = run_rolling_parametric_garch(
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
    raise ValueError(
        "No successful forecasts."
    )


# ---------------------------------------------------------
# 6. Store forecasts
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


with engine.begin() as connection:

    database_forecasts.to_sql(
        name="var_forecasts",
        con=connection,
        if_exists="append",
        index=False,
    )


# ---------------------------------------------------------
# 7. Update status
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


# ---------------------------------------------------------
# 8. Summary
# ---------------------------------------------------------

print("\n========================================")
print("PARAMETRIC GARCH-T SUMMARY")
print("========================================")

print(
    f"Run ID: {run_id}"
)

print(
    f"Forecasts: {len(successful):,}"
)

print(
    "Exceedances:",
    int(
        successful[
            "exceedance"
        ].sum()
    ),
)

print(
    "Exceedance rate:",
    f"{successful['exceedance'].mean():.4%}",
)

print(
    "Average VaR:",
    f"{successful['var_bp'].mean():.4f} bp",
)

print(
    "Maximum VaR:",
    f"{successful['var_bp'].max():.4f} bp",
)

print(
    f"Status: {final_status}"
)

print(
    "\nParametric model pipeline "
    "completed successfully."
)