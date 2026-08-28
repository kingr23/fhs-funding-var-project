import pandas as pd


def find_maturity_column(df, maturity_years):
    """
    Find the column corresponding to a requested maturity.

    Parameters
    ----------
    df : pandas.DataFrame
        Yield-curve dataframe.
    maturity_years : float
        Requested maturity in years, for example 1.0 for one year.

    Returns
    -------
    column name
        The dataframe column corresponding to the maturity.
    """

    excluded_columns = {"date", "source_file"}

    for column in df.columns:
        if column in excluded_columns:
            continue

        try:
            column_value = float(column)

            if abs(column_value - maturity_years) < 1e-8:
                return column

        except (TypeError, ValueError):
            continue

    raise ValueError(
        f"Could not find maturity {maturity_years} years."
    )


def build_funding_spread(
    bank_curve,
    ois_curve,
    maturity_years=1.0,
    start_date=None,
    end_date=None,
):
    """
    Construct a BLC-OIS funding-spread modelling dataset.

    Parameters
    ----------
    bank_curve : pandas.DataFrame
        Commercial Bank Liability Curve data.

    ois_curve : pandas.DataFrame
        OIS curve data.

    maturity_years : float
        Maturity to use, in years.

    start_date : str, optional
        Earliest observation date to keep.

    end_date : str, optional
        Latest observation date to keep.

    Returns
    -------
    pandas.DataFrame
        Funding-spread modelling dataset.
    """

    # Find the requested maturity in both curves
    bank_column = find_maturity_column(
        bank_curve,
        maturity_years,
    )

    ois_column = find_maturity_column(
        ois_curve,
        maturity_years,
    )

    # Keep only date and the selected maturity
    bank = bank_curve[
        ["date", bank_column]
    ].copy()

    ois = ois_curve[
        ["date", ois_column]
    ].copy()

    # Give the yield columns clearer names
    bank = bank.rename(
        columns={bank_column: "bank_yield"}
    )

    ois = ois.rename(
        columns={ois_column: "ois_yield"}
    )

    # Match BLC and OIS observations by date
    merged = bank.merge(
        ois,
        on="date",
        how="inner",
    )

    # Apply optional date filters
    if start_date is not None:
        merged = merged.loc[
            merged["date"] >= pd.Timestamp(start_date)
        ]

    if end_date is not None:
        merged = merged.loc[
            merged["date"] <= pd.Timestamp(end_date)
        ]

    # Remove dates where either yield is missing
    merged = merged.dropna(
        subset=["bank_yield", "ois_yield"]
    )

    # Make sure dates remain ordered and unique
    merged = (
        merged
        .sort_values("date")
        .drop_duplicates(subset=["date"])
        .reset_index(drop=True)
    )

    # Construct the funding spread in basis points
    merged["spread_bp"] = (
        merged["bank_yield"]
        - merged["ois_yield"]
    ) * 100

    # Daily change in the funding spread
    merged["spread_change_bp"] = (
        merged["spread_bp"]
        .diff()
    )

    # Forward 10-observation realised loss
    # Positive values represent spread widening
    merged["realised_10d_loss_bp"] = (
        merged["spread_bp"].shift(-10)
        - merged["spread_bp"]
    )

    return merged