from airflow.sdk import dag, task

import pendulum
import subprocess
from pathlib import Path


# ============================================================
# Configuration
# ============================================================

PROJECT_WSL = Path(
    "/mnt/c/Users/RSK_T14s/Documents/University/Major Project/"
    "fhs-funding-var-project"
)

PROJECT_WINDOWS = (
    r"C:\Users\RSK_T14s\Documents\University\Major Project"
    r"\fhs-funding-var-project"
)

PYTHON_WINDOWS = (
    r"C:\Users\RSK_T14s\anaconda3\python.exe"
)

DBT_WINDOWS = (
    r"C:\Users\RSK_T14s\Documents\University\Major Project"
    r"\fhs-funding-var-project"
    r"\.venv-dbt\Scripts\dbt.exe"
)

TARGET_DATABASE = "fhs_funding_var_airflow"


# ============================================================
# Run Python project scripts
# ============================================================

def run_windows_python(
    script_name,
    *arguments,
):

    argument_string = " ".join(
        f'"{argument}"'
        for argument in arguments
    )

    powershell_script = rf"""
$ErrorActionPreference = "Stop"

$project = "{PROJECT_WINDOWS}"

Set-Location $project

Get-Content ".env" | ForEach-Object {{
    if ($_ -match '^\s*([^#][^=]*)=(.*)$') {{

        $name = $matches[1].Trim()
        $value = $matches[2].Trim()

        [Environment]::SetEnvironmentVariable(
            $name,
            $value,
            "Process"
        )
    }}
}}

# Force this DAG to use only the rebuilt database.
[Environment]::SetEnvironmentVariable(
    "DB_NAME",
    "{TARGET_DATABASE}",
    "Process"
)

$python = "{PYTHON_WINDOWS}"
$script = Join-Path $project "{script_name}"

Write-Host "========================================"
Write-Host "Script: $script"
Write-Host "Arguments: {argument_string}"
Write-Host "Database: $env:DB_NAME"
Write-Host "========================================"

& $python $script {argument_string}

if ($LASTEXITCODE -ne 0) {{
    exit $LASTEXITCODE
}}
"""

    subprocess.run(
        [
            "powershell.exe",
            "-NoProfile",
            "-Command",
            powershell_script,
        ],
        check=True,
    )


# ============================================================
# Run dbt
# ============================================================

def run_dbt_command(command):

    powershell_script = rf"""
$ErrorActionPreference = "Stop"

$project = "{PROJECT_WINDOWS}"

Set-Location $project

Get-Content ".env" | ForEach-Object {{
    if ($_ -match '^\s*([^#][^=]*)=(.*)$') {{

        $name = $matches[1].Trim()
        $value = $matches[2].Trim()

        [Environment]::SetEnvironmentVariable(
            $name,
            $value,
            "Process"
        )
    }}
}}

# Use the Airflow rebuild database.
[Environment]::SetEnvironmentVariable(
    "DB_NAME",
    "{TARGET_DATABASE}",
    "Process"
)

$dbt = "{DBT_WINDOWS}"
$dbtProject = Join-Path $project "dbt"

Write-Host "========================================"
Write-Host "dbt command: {command}"
Write-Host "Database: $env:DB_NAME"
Write-Host "========================================"

& $dbt {command} `
    --project-dir $dbtProject `
    --profiles-dir $dbtProject

if ($LASTEXITCODE -ne 0) {{
    exit $LASTEXITCODE
}}
"""

    subprocess.run(
        [
            "powershell.exe",
            "-NoProfile",
            "-Command",
            powershell_script,
        ],
        check=True,
    )


# ============================================================
# DAG 2
# ============================================================

