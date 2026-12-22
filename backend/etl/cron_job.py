import subprocess
import sys

sys.path.append("..")
from etl.jobs import (
    broken_link_reporter,
    reconcile_rag,
    refresh_glossary_markup,
    remove_expired_ak_previews,
    remove_intermediate_concepts,
)
from etl.logger import get_logger
from scripts.archive import add_precomputed_values

logger = get_logger(__name__)


def run_jobs(log, task):
    logger.info(f"Starting {log}")
    task()
    logger.info(f"Finished {log}")


def calculate_embeddings_in_subprocess() -> None:
    """Own process: the torch memory is only reclaimed when it exits."""
    subprocess.run([sys.executable, "-m", "etl.jobs.calculate_embeddings"], check=True)


def main():
    run_jobs("Calculate embeddings", calculate_embeddings_in_subprocess)
    run_jobs("Remove intermediate concepts", remove_intermediate_concepts.main)
    run_jobs("Update highlighted algorithms", add_precomputed_values.main)
    run_jobs("Generating broken link report", broken_link_reporter.main)
    run_jobs("Reconcile RAG index", reconcile_rag.main)
    run_jobs("Remove expired AK previews", remove_expired_ak_previews.main)
    run_jobs("Refresh woordenlijst markup", refresh_glossary_markup.main)


if __name__ == "__main__":
    main()
