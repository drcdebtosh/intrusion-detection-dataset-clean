"""
CIC-IDS2017 pipeline DAG.

One task per pipeline step, run strictly in order:

  check_raw_files -> merge_and_deduplicate -> clean_and_separate_target
      -> reduce_features -> split_scale_encode -> validate_outputs -> load_to_postgres

validate_outputs runs validate.py (33 data-quality checks). If any check fails, the
task fails and load_to_postgres never runs, so bad data cannot reach the warehouse.

The DAG has no schedule: the dataset is static, so you trigger it by hand from the
Airflow UI. The project folder is mounted at /opt/airflow/project in the container.
"""
from __future__ import annotations

from datetime import datetime, timedelta

from airflow.providers.standard.operators.bash import BashOperator
from airflow.sdk import DAG

PROJECT_DIR = "/opt/airflow/project"

default_args = {
    "owner": "debatosh",
    "retries": 1,
    "retry_delay": timedelta(minutes=2),
}


def script_task(task_id: str, script: str, timeout_minutes: int) -> BashOperator:
    """Run one pipeline script from the project folder."""
    return BashOperator(
        task_id=task_id,
        bash_command=f"cd {PROJECT_DIR} && python {script}",
        execution_timeout=timedelta(minutes=timeout_minutes),
    )


with DAG(
    dag_id="cicids2017_pipeline",
    description="CIC-IDS2017: merge, clean, reduce, split, validate, load to PostgreSQL",
    start_date=datetime(2026, 12, 1),
    schedule=None,          # manual trigger only
    catchup=False,
    max_active_runs=1,      # never run two copies of this pipeline at once
    default_args=default_args,
    tags=["cicids2017", "data-engineering"],
    doc_md=__doc__,
) as dag:

    check_raw_files = BashOperator(
        task_id="check_raw_files",
        bash_command=(
            f"cd {PROJECT_DIR} && "
            "n=$(ls *.pcap_ISCX.csv 2>/dev/null | wc -l) && "
            'echo "found $n raw CSV files" && [ "$n" -eq 8 ]'
        ),
        retries=0,   # a missing input will not fix itself, so fail fast
    )

    merge = script_task("merge_and_deduplicate", "merge_and_clean.py", 30)
    clean = script_task("clean_and_separate_target", "preprocess.py", 30)
    reduce = script_task("reduce_features", "correlation_reduction.py", 30)
    split = script_task("split_scale_encode", "scale_and_split.py", 30)
    validate = script_task("validate_outputs", "validate.py", 20)
    load = script_task("load_to_postgres", "load_to_postgres.py", 20)

    check_raw_files >> merge >> clean >> reduce >> split >> validate >> load
