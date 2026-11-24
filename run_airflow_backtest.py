import argparse
import os
import subprocess
import sys
from pathlib import Path

from sqlalchemy import text

from src.database import get_database_engine


TARGET_DATABASE = "fhs_funding_var_airflow"

PROJECT_ROOT = Path(__file__).resolve().parent


def main():
    parser = argparse.ArgumentParser()

    parser.add_argument(
        "model_name",
        type=str,
    )

    parser.add_argument(
        "tenor",
        type=str,
    )

    args = parser.parse_args()

    current_database = os.getenv("DB_NAME")

    if current_database != TARGET_DATABASE:
        raise RuntimeError(
            f"Expected DB_NAME={TARGET_DATABASE}, "
            f"but received DB_NAME={current_database}."
        )

    engine = get_database_engine()

    with engine.connect() as connection:
        run_id = connection.execute(
            text(
                """
                SELECT run_id
                FROM model_runs
                WHERE model_name = :model_name
                  AND tenor = :tenor
                  AND status IN (
                      'completed',
                      'completed_with_warnings'
                  )
                ORDER BY run_id DESC
                LIMIT 1;
                """
            ),
            {
                "model_name": args.model_name,
                "tenor": args.tenor,
            },
        ).scalar_one_or_none()

    if run_id is None:
        raise RuntimeError(
            f"No completed run found for "
            f"{args.model_name} / {args.tenor}"
        )

    print(
        f"Discovered run_id={run_id} "
        f"for {args.model_name} / {args.tenor}"
    )

    subprocess.run(
        [
            sys.executable,
            str(
                PROJECT_ROOT
                / "run_backtest_pipeline.py"
            ),
            str(run_id),
        ],
        cwd=PROJECT_ROOT,
        check=True,
    )

    print(
        f"Backtesting completed for "
        f"run_id={run_id}"
    )


if __name__ == "__main__":
    main()