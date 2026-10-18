from pathlib import Path

from src.data_loader import load_curve_files


RAW_DIR = Path("data/raw/extracted")


FILES = {
    "BLC_2005_2015":
        RAW_DIR / "BLC Nominal daily data_2005 to 2015.xlsx",

    "BLC_2016_2021":
        RAW_DIR / "BLC Nominal daily data_2016 to 2021.xlsx",

    "OIS_2009_2015":
        RAW_DIR / "OIS daily data_2009 to 2015.xlsx",

    "OIS_2016_2024":
        RAW_DIR / "OIS daily data_2016 to 2024.xlsx",
}


TENORS_TO_CHECK = [
    0.5,
    1.0,
    1.5,
    2.0,
    2.5,
    3.0,
    5.0,
]


print("\n========================================")
print("SPOT CURVE VALUE CHECK")
print("========================================")


for label, file_path in FILES.items():

    print("\n")
    print("=" * 60)
    print(label)
    print("=" * 60)

    df = load_curve_files(
        [file_path]
    )

    print(
        f"Dates: {df['date'].min()} "
        f"to {df['date'].max()}"
    )

    print(
        f"Rows: {len(df):,}"
    )

    for tenor in TENORS_TO_CHECK:

        matching_columns = []

        for column in df.columns:

            try:

                if abs(
                    float(column) - tenor
                ) < 1e-8:

                    matching_columns.append(
                        column
                    )

            except (
                TypeError,
                ValueError,
            ):

                continue


        if not matching_columns:

            print(
                f"{tenor:>4.1f}Y: "
                "COLUMN NOT FOUND"
            )

            continue


        column = matching_columns[0]

        non_missing = (
            df[column]
            .notna()
            .sum()
        )

        missing = (
            df[column]
            .isna()
            .sum()
        )

        coverage = (
            non_missing
            / len(df)
            * 100
        )


        print(
            f"{tenor:>4.1f}Y: "
            f"non-missing={non_missing:,} | "
            f"missing={missing:,} | "
            f"coverage={coverage:.2f}%"
        )


print("\n========================================")
print("CHECK COMPLETE")
print("========================================")