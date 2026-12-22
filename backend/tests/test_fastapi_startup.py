"""FastAPI import must not load ML models or hit the network."""

import importlib
import os
import subprocess
import sys
from pathlib import Path

import pytest

from app.infrastructure.embeddings.bert import Embeddor


@pytest.mark.critical
def test_algoritme_controller_does_not_construct_embeddor_at_import(monkeypatch):
    def _blocked(self, model_id: str) -> None:
        raise AssertionError("Embeddor must not be constructed at import")

    monkeypatch.setattr(Embeddor, "__init__", _blocked)
    sys.modules.pop("app.controllers.algoritme", None)
    importlib.import_module("app.controllers.algoritme")


@pytest.mark.critical
def test_importing_the_app_does_not_import_torch():
    """torch + transformers cost 286 MB of RSS at import, on every API pod,
    for a model the serving path never uses: ``get_embeddor()`` is called only
    by ``embed_version()``, which has no callers outside tests. The local
    model belongs to the 02:00 cronjob (``etl/jobs/calculate_embeddings.py``)
    and one alembic migration.

    A subprocess, because the test session has already imported both.
    """
    env = {**os.environ, "PYTHONPATH": str(Path.cwd()), "ENABLE_AUTH": "False"}
    result = subprocess.run(
        [
            sys.executable,
            "-c",
            "import app.main, sys; "
            "print(','.join(m for m in ('torch', 'transformers') if m in sys.modules))",
        ],
        capture_output=True,
        text=True,
        env=env,
        check=False,
    )

    assert result.returncode == 0, result.stderr
    loaded = result.stdout.strip().splitlines()[-1] if result.stdout.strip() else ""
    assert loaded == "", f"importing app.main pulled in: {loaded}"
