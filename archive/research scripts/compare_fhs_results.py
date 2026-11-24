from pathlib import Path

import numpy as np
import pandas as pd
from sqlalchemy import text

from src.database import get_database_engine


PROJECT_ROOT = Path(__file__).resolve().parent

OLD_RESULTS_PATH = (
    PROJECT_ROOT
    / "outputs"
    / "tables"
    / "fhs_750_day_10000_results.csv"
)


# ---------------------------------------------------------
# 1. Load old Notebook 04 results
# ---------------------------------------------------------

old_results = pd.read_csv(
    OLD_RESULTS_PATH,
    parse_dates=["forecast_date"],
)

old_results = old_results[
    old_results["fhs_var_99_bp"].notna()
].copy()


print(
    "Old notebook forecasts:",
    len(old_results),
)

print(
    "Old notebook exceedances:",
    int(old_results["exceedance"].sum()),
)


# ---------------------------------------------------------
# 2. Load PostgreSQL run 2
# ---------------------------------------------------------

engine = get_database_engine()

query = text(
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

    new_results = pd.read_sql(
        query,
        connection,
        params={
            "run_id": 2
        },
    )


new_results[
    "forecast_date"
] = pd.to_datetime(
    new_results["forecast_date"]
)


print(
    "\nNew PostgreSQL forecasts:",
    len(new_results),
)

print(
    "New PostgreSQL exceedances:",
    int(new_results["exceedance"].sum()),
)


# ---------------------------------------------------------
# 3. Compare forecast dates
# ---------------------------------------------------------

old_dates = set(
    old_results["forecast_date"]
)

new_dates = set(
    new_results["forecast_date"]
)


print("\nDates only in old results:")

for date in sorted(
    old_dates - new_dates
):
    print(date)


print("\nDates only in new results:")

for date in sorted(
    new_dates - old_dates
):
    print(date)


# ---------------------------------------------------------
# 4. Compare common forecasts
# ---------------------------------------------------------

comparison = old_results.merge(
    new_results,
    on="forecast_date",
    how="inner",
    suffixes=("_old", "_new"),
)


print(
    "\nCommon forecast dates:",
    len(comparison),
)


comparison[
    "var_difference"
] = np.abs(
    comparison["fhs_var_99_bp"]
    - comparison["var_bp"]
)


comparison[
    "loss_difference"
] = np.abs(
    comparison[
        "realised_10d_loss_bp"
    ]
    - comparison[
        "realised_loss_bp"
    ]
)


comparison[
    "exceedance_changed"
] = (
    comparison[
        "exceedance_old"
    ].astype(bool)
    !=
    comparison[
        "exceedance_new"
    ].astype(bool)
)


print(
    "\nVaR values differing by more than 1e-10:",
    int(
        (
            comparison[
                "var_difference"
            ] > 1e-10
        ).sum()
    ),
)


print(
    "Realised losses differing by more than 1e-10:",
    int(
        (
            comparison[
                "loss_difference"
            ] > 1e-10
        ).sum()
    ),
)


print(
    "Exceedance indicators changed:",
    int(
        comparison[
            "exceedance_changed"
        ].sum()
    ),
)


print(
    "\nChanged exceedance observations:"
)

print(
    comparison.loc[
        comparison[
            "exceedance_changed"
        ],
        [
            "forecast_date",
            "fhs_var_99_bp",
            "var_bp",
            "realised_10d_loss_bp",
            "realised_loss_bp",
            "exceedance_old",
            "exceedance_new",
        ],
    ]
)
print(
    "\nMean absolute VaR difference:",
    comparison["var_difference"].mean()
)

print(
    "Maximum absolute VaR difference:",
    comparison["var_difference"].max()
)

print(
    "Old average VaR:",
    comparison["fhs_var_99_bp"].mean()
)

print(
    "New average VaR:",
    comparison["var_bp"].mean()
)

print(
    "\n========================================"
)

print(
    "FHS RESULT COMPARISON COMPLETE"
)

print(
    "========================================"
)