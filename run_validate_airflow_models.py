import os

from sqlalchemy import text

from src.database import get_database_engine


TARGET_DATABASE = "fhs_funding_var_airflow"

EXPECTED_FORECASTS_PER_TENOR = {
    "6M": 2523,
    "1Y": 2523,
    "2Y": 2524,
    "5Y": 2524,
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

        model_count = connection.execute(
            text("SELECT COUNT(*) FROM model_runs;")
        ).scalar_one()

        print(f"Model runs found: {model_count}")

        if model_count != 12:
            raise RuntimeError(
                f"Expected exactly 12 model runs, "
                f"but found {model_count}."
            )

        incomplete_runs = connection.execute(
            text(
                """
                SELECT COUNT(*)
                FROM model_runs
                WHERE status NOT IN (
                    'completed',
                    'completed_with_warnings'
                );
                """
            )
        ).scalar_one()

        if incomplete_runs != 0:
            raise RuntimeError(
                f"Found {incomplete_runs} incomplete model runs."
            )

        forecast_counts = connection.execute(
            text(
                """
                SELECT
                    mr.run_id,
                    mr.model_name,
                    mr.tenor,
                    COUNT(vf.forecast_id) AS forecast_count
                FROM model_runs mr
                LEFT JOIN var_forecasts vf
                    ON mr.run_id = vf.run_id
                GROUP BY
                    mr.run_id,
                    mr.model_name,
                    mr.tenor
                ORDER BY
                    mr.tenor,
                    mr.model_name;
                """
            )
        ).fetchall()

        print("\nForecast counts by model run:")

        for row in forecast_counts:
            expected_count = EXPECTED_FORECASTS_PER_TENOR.get(
                row.tenor
            )

            print(
                f"run_id={row.run_id}, "
                f"model={row.model_name}, "
                f"tenor={row.tenor}, "
                f"forecasts={row.forecast_count}, "
                f"expected={expected_count}"
            )

            if row.forecast_count != expected_count:
                raise RuntimeError(
                    f"Forecast validation failed for "
                    f"run_id={row.run_id}. "
                    f"Expected {expected_count}, "
                    f"received {row.forecast_count}."
                )

        backtest_count = connection.execute(
            text(
                "SELECT COUNT(*) FROM backtest_results;"
            )
        ).scalar_one()

        if backtest_count != 0:
            raise RuntimeError(
                "Backtesting has not started yet, "
                f"but found {backtest_count} rows."
            )

    print("\nAirflow model-stage validation passed.")


if __name__ == "__main__":
    main()