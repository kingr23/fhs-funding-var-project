import os

from sqlalchemy import text

from src.database import get_database_engine


TARGET_DATABASE = "fhs_funding_var_airflow"

EXPECTED_ROWS = {
    "6M": 3284,
    "1Y": 3284,
    "2Y": 3285,
    "5Y": 3285,
}


def main():
    current_database = os.getenv("DB_NAME")

    if current_database != TARGET_DATABASE:
        raise RuntimeError(
            f"Expected DB_NAME={TARGET_DATABASE}, "
            f"but received DB_NAME={current_database}."
        )

    engine = get_database_engine()

    with engine.connect() as connection:

        tenor_rows = connection.execute(
            text(
                """
                SELECT
                    tenor,
                    COUNT(*) AS row_count
                FROM funding_spreads
                GROUP BY tenor
                ORDER BY tenor;
                """
            )
        ).fetchall()

        actual_rows = {
            row.tenor: row.row_count
            for row in tenor_rows
        }

        print("Funding spread row counts:")

        for tenor, expected_count in EXPECTED_ROWS.items():
            actual_count = actual_rows.get(tenor)

            print(
                f"{tenor}: actual={actual_count}, "
                f"expected={expected_count}"
            )

            if actual_count != expected_count:
                raise RuntimeError(
                    f"{tenor} validation failed. "
                    f"Expected {expected_count}, "
                    f"received {actual_count}."
                )

        model_count = connection.execute(
            text("SELECT COUNT(*) FROM model_runs;")
        ).scalar_one()

        forecast_count = connection.execute(
            text("SELECT COUNT(*) FROM var_forecasts;")
        ).scalar_one()

        backtest_count = connection.execute(
            text("SELECT COUNT(*) FROM backtest_results;")
        ).scalar_one()

        if model_count != 0:
            raise RuntimeError(
                f"model_runs should still be empty, found {model_count} rows."
            )

        if forecast_count != 0:
            raise RuntimeError(
                f"var_forecasts should still be empty, "
                f"found {forecast_count} rows."
            )

        if backtest_count != 0:
            raise RuntimeError(
                f"backtest_results should still be empty, "
                f"found {backtest_count} rows."
            )

    print("Airflow data-stage validation passed successfully.")


if __name__ == "__main__":
    main()