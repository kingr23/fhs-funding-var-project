import os

from sqlalchemy import text

from src.database import get_database_engine


TARGET_DATABASE = "fhs_funding_var_airflow"


def main():
    current_database = os.getenv("DB_NAME")

    if current_database != TARGET_DATABASE:
        raise RuntimeError(
            f"Safety check failed. Expected DB_NAME={TARGET_DATABASE}, "
            f"but received DB_NAME={current_database}. "
            "Refusing to reset the database."
        )

    engine = get_database_engine()

    with engine.begin() as connection:
        connection.execute(
            text(
                """
                TRUNCATE TABLE
                    backtest_results,
                    var_forecasts,
                    model_runs,
                    funding_spreads
                RESTART IDENTITY CASCADE;
                """
            )
        )

    print(f"Safely reset database: {TARGET_DATABASE}")


if __name__ == "__main__":
    main()