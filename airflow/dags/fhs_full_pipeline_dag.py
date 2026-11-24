from airflow.sdk import dag, task
from airflow.providers.standard.operators.trigger_dagrun import (
    TriggerDagRunOperator,
)

import pendulum
import subprocess
from pathlib import Path


# ============================================================
# Project configuration
# ============================================================

PROJECT_WSL = Path(
    "/mnt/c/Users/RSK_T14s/Documents/University/Major Project/"
    "fhs-funding-var-project"
)

PROJECT_WINDOWS = (
    r"C:\Users\RSK_T14s\Documents\University\Major Project"
    r"\fhs-funding-var-project"
)

PYTHON_WINDOWS = r"C:\Users\RSK_T14s\anaconda3\python.exe"

# IMPORTANT:
# This DAG must only rebuild the clean Airflow database.
TARGET_DATABASE = "fhs_funding_var_airflow"


# ============================================================
# Helper: run existing Windows Python scripts from WSL/Airflow
# ============================================================

def run_windows_python(script_name, *arguments):

    argument_string = " ".join(
        f'"{argument}"'
        for argument in arguments
    )

    powershell_script = rf"""
$ErrorActionPreference = "Stop"

$project = "{PROJECT_WINDOWS}"

Set-Location $project


# ------------------------------------------------------------
# Load existing .env variables
# ------------------------------------------------------------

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


# ------------------------------------------------------------
# SAFETY:
# Override the database for this Airflow task only.
# ------------------------------------------------------------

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
Write-Host "Target database: $env:DB_NAME"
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
# DAG 1
# ============================================================

@dag(
    dag_id="fhs_full_pipeline",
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
        "full-pipeline",
        "model-production",
    ],
)
def fhs_full_pipeline():

    # ========================================================
    # DATA STAGE
    # ========================================================

    @task
    def safety_check():

        required_files = [
            PROJECT_WSL / ".env",
            PROJECT_WSL / "run_data_pipeline.py",
            PROJECT_WSL / "run_multitenor_data_pipeline.py",
            PROJECT_WSL / "run_reset_airflow_database.py",
            PROJECT_WSL / "run_validate_airflow_data.py",
            PROJECT_WSL / "run_model_pipeline.py",
            PROJECT_WSL / "run_parametric_model_pipeline.py",
            PROJECT_WSL / "run_gjr_model_pipeline.py",
            PROJECT_WSL / "run_validate_airflow_models.py",
        ]

        missing_files = [
            str(path)
            for path in required_files
            if not path.exists()
        ]

        if missing_files:
            raise FileNotFoundError(
                "Required files are missing:\n"
                + "\n".join(missing_files)
            )

        # ----------------------------------------------------
        # Critical safety guard
        # ----------------------------------------------------

        if TARGET_DATABASE != "fhs_funding_var_airflow":
            raise RuntimeError(
                "Safety check failed. "
                "Unexpected target database."
            )

        print("Safety check passed.")
        print(
            f"Airflow target database: "
            f"{TARGET_DATABASE}"
        )

    @task
    def reset_pipeline_database():

        run_windows_python(
            "run_reset_airflow_database.py"
        )

    @task
    def load_1y_data():

        run_windows_python(
            "run_data_pipeline.py"
        )

    @task
    def load_multitenor_data():

        run_windows_python(
            "run_multitenor_data_pipeline.py"
        )

    @task
    def validate_loaded_data():

        run_windows_python(
            "run_validate_airflow_data.py"
        )

    # ========================================================
    # MODEL STAGE
    # ========================================================

    @task
    def run_fhs(tenor):

        run_windows_python(
            "run_model_pipeline.py",
            tenor,
        )

    @task
    def run_parametric(tenor):

        run_windows_python(
            "run_parametric_model_pipeline.py",
            tenor,
        )

    @task
    def run_gjr(tenor):

        run_windows_python(
            "run_gjr_model_pipeline.py",
            tenor,
        )

    @task
    def validate_models():

        run_windows_python(
            "run_validate_airflow_models.py"
        )

    @task
    def model_stage_complete():

        print(
            "All 12 production model jobs "
            "completed and validated."
        )

    # ========================================================
    # CREATE DATA TASKS
    # ========================================================

    safety = safety_check()

    reset = reset_pipeline_database()

    load_1y = load_1y_data()

    load_multi = load_multitenor_data()

    validate_data = validate_loaded_data()

    # ========================================================
    # CREATE FHS TASKS
    # ========================================================

    fhs_6m = run_fhs.override(
        task_id="fhs_6m"
    )("6M")

    fhs_1y = run_fhs.override(
        task_id="fhs_1y"
    )("1Y")

    fhs_2y = run_fhs.override(
        task_id="fhs_2y"
    )("2Y")

    fhs_5y = run_fhs.override(
        task_id="fhs_5y"
    )("5Y")

    # ========================================================
    # CREATE PARAMETRIC TASKS
    # ========================================================

    parametric_6m = run_parametric.override(
        task_id="parametric_6m"
    )("6M")

    parametric_1y = run_parametric.override(
        task_id="parametric_1y"
    )("1Y")

    parametric_2y = run_parametric.override(
        task_id="parametric_2y"
    )("2Y")

    parametric_5y = run_parametric.override(
        task_id="parametric_5y"
    )("5Y")

    # ========================================================
    # CREATE GJR-GARCH TASKS
    # ========================================================

    gjr_6m = run_gjr.override(
        task_id="gjr_6m"
    )("6M")

    gjr_1y = run_gjr.override(
        task_id="gjr_1y"
    )("1Y")

    gjr_2y = run_gjr.override(
        task_id="gjr_2y"
    )("2Y")

    gjr_5y = run_gjr.override(
        task_id="gjr_5y"
    )("5Y")

    # ========================================================
    # MODEL VALIDATION
    # ========================================================

    validate_model_results = validate_models()

    finish_models = model_stage_complete()

    # ========================================================
    # TRIGGER DAG 2
    # ========================================================

    trigger_postprocessing = TriggerDagRunOperator(
        task_id="trigger_postprocessing",
        trigger_dag_id="fhs_postprocessing_pipeline",
        wait_for_completion=False,
    )

    # ========================================================
    # DEPENDENCIES
    # ========================================================

    (
        safety
        >> reset
        >> load_1y
        >> load_multi
        >> validate_data
    )

    # Sequential model execution avoids launching all twelve
    # simulation-heavy jobs simultaneously on the laptop.

    (
        validate_data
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
        >> validate_model_results
        >> finish_models
        >> trigger_postprocessing
    )


# ============================================================
# Register DAG
# ============================================================

fhs_full_pipeline()