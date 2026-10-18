from pathlib import Path

from sqlalchemy import text

from src.data_loader import load_curve_files
from src.database import get_database_engine
from src.transformation import build_funding_spread
from src.validation import validate_funding_spread_data


# =========================================================
# 1. SETTINGS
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


START_DATE = "2009-01-01"
END_DATE = "2021-12-31"


# 1Y already exists and has been fully validated.
# These are the additional robustness tenors.
TENORS = [
    {
        "label": "6M",
        "maturity_years": 0.5,
    },
    {
        "label": "2Y",
        "maturity_years": 2.0,
    },
    {
        "label": "5Y",
        "maturity_years": 5.0,
    },
]


# =========================================================
# 2. LOAD CURVES
# =========================================================

print("\n========================================")
print("MULTI-TENOR DATA PIPELINE")
print("========================================")


print("\nLoading BLC Spot Curve data...")

bank_curve = load_curve_files(
    BANK_FILES
)


print("\nLoading OIS Spot Curve data...")

ois_curve = load_curve_files(
    OIS_FILES
)


# =========================================================
# 3. CONNECT TO POSTGRESQL
# =========================================================

engine = get_database_engine()

print("\nConnected to PostgreSQL.")


# =========================================================
# 4. BUILD EACH ADDITIONAL TENOR
# =========================================================

for tenor_config in TENORS:

    tenor_label = tenor_config["label"]
    maturity_years = tenor_config["maturity_years"]


    print("\n========================================")
    print(f"BUILDING TENOR: {tenor_label}")
    print(
        f"Source maturity: "
        f"{maturity_years} years"
    )
    print("========================================")


    # -----------------------------------------------------
    # Build funding spread
    # -----------------------------------------------------

    funding_spread = build_funding_spread(
        bank_curve=bank_curve,
        ois_curve=ois_curve,
        maturity_years=maturity_years,
        start_date=START_DATE,
        end_date=END_DATE,
    )


    # -----------------------------------------------------
    # Validate transformed data
    # -----------------------------------------------------

    validate_funding_spread_data(
        funding_spread
    )


    print(
        f"Rows after removing missing "
        f"yield pairs: {len(funding_spread):,}"
    )

    print(
        "Start date:",
        funding_spread["date"].min(),
    )

    print(
        "End date:",
        funding_spread["date"].max(),
    )

    print(
        "Missing spread changes:",
        funding_spread[
            "spread_change_bp"
        ].isna().sum(),
    )

    print(
        "Missing 10-day losses:",
        funding_spread[
            "realised_10d_loss_bp"
        ].isna().sum(),
    )


    # -----------------------------------------------------
    # Prepare database data
    # -----------------------------------------------------

    database_data = funding_spread.copy()

    database_data["tenor"] = tenor_label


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


    # -----------------------------------------------------
    # Replace only this tenor
    # -----------------------------------------------------

    print(
        f"\nWriting {tenor_label} "
        "to PostgreSQL..."
    )


    with engine.begin() as connection:

        connection.execute(
            text(
                """
                DELETE FROM funding_spreads
                WHERE tenor = :tenor
                """
            ),
            {
                "tenor": tenor_label
            },
        )


        database_data.to_sql(
            name="funding_spreads",
            con=connection,
            if_exists="append",
            index=False,
        )


    # -----------------------------------------------------
    # Verify database count
    # -----------------------------------------------------

    with engine.connect() as connection:

        stored_count = (
            connection.execute(
                text(
                    """
                    SELECT COUNT(*)
                    FROM funding_spreads
                    WHERE tenor = :tenor
                    """
                ),
                {
                    "tenor": tenor_label
                },
            )
            .scalar_one()
        )


    print(
        f"Stored PostgreSQL rows: "
        f"{stored_count:,}"
    )


    if stored_count != len(database_data):

        raise ValueError(
            f"Stored row count for "
            f"{tenor_label} does not "
            "match calculated row count."
        )


    print(
        f"{tenor_label} pipeline passed."
    )


print("\n========================================")
print("MULTI-TENOR DATA PIPELINE COMPLETE")
print("========================================")