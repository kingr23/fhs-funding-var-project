from pathlib import Path

from sqlalchemy import text

from src.data_loader import load_curve_files
from src.validation import (
    validate_curve_data,
    validate_funding_spread_data,
)
from src.transformation import build_funding_spread
from src.database import get_database_engine


# ---------------------------------------------------------
# 1. Project folders
# ---------------------------------------------------------

PROJECT_ROOT = Path(__file__).resolve().parent

RAW_DATA_DIR = (
    PROJECT_ROOT
    / "data"
    / "raw"
    / "extracted"
)

PROCESSED_DATA_DIR = (
    PROJECT_ROOT
    / "data"
    / "processed"
)

PROCESSED_DATA_DIR.mkdir(
    parents=True,
    exist_ok=True,
)


# ---------------------------------------------------------
# 2. Show the Excel files available
# ---------------------------------------------------------

excel_files = sorted(
    list(RAW_DATA_DIR.glob("*.xlsx"))
    + list(RAW_DATA_DIR.glob("*.xls"))
)

print("\nExcel files found:")

for file in excel_files:
    print(f" - {file.name}")


if not excel_files:
    raise FileNotFoundError(
        f"No Excel files were found in: {RAW_DATA_DIR}"
    )


# ---------------------------------------------------------
# 3. BLC and OIS source files
# ---------------------------------------------------------

BANK_FILES = [
    RAW_DATA_DIR / "BLC Nominal daily data_2005 to 2015.xlsx",
    RAW_DATA_DIR / "BLC Nominal daily data_2016 to 2021.xlsx",
]

OIS_FILES = [
    RAW_DATA_DIR / "OIS daily data_2009 to 2015.xlsx",
    RAW_DATA_DIR / "OIS daily data_2016 to 2024.xlsx",
]


if not BANK_FILES:
    raise ValueError(
        "BANK_FILES is empty. "
        "Add the Bank Liability Curve workbook names."
    )

if not OIS_FILES:
    raise ValueError(
        "OIS_FILES is empty. "
        "Add the OIS workbook names."
    )


# ---------------------------------------------------------
# 4. Load the curves
# ---------------------------------------------------------

print("\nLoading Bank Liability Curve...")

bank_curve = load_curve_files(
    BANK_FILES
)


print("\nLoading OIS Curve...")

ois_curve = load_curve_files(
    OIS_FILES
)


# ---------------------------------------------------------
# 5. Validate the raw curves
# ---------------------------------------------------------

print("\nRunning validation...")

validate_curve_data(
    bank_curve,
    curve_name="Bank Liability Curve",
)

validate_curve_data(
    ois_curve,
    curve_name="OIS Curve",
)


# ---------------------------------------------------------
# 6. Construct the 1-year funding spread
# ---------------------------------------------------------

print(
    "\nConstructing 1-year "
    "BLC-OIS funding spread..."
)

funding_spread = build_funding_spread(
    bank_curve=bank_curve,
    ois_curve=ois_curve,
    maturity_years=1.0,
    start_date="2009-01-01",
    end_date="2021-12-31",
)


# ---------------------------------------------------------
# 7. Validate the final modelling dataset
# ---------------------------------------------------------

validate_funding_spread_data(
    funding_spread
)


# ---------------------------------------------------------
# 8. Save validated dataset as CSV
# ---------------------------------------------------------

output_path = (
    PROCESSED_DATA_DIR
    / "funding_spread_1y.csv"
)

funding_spread.to_csv(
    output_path,
    index=False,
)

print(
    "\nSaved processed funding-spread data to:"
    f"\n{output_path}"
)


# ---------------------------------------------------------
# 9. Save validated dataset to PostgreSQL
# ---------------------------------------------------------

print(
    "\nConnecting to PostgreSQL..."
)

engine = get_database_engine()


# Make a copy specifically for the database
database_data = funding_spread.copy()


# Add the maturity identifier
database_data["tenor"] = "1Y"


# Keep only the columns required by the
# PostgreSQL funding_spreads table
database_data = database_data[
    [
        "date",
        "tenor",
        "bank_yield",
        "ois_yield",
        "spread_bp",
        "spread_change_bp",
        "realised_10d_loss_bp",
    ]
]


# Use one transaction:
# 1. Delete the previous 1Y observations
# 2. Insert the newly validated observations
#
# If something goes wrong during the insertion,
# PostgreSQL can roll back the transaction.

with engine.begin() as connection:

    connection.execute(
        text(
            """
            DELETE FROM funding_spreads
            WHERE tenor = :tenor
            """
        ),
        {
            "tenor": "1Y"
        },
    )

    database_data.to_sql(
        name="funding_spreads",
        con=connection,
        if_exists="append",
        index=False,
    )


print(
    f"Inserted {len(database_data):,} rows "
    "into PostgreSQL table: funding_spreads"
)


# ---------------------------------------------------------
# 10. Verify PostgreSQL row count
# ---------------------------------------------------------

with engine.connect() as connection:

    result = connection.execute(
        text(
            """
            SELECT COUNT(*)
            FROM funding_spreads
            WHERE tenor = :tenor
            """
        ),
        {
            "tenor": "1Y"
        },
    )

    database_row_count = result.scalar()


print(
    "PostgreSQL 1Y row count:",
    f"{database_row_count:,}",
)


if database_row_count != len(database_data):
    raise ValueError(
        "PostgreSQL row count does not match "
        "the validated funding-spread dataset."
    )


print(
    "PostgreSQL row-count validation passed."
)


# ---------------------------------------------------------
# 11. Basic checks
# ---------------------------------------------------------

print(
    "\nFunding-spread dataset "
    "created successfully."
)

print(
    f"Rows: {len(funding_spread):,}"
)

print(
    "Date range:",
    funding_spread["date"].min(),
    "to",
    funding_spread["date"].max(),
)

print(
    "Missing bank yields:",
    funding_spread[
        "bank_yield"
    ].isna().sum(),
)

print(
    "Missing OIS yields:",
    funding_spread[
        "ois_yield"
    ].isna().sum(),
)

print(
    "Missing daily changes:",
    funding_spread[
        "spread_change_bp"
    ].isna().sum(),
)

print(
    "Missing 10-day realised losses:",
    funding_spread[
        "realised_10d_loss_bp"
    ].isna().sum(),
)


print("\nFirst five rows:")

print(
    funding_spread.head()
)


print("\nLast five rows:")

print(
    funding_spread.tail()
)


print(
    "\nData pipeline completed successfully."
)