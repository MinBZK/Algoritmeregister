"""`app/routers/downloads.py` (the aanleverapi download endpoints, distinct
from `app/routers/public/downloads.py`) was almost entirely untested (14%).
`get_file_one` had a real bug found while writing these tests: it did
`return HTTPException(404)` instead of `raise HTTPException(404)` -- a
missing org/algorithm/ownership mismatch silently produced a 200 response
whose body was a serialized exception object, not an actual 404. Fixed.

Controllers/repositories are monkeypatched; no real DB needed. Auth
(`Authoriser`/`get_current_user`) is enforced via router-decorator
`dependencies=`, not a parameter the view functions themselves consume for
`get_file_one`, so calling the functions directly is auth-free -- same
pattern as `app/routers/templates.py`/`app/routers/user.py`.
"""

from types import SimpleNamespace

import pytest
from fastapi import HTTPException

from app.crud.algoritme import AlgoritmeRepository
from app.crud.organisation import OrganisationRepository
from app.routers import downloads


class _FakeDb:
    def commit(self):
        pass  # satisfies the repositories' __del__, which unconditionally calls commit()


def get_file_many(as_org: str, filetype: str):
    return downloads.get_file_many(
        db=_FakeDb(),  # ty:ignore[invalid-argument-type]
        user=object(),  # ty:ignore[invalid-argument-type]
        as_org=as_org,
        filetype=filetype,
    )


def get_file_one(lars: str, as_org: str, filetype: str):
    return downloads.get_file_one(
        db=_FakeDb(),  # ty:ignore[invalid-argument-type]
        lars=lars,
        as_org=as_org,
        filetype=filetype,
    )


@pytest.fixture
def fake_calls(monkeypatch):
    calls = {}

    def record(name):
        def fn(db, **kwargs):
            calls[name] = kwargs
            return f"{name}-response"

        return fn

    monkeypatch.setattr(downloads, "generate_word_download", record("word"))
    monkeypatch.setattr(downloads, "generate_download_file", record("excel"))
    monkeypatch.setattr(downloads, "generate_pdf_download", record("pdf"))
    return calls


class TestGetFileMany:
    def test_defaults_to_word_when_no_filetype_is_given(self, fake_calls):
        result = get_file_many(as_org="org-a", filetype="")

        assert result == "word-response"
        assert fake_calls["word"] == {"org_name": "org-a"}

    def test_word_filetype(self, fake_calls):
        result = get_file_many(as_org="org-a", filetype="word")

        assert result == "word-response"
        assert fake_calls["word"] == {"org_name": "org-a"}

    def test_excel_filetype_requests_the_latest_version(self, fake_calls):
        result = get_file_many(as_org="org-a", filetype="excel")

        assert result == "excel-response"
        assert fake_calls["excel"] == {"org_name": "org-a", "which_version": "latest"}

    def test_pdf_filetype(self, fake_calls):
        result = get_file_many(as_org="org-a", filetype="pdf")

        assert result == "pdf-response"
        assert fake_calls["pdf"] == {"org_name": "org-a"}


class TestGetFileOne:
    def test_raises_404_when_the_organisation_is_unknown(self, monkeypatch):
        monkeypatch.setattr(OrganisationRepository, "get_by_org_id", lambda self, org_id: None)
        monkeypatch.setattr(
            AlgoritmeRepository,
            "get_by_lars",
            lambda self, lars: SimpleNamespace(owner="org-a"),
        )

        with pytest.raises(HTTPException) as ei:
            get_file_one(lars="00000001", as_org="org-a", filetype="word")

        assert ei.value.status_code == 404

    def test_raises_404_when_the_algorithm_is_unknown(self, monkeypatch):
        monkeypatch.setattr(
            OrganisationRepository,
            "get_by_org_id",
            lambda self, org_id: SimpleNamespace(org_id="org-a"),
        )
        monkeypatch.setattr(AlgoritmeRepository, "get_by_lars", lambda self, lars: None)

        with pytest.raises(HTTPException) as ei:
            get_file_one(lars="00000001", as_org="org-a", filetype="word")

        assert ei.value.status_code == 404

    def test_raises_404_when_the_algorithm_belongs_to_a_different_org(self, monkeypatch):
        monkeypatch.setattr(
            OrganisationRepository,
            "get_by_org_id",
            lambda self, org_id: SimpleNamespace(org_id="org-a"),
        )
        monkeypatch.setattr(
            AlgoritmeRepository,
            "get_by_lars",
            lambda self, lars: SimpleNamespace(owner="org-b"),
        )

        with pytest.raises(HTTPException) as ei:
            get_file_one(lars="00000001", as_org="org-a", filetype="word")

        assert ei.value.status_code == 404

    def test_delegates_by_filetype_when_ownership_matches(self, monkeypatch, fake_calls):
        monkeypatch.setattr(
            OrganisationRepository,
            "get_by_org_id",
            lambda self, org_id: SimpleNamespace(org_id="org-a"),
        )
        monkeypatch.setattr(
            AlgoritmeRepository,
            "get_by_lars",
            lambda self, lars: SimpleNamespace(owner="org-a"),
        )

        result = get_file_one(lars="00000001", as_org="org-a", filetype="excel")

        assert result == "excel-response"
        assert fake_calls["excel"] == {"lars": "00000001", "which_version": "latest"}
