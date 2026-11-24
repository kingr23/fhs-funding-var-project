from airflow.sdk import dag, task
import pendulum
import subprocess
from pathlib import Path


PROJECT_WSL = Path(
    "/mnt/c/Users/RSK_T14s/Documents/University/Major Project/"
    "fhs-funding-var-project"
)

PROJECT_WINDOWS = (
    r"C:\Users\RSK_T14s\Documents\University\Major Project"
    r"\fhs-funding-var-project"
)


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

$dbt = Join-Path $project ".venv-dbt\Scripts\dbt.exe"
$dbtProject = Join-Path $project "dbt"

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


@dag(
    dag_id="fhs_dbt_pipeline",
    schedule=None,
    start_date=pendulum.datetime(2026, 11, 1, tz="UTC"),
    catchup=False,
    max_active_runs=1,
    tags=["fhs-project", "dbt", "risk"],
)
def fhs_dbt_pipeline():

    @task
    def check_project():
        required_paths = [
            PROJECT_WSL / ".env",
            PROJECT_WSL / "dbt" / "dbt_project.yml",
            PROJECT_WSL / "dbt" / "profiles.yml",
            PROJECT_WSL / ".venv-dbt" / "Scripts" / "dbt.exe",
        ]

        missing = []

        for path in required_paths:
            if not path.exists():
                missing.append(str(path))
            else:
                print(f"Found: {path}")

        if missing:
            raise FileNotFoundError(
                "Required project files are missing:\n"
                + "\n".join(missing)
            )

        print("Project structure check passed.")

    @task
    def dbt_debug():
        print("Running dbt debug...")
        run_dbt_command("debug")
        print("dbt debug completed successfully.")

    @task
    def dbt_run():
        print("Running dbt models...")
        run_dbt_command("run")
        print("dbt run completed successfully.")

    @task
    def dbt_test():
        print("Running dbt data-quality tests...")
        run_dbt_command("test")
        print("dbt test completed successfully.")

    @task
    def pipeline_complete():
        print("FHS dbt analytics pipeline completed successfully.")

    (
        check_project()
        >> dbt_debug()
        >> dbt_run()
        >> dbt_test()
        >> pipeline_complete()
    )


fhs_dbt_pipeline()