import os

from sqlalchemy import text

from src.database import get_database_engine


TARGET_DATABASE = "fhs_funding_var_airflow"

EXPECTED_MODEL_RUNS = 12
EXPECTED_TESTS_PER_RUN = 33
EXPECTED_TOTAL_TESTS = (
    EXPECTED_MODEL_RUNS
    * EXPECTED_TESTS_PER_RUN
)


def main():
    current_database = os.getenv("DB_NAME")

    if current_database != TARGET_DATABASE:
        raise RuntimeError(
            f"Expected DB_NAME={TARGET_DATABASE}, "
            f"but received DB_NAME={current_database}."
        )

    engine = get_database_engine()

    with engine.connect() as connection:

        total_results = connection.execute(
            text(
                """
                SELECT COUNT(*)
                FROM backtest_results;
                """
            )
        ).scalar_one()

        print(
            f"Total backtest rows: "
            f"{total_results}"
        )

        if total_results != EXPECTED_TOTAL_TESTS:
            raise RuntimeError(
                f"Expected {EXPECTED_TOTAL_TESTS} "
                f"backtest rows, "
                f"found {total_results}."
            )

        results = connection.execute(
            text(
                """
                SELECT
                    mr.run_id,
                    mr.model_name,
                    mr.tenor,
                    COUNT(br.backtest_id)
                        AS backtest_count
                FROM model_runs mr
                LEFT JOIN backtest_results br
                    ON mr.run_id = br.run_id
                GROUP BY
                    mr.run_id,
                    mr.model_name,
                    mr.tenor
                ORDER BY
                    mr.run_id;
                """
            )
        ).fetchall()

        if len(results) != EXPECTED_MODEL_RUNS:
            raise RuntimeError(
                f"Expected {EXPECTED_MODEL_RUNS} "
                f"model runs, found {len(results)}."
            )

        for row in results:

            print(
                f"run_id={row.run_id}, "
                f"model={row.model_name}, "
                f"tenor={row.tenor}, "
                f"backtests={row.backtest_count}"
            )

            if (
                row.backtest_count
                != EXPECTED_TESTS_PER_RUN
            ):
                raise RuntimeError(
                    f"run_id={row.run_id} has "
                    f"{row.backtest_count} "
                    f"backtests; expected "
                    f"{EXPECTED_TESTS_PER_RUN}."
                )

    print(
        "All Airflow backtesting "
        "validation checks passed."
    )


if __name__ == "__main__":
    main()