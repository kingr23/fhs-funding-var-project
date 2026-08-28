import sys
import pandas as pd


from sqlalchemy import text

from src.database import get_database_engine
from src.backtesting import (
    var_backtesting_tests,
    test_all_nonoverlap_offsets,
)


# ---------------------------------------------------------
# 1. Settings
# ---------------------------------------------------------

if len(sys.argv) > 1:
    RUN_ID = int(sys.argv[1])
else:
    RUN_ID = 2
    
CONFIDENCE_LEVEL = 0.99
FORECAST_HORIZON = 10


print("\n========================================")
print("BACKTEST PIPELINE")
print("========================================")

print(f"Model run ID: {RUN_ID}")
print(f"Confidence level: {CONFIDENCE_LEVEL:.2%}")
print(f"Forecast horizon: {FORECAST_HORIZON}")


# ---------------------------------------------------------
# 2. Connect to PostgreSQL
# ---------------------------------------------------------

engine = get_database_engine()

print("\nConnected to PostgreSQL.")


# ---------------------------------------------------------
# 3. Read forecasts for the selected model run
# ---------------------------------------------------------

forecast_query = text(
    """
    SELECT
        forecast_date,
        var_bp,
        realised_loss_bp,
        exceedance
    FROM var_forecasts
    WHERE run_id = :run_id
    ORDER BY forecast_date
    """
)

with engine.connect() as connection:

    results = pd.read_sql(
        forecast_query,
        connection,
        params={
            "run_id": RUN_ID
        },
    )


if results.empty:
    raise ValueError(
        f"No forecasts found for run_id={RUN_ID}."
    )


results["forecast_date"] = pd.to_datetime(
    results["forecast_date"]
)


print(
    f"Forecasts loaded: {len(results):,}"
)

print(
    "Exceedances:",
    int(results["exceedance"].sum()),
)

print(
    "Exceedance rate:",
    f"{results['exceedance'].mean():.4%}",
)


# ---------------------------------------------------------
# 4. Run overlapping backtests
# ---------------------------------------------------------

print("\nRunning overlapping backtests...")

overlapping_tests, transition_counts = (
    var_backtesting_tests(
        results,
        confidence_level=CONFIDENCE_LEVEL,
    )
)


print("\nOverlapping test results:")
print(overlapping_tests)

print("\nTransition counts:")
print(transition_counts)


# ---------------------------------------------------------
# 5. Prepare overlapping results for PostgreSQL
# ---------------------------------------------------------

overlapping_database = (
    overlapping_tests.copy()
)

overlapping_database["run_id"] = RUN_ID
overlapping_database["sample_type"] = "overlapping"
overlapping_database["sample_offset"] = None

overlapping_database = overlapping_database[
    [
        "run_id",
        "sample_type",
        "sample_offset",
        "test_name",
        "statistic",
        "p_value",
        "rejected",
    ]
]


# ---------------------------------------------------------
# 6. Run all non-overlapping offsets
# ---------------------------------------------------------

print(
    "\nRunning all non-overlapping offsets..."
)

nonoverlap_results = (
    test_all_nonoverlap_offsets(
        results,
        horizon=FORECAST_HORIZON,
        confidence_level=CONFIDENCE_LEVEL,
    )
)


print(
    "\nNon-overlapping results:"
)

print(nonoverlap_results)


# ---------------------------------------------------------
# 7. Prepare non-overlapping results for PostgreSQL
# ---------------------------------------------------------

nonoverlap_database = (
    nonoverlap_results[
        [
            "sample_offset",
            "test_name",
            "statistic",
            "p_value",
            "rejected",
        ]
    ]
    .copy()
)

nonoverlap_database["run_id"] = RUN_ID
nonoverlap_database["sample_type"] = "non_overlapping"

nonoverlap_database = nonoverlap_database[
    [
        "run_id",
        "sample_type",
        "sample_offset",
        "test_name",
        "statistic",
        "p_value",
        "rejected",
    ]
]


# ---------------------------------------------------------
# 8. Combine all results
# ---------------------------------------------------------

database_results = pd.concat(
    [
        overlapping_database,
        nonoverlap_database,
    ],
    ignore_index=True,
)


print(
    "\nBacktest rows prepared:",
    len(database_results),
)


# ---------------------------------------------------------
# 9. Replace existing backtests for this run
# ---------------------------------------------------------

print(
    "\nWriting backtest results to PostgreSQL..."
)

with engine.begin() as connection:

    connection.execute(
        text(
            """
            DELETE FROM backtest_results
            WHERE run_id = :run_id
            """
        ),
        {
            "run_id": RUN_ID
        },
    )

    database_results.to_sql(
        name="backtest_results",
        con=connection,
        if_exists="append",
        index=False,
    )


print(
    f"Inserted {len(database_results):,} "
    "backtest rows."
)


# ---------------------------------------------------------
# 10. Verify stored row count
# ---------------------------------------------------------

with engine.connect() as connection:

    stored_count = (
        connection.execute(
            text(
                """
                SELECT COUNT(*)
                FROM backtest_results
                WHERE run_id = :run_id
                """
            ),
            {
                "run_id": RUN_ID
            },
        )
        .scalar_one()
    )


print(
    "Stored backtest rows:",
    stored_count,
)


if stored_count != len(database_results):
    raise ValueError(
        "Stored backtest row count does not match "
        "the calculated results."
    )


print(
    "Backtest row-count validation passed."
)


# ---------------------------------------------------------
# 11. Summary
# ---------------------------------------------------------

print("\n========================================")
print("BACKTEST SUMMARY")
print("========================================")


print("\nOverlapping tests:")

for _, row in overlapping_tests.iterrows():

    conclusion = (
        "REJECTED"
        if row["rejected"]
        else "NOT REJECTED"
    )

    print(
        f"{row['test_name']}: "
        f"stat={row['statistic']:.6f}, "
        f"p={row['p_value']:.6g}, "
        f"{conclusion}"
    )


nonoverlap_summary = (
    nonoverlap_results
    .groupby("test_name")
    .agg(
        offsets_tested=(
            "sample_offset",
            "count",
        ),
        offsets_rejected=(
            "rejected",
            "sum",
        ),
    )
    .reset_index()
)


nonoverlap_summary[
    "offsets_not_rejected"
] = (
    nonoverlap_summary[
        "offsets_tested"
    ]
    - nonoverlap_summary[
        "offsets_rejected"
    ]
)


print(
    "\nNon-overlapping summary:"
)

for _, row in nonoverlap_summary.iterrows():

    print(
        f"{row['test_name']}: "
        f"{int(row['offsets_not_rejected'])}/"
        f"{int(row['offsets_tested'])} "
        "offsets not rejected"
    )


print(
    "\nBacktest pipeline completed successfully."
)