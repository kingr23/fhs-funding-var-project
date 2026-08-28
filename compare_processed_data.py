from pathlib import Path

import numpy as np
import pandas as pd


PROJECT_ROOT = Path(__file__).resolve().parent

old_path = (
    PROJECT_ROOT
    / "data"
    / "processed"
    / "bank_funding_spread_1y.csv"
)

new_path = (
    PROJECT_ROOT
    / "data"
    / "processed"
    / "funding_spread_1y.csv"
)


# ---------------------------------------------------------
# 1. Load both datasets
# ---------------------------------------------------------

old_data = pd.read_csv(
    old_path,
    parse_dates=["date"],
)

new_data = pd.read_csv(
    new_path,
    parse_dates=["date"],
)


print("\nOLD DATASET")
print("Rows:", len(old_data))
print("Columns:")
print(old_data.columns.tolist())

print("\nNEW DATASET")
print("Rows:", len(new_data))
print("Columns:")
print(new_data.columns.tolist())


print(
    "\nOld date range:",
    old_data["date"].min(),
    "to",
    old_data["date"].max(),
)

print(
    "New date range:",
    new_data["date"].min(),
    "to",
    new_data["date"].max(),
)


# ---------------------------------------------------------
# 2. Compare dates
# ---------------------------------------------------------

old_dates = set(old_data["date"])
new_dates = set(new_data["date"])

old_only_dates = sorted(
    old_dates - new_dates
)

new_only_dates = sorted(
    new_dates - old_dates
)


print("\nDATES ONLY IN OLD DATASET:")

if old_only_dates:
    for date in old_only_dates:
        print(date)
else:
    print("None")


print("\nDATES ONLY IN NEW DATASET:")

if new_only_dates:
    for date in new_only_dates:
        print(date)
else:
    print("None")


# ---------------------------------------------------------
# 3. Compare modelling columns
# ---------------------------------------------------------

comparison_columns = [
    "spread_change_bp",
    "realised_10d_loss_bp",
]

merged = old_data[
    [
        "date",
        *comparison_columns,
    ]
].merge(
    new_data[
        [
            "date",
            *comparison_columns,
        ]
    ],
    on="date",
    how="inner",
    suffixes=("_old", "_new"),
)


print(
    "\nCommon dates:",
    len(merged),
)


for column in comparison_columns:

    old_column = f"{column}_old"
    new_column = f"{column}_new"

    old_values = merged[
        old_column
    ].to_numpy(dtype=float)

    new_values = merged[
        new_column
    ].to_numpy(dtype=float)

    equal_values = np.isclose(
        old_values,
        new_values,
        rtol=0,
        atol=1e-10,
        equal_nan=True,
    )

    different_count = int(
        (~equal_values).sum()
    )

    absolute_difference = np.abs(
        old_values - new_values
    )

    finite_difference = (
        absolute_difference[
            np.isfinite(
                absolute_difference
            )
        ]
    )

    if len(finite_difference) > 0:
        maximum_difference = (
            finite_difference.max()
        )
    else:
        maximum_difference = 0.0

    print(
        f"\n{column}"
    )

    print(
        "Different observations:",
        different_count,
    )

    print(
        "Maximum absolute difference:",
        maximum_difference,
    )

    if different_count > 0:

        differences = merged.loc[
            ~equal_values,
            [
                "date",
                old_column,
                new_column,
            ],
        ]

        print(
            "\nFirst differing observations:"
        )

        print(
            differences.head(20)
        )


# ---------------------------------------------------------
# 4. Final summary
# ---------------------------------------------------------

print("\n========================================")
print("COMPARISON COMPLETE")
print("========================================")