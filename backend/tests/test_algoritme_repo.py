"""`AlgoritmeRepository` (`app/crud/algoritme.py`) had no dedicated test file --
other tests only monkeypatch it. Covers `get_all`, `get_by_lars`, `add`,
`get_all_lars`, `delete_by_lars`.

Uses `rollback_db` (savepoint session, never committed), same pattern as
`test_organisation_repo_extra.py`.
"""

import pytest

from app import models, schemas
from app.crud.algoritme import AlgoritmeRepository
from app.middleware.authorisation.config._base import Flow


@pytest.fixture
def repo(rollback_db):
    return AlgoritmeRepository(rollback_db)


def make_org(session, *, code: str, org_id: str) -> models.Organisation:
    org = models.Organisation(code=code, org_id=org_id, flow=Flow.SELF_PUBLISH_TWO)
    session.add(org)
    session.flush()
    return org


class TestGetAll:
    def test_returns_every_algoritme(self, repo, rollback_db):
        org = make_org(rollback_db, code="test-crud-org", org_id="test-crud-org-id")
        rollback_db.add(models.Algoritme(lars="00000001", organisation_id=org.id))
        rollback_db.add(models.Algoritme(lars="00000002", organisation_id=org.id))
        rollback_db.flush()

        result = repo.get_all()

        assert {a.lars for a in result} >= {"00000001", "00000002"}

    def test_empty_when_there_are_no_algoritmes(self, repo):
        assert repo.get_all() == []


class TestGetByLars:
    def test_returns_the_matching_algoritme(self, repo, rollback_db):
        org = make_org(rollback_db, code="test-lars-org", org_id="test-lars-org-id")
        rollback_db.add(models.Algoritme(lars="00000003", organisation_id=org.id))
        rollback_db.flush()

        result = repo.get_by_lars("00000003")

        assert result is not None
        assert result.lars == "00000003"
        assert result.owner == "test-lars-org-id"

    def test_returns_none_when_absent(self, repo):
        assert repo.get_by_lars("99999999") is None


class TestAdd:
    def test_creates_and_returns_the_algoritme(self, repo, rollback_db):
        org = make_org(rollback_db, code="test-add-algo-org", org_id="test-add-algo-org-id")

        result = repo.add(schemas.AlgoritmeIn(lars="00000004", organisation_id=org.id))

        assert result.lars == "00000004"
        assert result.owner == "test-add-algo-org-id"
        assert repo.get_by_lars("00000004") is not None


class TestGetAllLars:
    def test_returns_every_lars_code(self, repo, rollback_db):
        org = make_org(rollback_db, code="test-alllars-org", org_id="test-alllars-org-id")
        rollback_db.add(models.Algoritme(lars="00000005", organisation_id=org.id))
        rollback_db.flush()

        assert "00000005" in repo.get_all_lars()


class TestDeleteByLars:
    def test_removes_the_matching_algoritme_and_returns_the_count(self, repo, rollback_db):
        org = make_org(rollback_db, code="test-del-org", org_id="test-del-org-id")
        rollback_db.add(models.Algoritme(lars="00000006", organisation_id=org.id))
        rollback_db.flush()

        result = repo.delete_by_lars("00000006")

        assert result == 1
        assert repo.get_by_lars("00000006") is None

    def test_returns_zero_when_nothing_matches(self, repo):
        assert repo.delete_by_lars("00000007") == 0
