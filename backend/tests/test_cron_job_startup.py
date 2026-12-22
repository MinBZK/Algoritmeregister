"""The 02:00 cronjob must not load the BERT model outside the job that needs it."""

import os
import subprocess
import sys
from pathlib import Path

import pytest


def _modules_after(statement: str) -> str:
    env = {**os.environ, "PYTHONPATH": str(Path.cwd()), "ENABLE_AUTH": "False"}
    result = subprocess.run(
        [
            sys.executable,
            "-c",
            f"{statement}; import sys; "
            "print(','.join(m for m in ('torch', 'transformers') if m in sys.modules))",
        ],
        capture_output=True,
        text=True,
        env=env,
        check=False,
    )
    assert result.returncode == 0, result.stderr
    return result.stdout.strip().splitlines()[-1] if result.stdout.strip() else ""


@pytest.mark.critical
def test_importing_the_cron_job_does_not_import_torch():
    loaded = _modules_after("import etl.cron_job")
    assert loaded == "", f"importing etl.cron_job pulled in: {loaded}"


@pytest.mark.critical
def test_importing_the_embeddings_job_does_not_import_torch():
    loaded = _modules_after("import etl.jobs.calculate_embeddings")
    assert loaded == "", f"importing etl.jobs.calculate_embeddings pulled in: {loaded}"


@pytest.mark.critical
def test_embeddings_job_runs_out_of_process(monkeypatch):
    import subprocess as subprocess_module

    from etl import cron_job

    calls: list[tuple[list[str], dict]] = []
    monkeypatch.setattr(subprocess_module, "run", lambda cmd, **kw: calls.append((cmd, kw)))
    cron_job.calculate_embeddings_in_subprocess()

    ((command, kwargs),) = calls
    assert command == [sys.executable, "-m", "etl.jobs.calculate_embeddings"]
    assert kwargs["check"] is True, "a failing embeddings job must fail the cronjob"


@pytest.mark.critical
def test_failing_embeddings_job_fails_the_cronjob(monkeypatch):
    import subprocess as subprocess_module

    from etl import cron_job

    def _fail(cmd, **kwargs):
        raise subprocess_module.CalledProcessError(1, cmd)

    monkeypatch.setattr(subprocess_module, "run", _fail)
    with pytest.raises(subprocess_module.CalledProcessError):
        cron_job.calculate_embeddings_in_subprocess()
