import pandas as pd


def validate_curve_data(df, curve_name="curve"):
    """
    Validate a cleaned Bank of England yield-curve dataframe.

    Parameters
    ----------
    df : pandas.DataFrame
        Yield-curve dataframe containing a date column.

    curve_name : str
        Name used in validation messages.

    Returns
    -------
    bool
        True when all checks pass.
    """

    # Check the dataframe contains data
    if df.empty:
        raise ValueError(
            f"{curve_name}: dataframe is empty."
        )

    # Check the required date column exists
    if "date" not in df.columns:
        raise ValueError(
            f"{curve_name}: required 'date' column is missing."
        )

    # Check the date column is actually datetime
    if not pd.api.types.is_datetime64_any_dtype(df["date"]):
        raise TypeError(
            f"{curve_name}: 'date' column must contain datetime values."
        )

    # Check dates are sorted
    if not df["date"].is_monotonic_increasing:
        raise ValueError(
            f"{curve_name}: dates are not in ascending order."
        )

    # Check there are no duplicate dates
    if not df["date"].is_unique:
        duplicate_dates = (
            df.loc[df["date"].duplicated(), "date"]
            .head()
            .tolist()
        )

        raise ValueError(
            f"{curve_name}: duplicate dates found: "
            f"{duplicate_dates}"
        )

    # Identify maturity columns
    maturity_columns = [
        column
        for column in df.columns
        if column not in ["date", "source_file"]
    ]

    if not maturity_columns:
        raise ValueError(
            f"{curve_name}: no maturity columns were found."
        )

    # Check no maturity column is completely empty
    empty_columns = [
        column
        for column in maturity_columns
        if df[column].isna().all()
    ]

    if empty_columns:
        raise ValueError(
            f"{curve_name}: these maturity columns are completely empty: "
            f"{empty_columns}"
        )

    print(
        f"{curve_name} validation passed: "
        f"{len(df):,} rows and "
        f"{len(maturity_columns)} maturity columns."
    )

    return True

def validate_funding_spread_data(df):
    """
    Validate the final funding-spread modelling dataset.

    Parameters
    ----------
    df : pandas.DataFrame
        Funding-spread dataframe created after merging BLC and OIS data.

    Returns
    -------
    bool
        True when all checks pass.
    """

    required_columns = [
        "date",
        "bank_yield",
        "ois_yield",
        "spread_bp",
        "spread_change_bp",
        "realised_10d_loss_bp",
    ]

    # Check required columns exist
    missing_columns = [
        column
        for column in required_columns
        if column not in df.columns
    ]

    if missing_columns:
        raise ValueError(
            f"Funding spread data is missing columns: {missing_columns}"
        )

    # Check dates are correctly ordered
    if not df["date"].is_monotonic_increasing:
        raise ValueError(
            "Funding spread dates are not in ascending order."
        )

    # Check dates are unique
    if not df["date"].is_unique:
        raise ValueError(
            "Funding spread data contains duplicate dates."
        )

    # BLC and OIS values must be available
    if df["bank_yield"].isna().any():
        raise ValueError(
            "Funding spread data contains missing BLC yields."
        )

    if df["ois_yield"].isna().any():
        raise ValueError(
            "Funding spread data contains missing OIS yields."
        )

    # Only the first daily change should be missing
    missing_daily_changes = (
        df["spread_change_bp"]
        .isna()
        .sum()
    )

    if missing_daily_changes != 1:
        raise ValueError(
            "Expected exactly 1 missing daily spread change, "
            f"but found {missing_daily_changes}."
        )

    # The final 10 observations should not have forward 10-day losses
    missing_10d_losses = (
        df["realised_10d_loss_bp"]
        .isna()
        .sum()
    )

    if missing_10d_losses != 10:
        raise ValueError(
            "Expected exactly 10 missing forward 10-day losses, "
            f"but found {missing_10d_losses}."
        )

    print(
        "Funding spread validation passed: "
        f"{len(df):,} observations."
    )

    return True