"""Embedding preprocessor must not depend on nltk.org at import time."""

import importlib
import sys

import nltk
import pytest


@pytest.mark.critical
def test_preprocessor_import_does_not_hit_nltk_download(monkeypatch, tmp_path):
    monkeypatch.setenv("NLTK_DATA_DIR", str(tmp_path))
    monkeypatch.setattr(nltk.data, "path", [str(tmp_path)])

    def _blocked_download(*_args, **_kwargs):
        raise AssertionError("nltk.download must not run at import")

    monkeypatch.setattr(nltk, "download", _blocked_download)

    sys.modules.pop("app.infrastructure.embeddings.preprocessor", None)
    preprocessor = importlib.import_module("app.infrastructure.embeddings.preprocessor")

    result = preprocessor.Preprocessor.preprocessing("de kat zit op de mat")
    tokens = result.split()
    assert tokens
    assert "de" not in tokens
    assert "op" not in tokens
