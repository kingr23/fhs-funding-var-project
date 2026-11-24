import os

from sqlalchemy import text

from src.database import get_database_engine


TARGET_DATABASE = "fhs_funding_var_airflow"


EXPECTED_COUNTS = {
    "mart_model_comparison": 12,
    "mart_stress_regime_performance": 24,
    "mart_subperiod_performance": 36,
    "mart_risk_monitoring": 30282,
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

        for table_name, expected_count in (
            EXPECTED_COUNTS.items()
        ):

            query = text(
                f"""
                SELECT COUNT(*)
                FROM analytics.{table_name};
                """
            )

            actual_count = connection.execute(
                query
            ).scalar_one()

            print(
                f"{table_name}: "
                f"actual={actual_count}, "
                f"expected={expected_count}"
            )

            if actual_count != expected_count:
                raise RuntimeError(
                    f"{table_name} validation failed. "
                    f"Expected {expected_count}, "
                    f"received {actual_count}."
                )

    print(
        "Final Airflow/dbt validation "
        "passed successfully."
    )


if __name__ == "__main__":
    main()