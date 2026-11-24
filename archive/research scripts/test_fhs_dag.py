from airflow.sdk import dag, task
import pendulum


@dag(
    dag_id="test_fhs_dag",
    schedule=None,
    start_date=pendulum.datetime(2026, 11, 1, tz="UTC"),
    catchup=False,
    tags=["fhs-project"],
)
def test_fhs_pipeline():

    @task
    def start():
        print("FHS Airflow pipeline started successfully")

    @task
    def check_project():
        print("Project orchestration test passed")

    @task
    def finish():
        print("Airflow test DAG completed successfully")

    start() >> check_project() >> finish()


test_fhs_pipeline()