@dag(
    dag_id="fhs_postprocessing_pipeline",
    schedule=None,
    start_date=pendulum.datetime(
        2026,
        11,
        1,
        tz="UTC",
    ),
    catchup=False,
    max_active_runs=1,
    tags=[
        "fhs-project",
        "backtesting",
        "dbt",
        "postprocessing",
    ],
)
def fhs_postprocessing_pipeline():

    # ========================================================
    # Safety check
    # ========================================================

    @task
    def safety_check():

        required_files = [
            PROJECT_WSL / ".env",
            PROJECT_WSL / "run_airflow_backtest.py",
            PROJECT_WSL
            / "run_validate_airflow_backtests.py",
            PROJECT_WSL
            / "run_validate_airflow_final.py",
            PROJECT_WSL
            / "run_backtest_pipeline.py",
            PROJECT_WSL
            / "dbt"
            / "dbt_project.yml",
            PROJECT_WSL
            / "dbt"
            / "profiles.yml",
        ]

        missing = [
            str(path)
            for path in required_files
            if not path.exists()
        ]

        if missing:
            raise FileNotFoundError(
                "Required files missing:\n"
                + "\n".join(missing)
            )

        if (
            TARGET_DATABASE
            != "fhs_funding_var_airflow"
        ):
            raise RuntimeError(
                "Unexpected database target."
            )

        print("Post-processing safety check passed.")
        print(
            f"Target database: "
            f"{TARGET_DATABASE}"
        )

    # ========================================================
    # Backtest task
    # ========================================================

    @task
    def run_backtest(
        model_name,
        tenor,
    ):

        run_windows_python(
            "run_airflow_backtest.py",
            model_name,
            tenor,
        )

    # ========================================================
    # Backtest validation
    # ========================================================

    @task
    def validate_backtests():

        run_windows_python(
            "run_validate_airflow_backtests.py"
        )

    # ========================================================
    # dbt tasks
    # ========================================================

    @task
    def dbt_debug():

        run_dbt_command(
            "debug"
        )

    @task
    def dbt_run():

        run_dbt_command(
            "run"
        )

    @task
    def dbt_test():

        run_dbt_command(
            "test"
        )

    # ========================================================
    # Final validation
    # ========================================================

    @task
    def final_validation():

        run_windows_python(
            "run_validate_airflow_final.py"
        )

    @task
    def pipeline_complete():

        print(
            "FHS post-processing pipeline "
            "completed successfully."
        )

    # ========================================================
    # Create tasks
    # ========================================================

    safety = safety_check()

    # --------------------------------------------------------
    # FHS
    # --------------------------------------------------------

    fhs_6m = run_backtest.override(
        task_id="backtest_fhs_6m"
    )(
        "FHS_AR3_GARCH11_T",
        "6M",
    )

    fhs_1y = run_backtest.override(
        task_id="backtest_fhs_1y"
    )(
        "FHS_AR3_GARCH11_T",
        "1Y",
    )

    fhs_2y = run_backtest.override(
        task_id="backtest_fhs_2y"
    )(
        "FHS_AR3_GARCH11_T",
        "2Y",
    )

    fhs_5y = run_backtest.override(
        task_id="backtest_fhs_5y"
    )(
        "FHS_AR3_GARCH11_T",
        "5Y",
    )

    # --------------------------------------------------------
    # Parametric
    # --------------------------------------------------------

    parametric_6m = run_backtest.override(
        task_id="backtest_parametric_6m"
    )(
        "PARAMETRIC_AR3_GARCH11_T",
        "6M",
    )

    parametric_1y = run_backtest.override(
        task_id="backtest_parametric_1y"
    )(
        "PARAMETRIC_AR3_GARCH11_T",
        "1Y",
    )

    parametric_2y = run_backtest.override(
        task_id="backtest_parametric_2y"
    )(
        "PARAMETRIC_AR3_GARCH11_T",
        "2Y",
    )

    parametric_5y = run_backtest.override(
        task_id="backtest_parametric_5y"
    )(
        "PARAMETRIC_AR3_GARCH11_T",
        "5Y",
    )

    # --------------------------------------------------------
    # GJR-GARCH
    # --------------------------------------------------------

    gjr_6m = run_backtest.override(
        task_id="backtest_gjr_6m"
    )(
        "AR3_GJR_GARCH11_T",
        "6M",
    )

    gjr_1y = run_backtest.override(
        task_id="backtest_gjr_1y"
    )(
        "AR3_GJR_GARCH11_T",
        "1Y",
    )

    gjr_2y = run_backtest.override(
        task_id="backtest_gjr_2y"
    )(
        "AR3_GJR_GARCH11_T",
        "2Y",
    )

    gjr_5y = run_backtest.override(
        task_id="backtest_gjr_5y"
    )(
        "AR3_GJR_GARCH11_T",
        "5Y",
    )

    validate_bt = validate_backtests()

    debug = dbt_debug()

    run = dbt_run()

    test = dbt_test()

    validate_final = final_validation()

    finish = pipeline_complete()

    # ========================================================
    # Dependencies
    # ========================================================

    (
        safety
        >> fhs_6m
        >> fhs_1y
        >> fhs_2y
        >> fhs_5y
        >> parametric_6m
        >> parametric_1y
        >> parametric_2y
        >> parametric_5y
        >> gjr_6m
        >> gjr_1y
        >> gjr_2y
        >> gjr_5y
        >> validate_bt
        >> debug
        >> run
        >> test
        >> validate_final
        >> finish
    )


# ============================================================
# Register DAG
# ============================================================

fhs_postprocessing_pipeline()