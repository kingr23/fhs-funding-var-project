from pathlib import Path

import pandas as pd


def find_spot_curve_sheet(file_path):
    """
    Find the full spot-curve worksheet in a Bank of England workbook.

    Sheets containing "short end" are excluded because the project uses the
    complete spot curve.
    """
    file_path = Path(file_path)
    xls = pd.ExcelFile(file_path)

    matches = [
        sheet
        for sheet in xls.sheet_names
        if "spot curve" in str(sheet).strip().lower()
        and "short end" not in str(sheet).strip().lower()
    ]

    if not matches:
        raise ValueError(
            f"No full spot-curve worksheet was found in {file_path.name}. "
            f"Available sheets: {xls.sheet_names}"
        )

    return matches[0]


def load_boe_curve(file_path, sheet_name=None):
    """
    Load and clean one Bank of England yield-curve workbook.

    Parameters
    ----------
    file_path : str or pathlib.Path
        Path to a Bank of England Excel workbook.
    sheet_name : str, optional
        Worksheet to load. When omitted, the full spot-curve worksheet is
        detected automatically.

    Returns
    -------
    pandas.DataFrame
        Clean daily yield-curve data with a ``date`` column.
    """
    file_path = Path(file_path)

    if not file_path.exists():
        raise FileNotFoundError(f"Workbook not found: {file_path}")

    if sheet_name is None:
        sheet_name = find_spot_curve_sheet(file_path)

    raw = pd.read_excel(
        file_path,
        sheet_name=sheet_name,
        header=None,
    )

    header_matches = raw.index[
        raw.iloc[:, 0]
        .astype(str)
        .str.strip()
        .str.lower()
        .eq("years:")
    ]

    if len(header_matches) == 0:
        raise ValueError(
            f"Could not find the 'years:' header row in {file_path.name}, "
            f"sheet '{sheet_name}'."
        )

    header_row = int(header_matches[0])

    df = pd.read_excel(
        file_path,
        sheet_name=sheet_name,
        header=header_row,
    )

    df = df.rename(columns={df.columns[0]: "date"})

    df["date"] = pd.to_datetime(
        df["date"],
        errors="coerce",
    )

    maturity_columns = df.columns[1:]

    # Remove weekends/holidays or metadata rows where every yield is missing.
    df = df.dropna(
        subset=maturity_columns,
        how="all",
    )

    # Remove rows whose first column is not a valid date.
    df = df.dropna(subset=["date"])

    df = (
        df.drop_duplicates(subset=["date"], keep="last")
        .sort_values("date")
        .reset_index(drop=True)
    )
    
    for column in df.columns[1:]:
        df[column] = pd.to_numeric(
            df[column],
            errors="coerce",
    )

    return df


def load_curve_files(file_paths):
    """
    Load and concatenate multiple Bank of England curve workbooks.

    Duplicate dates at file boundaries are retained only once.
    """
    frames = []

    for file_path in file_paths:
        file_path = Path(file_path)
        curve = load_boe_curve(file_path)
        curve["source_file"] = file_path.name
        frames.append(curve)

        print(f"Loaded {file_path.name}: {len(curve):,} rows")

    if not frames:
        raise ValueError("No curve files were supplied.")

    combined = pd.concat(
        frames,
        ignore_index=True,
        sort=False,
    )

    combined = (
        combined.drop_duplicates(subset=["date"], keep="last")
        .sort_values("date")
        .reset_index(drop=True)
    )

    return combined