from pathlib import Path

import pandas as pd

from src.data_loader import load_curve_files


# =========================================================
# 1. FILE LOCATIONS
# =========================================================

RAW_DIR = Path("data/raw/extracted")


BANK_FILES = [
    RAW_DIR / "BLC Nominal daily data_2005 to 2015.xlsx",
    RAW_DIR / "BLC Nominal daily data_2016 to 2021.xlsx",
]


OIS_FILES = [
    RAW_DIR / "OIS daily data_2009 to 2015.xlsx",
    RAW_DIR / "OIS daily data_2016 to 2024.xlsx",
]


START_DATE = pd.Timestamp("2009-01-01")
END_DATE = pd.Timestamp("2021-12-31")


# =========================================================
# 2. LOAD CURVES
# =========================================================

print("\n========================================")
print("MULTI-TENOR COVERAGE CHECK")
print("========================================")


print("\nLoading BLC files...")

bank_curve = load_curve_files(
    BANK_FILES
)


print("\nLoading OIS files...")

ois_curve = load_curve_files(
    OIS_FILES
)


# =========================================================
# 3. RESTRICT SAMPLE
# =========================================================

bank_curve = (
    bank_curve.loc[
        (bank_curve["date"] >= START_DATE)
        &
        (bank_curve["date"] <= END_DATE)
    ]
    .copy()
)


ois_curve = (
    ois_curve.loc[
        (ois_curve["date"] >= START_DATE)
        &
        (ois_curve["date"] <= END_DATE)
    ]
    .copy()
)


print(
    f"\nBLC observations: "
    f"{len(bank_curve):,}"
)

print(
    f"OIS observations: "
    f"{len(ois_curve):,}"
)


# =========================================================
# 4. IDENTIFY NUMERIC MATURITY COLUMNS
# =========================================================

def maturity_column_map(dataframe):

    maturity_map = {}

    excluded = {
        "date",
        "source_file",
    }

    for column in dataframe.columns:

        if column in excluded:
            continue

        try:

            maturity = float(column)

            maturity_map[
                round(maturity, 10)
            ] = column

        except (
            TypeError,
            ValueError,
        ):

            continue

    return maturity_map


bank_maturities = maturity_column_map(
    bank_curve
)

ois_maturities = maturity_column_map(
    ois_curve
)


common_maturities = sorted(
    set(bank_maturities)
    &
    set(ois_maturities)
)


print(
    f"\nBLC maturity columns: "
    f"{len(bank_maturities)}"
)

print(
    f"OIS maturity columns: "
    f"{len(ois_maturities)}"
)

print(
    f"Common maturities: "
    f"{len(common_maturities)}"
)


# =========================================================
# 5. CREATE COMMON DATE SAMPLE
# =========================================================

common_dates = (
    bank_curve[["date"]]
    .merge(
        ois_curve[["date"]],
        on="date",
        how="inner",
    )
    .drop_duplicates()
    .sort_values("date")
    .reset_index(drop=True)
)


number_of_common_dates = len(
    common_dates
)


print(
    f"\nCommon BLC/OIS dates: "
    f"{number_of_common_dates:,}"
)


# =========================================================
# 6. CALCULATE COVERAGE BY MATURITY
# =========================================================

records = []


for maturity in common_maturities:

    bank_column = (
        bank_maturities[maturity]
    )

    ois_column = (
        ois_maturities[maturity]
    )


    bank_data = bank_curve[
        [
            "date",
            bank_column,
        ]
    ].copy()


    bank_data = bank_data.rename(
        columns={
            bank_column:
                "bank_yield"
        }
    )


    ois_data = ois_curve[
        [
            "date",
            ois_column,
        ]
    ].copy()


    ois_data = ois_data.rename(
        columns={
            ois_column:
                "ois_yield"
        }
    )


    merged = bank_data.merge(
        ois_data,
        on="date",
        how="inner",
    )


    complete = merged.dropna(
        subset=[
            "bank_yield",
            "ois_yield",
        ]
    )


    complete_count = len(
        complete
    )


    coverage_percent = (
        complete_count
        / number_of_common_dates
        * 100
    )


    records.append(
        {
            "maturity_years":
                maturity,

            "bank_column":
                str(bank_column),

            "ois_column":
                str(ois_column),

            "common_dates":
                number_of_common_dates,

            "complete_pairs":
                complete_count,

            "missing_pairs":
                (
                    number_of_common_dates
                    - complete_count
                ),

            "coverage_percent":
                coverage_percent,

            "first_complete_date":
                (
                    complete["date"].min()
                    if not complete.empty
                    else pd.NaT
                ),

            "last_complete_date":
                (
                    complete["date"].max()
                    if not complete.empty
                    else pd.NaT
                ),
        }
    )


coverage = pd.DataFrame(
    records
)


# =========================================================
# 7. DISPLAY RESULTS
# =========================================================

coverage = coverage.sort_values(
    "maturity_years"
).reset_index(
    drop=True
)


pd.set_option(
    "display.max_rows",
    None,
)

pd.set_option(
    "display.max_columns",
    None,
)

pd.set_option(
    "display.width",
    200,
)


print("\n========================================")
print("COMMON MATURITY COVERAGE")
print("========================================")

print(
    coverage[
        [
            "maturity_years",
            "complete_pairs",
            "missing_pairs",
            "coverage_percent",
            "first_complete_date",
            "last_complete_date",
        ]
    ].to_string(
        index=False
    )
)


# =========================================================
# 8. HIGH-COVERAGE MATURITIES
# =========================================================

high_coverage = coverage.loc[
    coverage[
        "coverage_percent"
    ] >= 99.0
].copy()


print("\n========================================")
print("MATURITIES WITH >= 99% COVERAGE")
print("========================================")


if high_coverage.empty:

    print(
        "No common maturities reached "
        "99% coverage."
    )

else:

    print(
        high_coverage[
            [
                "maturity_years",
                "complete_pairs",
                "coverage_percent",
            ]
        ].to_string(
            index=False
        )
    )


# =========================================================
# 9. SAVE RESULT
# =========================================================

OUTPUT_PATH = Path(
    "outputs/tables/tenor_coverage_2009_2021.csv"
)


OUTPUT_PATH.parent.mkdir(
    parents=True,
    exist_ok=True,
)


coverage.to_csv(
    OUTPUT_PATH,
    index=False,
)


print(
    f"\nSaved coverage table to:"
)

print(
    OUTPUT_PATH
)

print(
    "\nTenor coverage inspection complete."
)