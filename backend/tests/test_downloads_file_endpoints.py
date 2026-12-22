"""The four file-download endpoints (`get_file_all`, `get_file_one`, and
their `_published_history` variants) were entirely untested -- 0% on the
lines that pick `which_version` and forward `lars`. `generate_download_file`
itself already has its own controller-level tests; here we only verify the
router wires the right arguments through, and that a locked semaphore
produces a 503 rather than a queued/blocking request.
"""

import csv
import io

import pytest
from fastapi import Response
from fastapi.testclient import TestClient

from app.main import app
from app.public_rate_limiter import public_limiter
from app.routers.public import downloads


@pytest.fixture(autouse=True)
def _reset_rate_limiter():
    public_limiter.reset()


@pytest.fixture
def fake_download(monkeypatch):
    calls = []

    def fake(db, lang, **kwargs):
        calls.append(kwargs)
        return Response(content=b"fake-file", media_type="text/csv")

    monkeypatch.setattr(downloads, "generate_download_file", fake)
    return calls


client = TestClient(app)


class TestGetFileAll:
    def test_forwards_the_published_version_and_filetype(self, fake_download):
        response = client.get("/api/downloads/NLD?filetype=csv")

        assert response.status_code == 200
        assert fake_download == [{"which_version": "published", "file_type": "csv"}]

    def test_returns_503_when_the_semaphore_is_locked(self, fake_download, monkeypatch):
        monkeypatch.setattr(downloads._download_semaphore, "locked", lambda: True)

        response = client.get("/api/downloads/NLD?filetype=csv")

        assert response.status_code == 503
        assert fake_download == []


class TestGetFileAllPublishedHistory:
    def test_forwards_the_published_history_version(self, fake_download):
        response = client.get("/api/downloads/history/NLD?filetype=excel")

        assert response.status_code == 200
        assert fake_download == [{"which_version": "published_history", "file_type": "excel"}]

    def test_returns_503_when_the_semaphore_is_locked(self, fake_download, monkeypatch):
        monkeypatch.setattr(downloads._download_semaphore, "locked", lambda: True)

        response = client.get("/api/downloads/history/NLD?filetype=excel")

        assert response.status_code == 503
        assert fake_download == []


class TestGetFileOne:
    def test_forwards_the_lars_code_and_published_version(self, fake_download):
        response = client.get("/api/downloads/algorithms/00000001/NLD?filetype=csv")

        assert response.status_code == 200
        assert fake_download == [
            {"lars": "00000001", "which_version": "published", "file_type": "csv"}
        ]

    def test_returns_503_when_the_semaphore_is_locked(self, fake_download, monkeypatch):
        monkeypatch.setattr(downloads._download_semaphore, "locked", lambda: True)

        response = client.get("/api/downloads/algorithms/00000001/NLD?filetype=csv")

        assert response.status_code == 503
        assert fake_download == []


class TestGetFileOnePublishedHistory:
    def test_forwards_the_lars_code_and_published_history_version(self, fake_download):
        response = client.get("/api/downloads/history/algorithms/00000001/NLD?filetype=excel")

        assert response.status_code == 200
        assert fake_download == [
            {
                "lars": "00000001",
                "which_version": "published_history",
                "file_type": "excel",
            }
        ]

    def test_returns_503_when_the_semaphore_is_locked(self, fake_download, monkeypatch):
        monkeypatch.setattr(downloads._download_semaphore, "locked", lambda: True)

        response = client.get("/api/downloads/history/algorithms/00000001/NLD?filetype=excel")

        assert response.status_code == 503
        assert fake_download == []


class TestRealFileComesBackWhole:
    """The tests above stub ``generate_download_file``, so nothing here
    exercised the response itself. It is now streamed from the buffer the
    writers filled, instead of being copied into a second one, and a chunked
    body that arrives truncated would still look like a 200 to those stubs.
    """

    def setup_class(self):
        from pathlib import Path

        from app.middleware.middleware import get_db
        from tests.test_smart_search import ConfigMockDB

        self.db = next(get_db())
        ConfigMockDB.algoritme_version_json_to_db(
            Path("tests/file_download/file_download_test_data.json"), self.db
        )

    def teardown_class(self):
        from sqlalchemy import delete

        from app import models

        self.db.execute(delete(models.Organisation))
        self.db.execute(delete(models.PrecomputedValues))
        self.db.execute(delete(models.AlgoritmeVersion))
        self.db.execute(delete(models.Algoritme))
        self.db.commit()
        self.db.close()

    def test_csv_body_is_a_complete_parsable_file(self):
        response = client.get("/api/downloads/NLD?filetype=csv")

        assert response.status_code == 200
        assert response.headers["content-disposition"].startswith("attachment")

        text = response.content.decode("utf-8-sig")
        rows = list(csv.reader(io.StringIO(text)))
        assert len(rows) >= 2, "header plus at least one algorithm"
        assert "algorithm_id" in rows[0]
        # A truncated stream would cut mid-row and leave a ragged last line.
        assert len(rows[-1]) == len(rows[0])

    def test_excel_body_is_a_complete_openable_workbook(self):
        import openpyxl

        response = client.get("/api/downloads/NLD?filetype=excel")

        assert response.status_code == 200
        assert response.headers["content-disposition"].startswith("attachment")

        # A truncated xlsx is a truncated zip, and openpyxl refuses to open it.
        book = openpyxl.load_workbook(io.BytesIO(response.content))
        assert book.sheetnames
        assert any(sheet.max_row > 0 for sheet in book.worksheets)

    def test_body_matches_the_buffer_the_writers_produced(self):
        """Byte-for-byte, for the format that is deterministic."""
        from app.controllers import file_download
        from app.schemas.misc import Language

        rows = file_download.get_download_data(self.db, None, None, Language.NLD, "published")
        expected = file_download.generate_download_stream(rows, Language.NLD, "csv").getvalue()

        response = client.get("/api/downloads/NLD?filetype=csv")

        assert response.content == expected


class TestGetFileSelection:
    @pytest.mark.critical
    @pytest.mark.parametrize(
        ("path", "which_version"),
        [("/api/downloads/NLD", "published"), ("/api/downloads/history/NLD", "published_history")],
    )
    def test_forwards_the_search_with_the_version(self, fake_download, path, which_version):
        response = client.post(
            f"{path}?filetype=csv",
            json={"searchtext": "chatbot", "organisationtype": "gemeente", "page": 3},
        )

        assert response.status_code == 200
        [call] = fake_download
        assert call["which_version"] == which_version
        assert call["file_type"] == "csv"
        assert call["search"].searchtext == "chatbot"
        assert call["search"].organisationtype == "gemeente"

    def test_returns_503_when_the_semaphore_is_locked(self, fake_download, monkeypatch):
        monkeypatch.setattr(downloads._download_semaphore, "locked", lambda: True)

        response = client.post("/api/downloads/NLD?filetype=excel", json={})

        assert response.status_code == 503
        assert fake_download == []

    def test_refuses_an_unknown_filetype(self, fake_download):
        response = client.post("/api/downloads/NLD?filetype=pdf", json={})

        assert response.status_code == 422
        assert fake_download == []
