"""`AlgoritmeVersionRepository` (`app/crud/algoritme_version.py`, the other
biggest CRUD file in the backend at 1206 lines) had no dedicated test file --
existing tests (`test_pubcat_trend_repo.py`, `test_status_trend_repo.py`,
`test_publishing_orgs_repo.py`, `test_aggregations.py`) only exercise the
monthly-trend/aggregation methods, and do so by committing real deletes
against `get_db()` (the local dev database). This file covers the
straightforward lookup/write methods those don't touch: `get_by_id`,
`get_all`, `get_all_published`, `add`, `update_state_by_id`,
`preview_latest_by_lars`, `unpreview_by_lars`, `get_latest_by_lars_by_lang`,
`get_latest_by_lang`, `get_latest_by_org_by_lang`, `get_published_by_lars`,
`get_published_by_lars_by_lang`, `get_published_by_org_by_lang`,
`get_count_by_filter`.

`update_by_id` is intentionally NOT tested here: it is dead code (no caller
anywhere in `app/`, confirmed by grep -- new versions are always written via
`add`) and calling it raises `AttributeError` because `AlgoritmeVersionIn`'s
`.model_dump()` includes association-proxy-only fields (e.g. `preferred_name`)
that `update()...values()` cannot resolve to a column.

Uses `rollback_db` (savepoint session, never committed) instead of that
real-delete pattern.
"""

from datetime import UTC, datetime

import pytest
from sqlalchemy import select

from app import models, schemas
from app.crud.algoritme_version import AlgoritmeVersionRepository
from app.middleware.authorisation.config._base import Flow
from app.middleware.authorisation.schemas import State
from app.schemas.misc import Language, OperationEnum


@pytest.fixture
def repo(rollback_db):
    return AlgoritmeVersionRepository(rollback_db)


def make_org(session, *, code: str, org_id: str) -> models.Organisation:
    org = models.Organisation(code=code, org_id=org_id, flow=Flow.SELF_PUBLISH_TWO)
    session.add(org)
    session.flush()
    return org


def make_algoritme(session, org: models.Organisation, *, lars: str) -> models.Algoritme:
    algoritme = models.Algoritme(lars=lars, organisation_id=org.id)
    session.add(algoritme)
    session.flush()
    return algoritme


def make_version(
    session,
    algoritme: models.Algoritme,
    *,
    language: Language = Language.NLD,
    state: State = State.PUBLISHED,
    **overrides,
) -> models.AlgoritmeVersion:
    version = models.AlgoritmeVersion(
        algoritme_id=algoritme.id, language=language, state=state, **overrides
    )
    session.add(version)
    session.flush()
    return version


def make_action(
    session, version: models.AlgoritmeVersion, *, operation: OperationEnum, user_id: str = "tester"
) -> models.ActionHistory:
    action = models.ActionHistory(
        algoritme_version_id=version.id, operation=operation, user_id=user_id
    )
    session.add(action)
    session.flush()
    return action


class TestGetById:
    def test_returns_the_matching_version(self, repo, rollback_db):
        org = make_org(rollback_db, code="test-avr-getbyid", org_id="test-avr-getbyid-id")
        algoritme = make_algoritme(rollback_db, org, lars="00010001")
        version = make_version(rollback_db, algoritme)

        result = repo.get_by_id(version.id)

        assert result is not None
        assert result.id == version.id
        assert result.lars == "00010001"

    def test_returns_none_when_absent(self, repo):
        assert repo.get_by_id(999999999) is None


class TestGetAll:
    def test_returns_every_version(self, repo, rollback_db):
        org = make_org(rollback_db, code="test-avr-getall", org_id="test-avr-getall-id")
        algoritme = make_algoritme(rollback_db, org, lars="00010002")
        make_version(rollback_db, algoritme)

        result = repo.get_all()

        assert any(v.lars == "00010002" for v in result)


class TestGetAllPublished:
    def test_only_includes_published_versions(self, repo, rollback_db):
        org = make_org(rollback_db, code="test-avr-getallpub", org_id="test-avr-getallpub-id")
        algoritme = make_algoritme(rollback_db, org, lars="00010003")
        make_version(rollback_db, algoritme, state=State.PUBLISHED)
        make_version(rollback_db, algoritme, state=State.STATE_1, language=Language.NLD)

        result = repo.get_all_published()

        assert all(v.state == State.PUBLISHED for v in result)
        assert any(v.lars == "00010003" for v in result)


class TestAdd:
    def test_creates_and_returns_the_version(self, repo, rollback_db):
        org = make_org(rollback_db, code="test-avr-add", org_id="test-avr-add-id")
        algoritme = make_algoritme(rollback_db, org, lars="00010004")

        result = repo.add(
            schemas.AlgoritmeVersionIn(
                algoritme_id=algoritme.id, language=Language.NLD, state=State.STATE_1
            )
        )

        assert result.algoritme_id == algoritme.id
        assert result.lars == "00010004"


class TestUpdateStateById:
    def test_updates_the_state_column(self, repo, rollback_db):
        org = make_org(rollback_db, code="test-avr-updstate", org_id="test-avr-updstate-id")
        algoritme = make_algoritme(rollback_db, org, lars="00010005")
        version = make_version(rollback_db, algoritme, state=State.STATE_1)

        repo.update_state_by_id(version.id, State.PUBLISHED)

        assert repo.get_by_id(version.id).state == State.PUBLISHED


class TestPreviewLatestByLars:
    def test_marks_the_latest_nld_version_as_preview_active(self, repo, rollback_db):
        org = make_org(rollback_db, code="test-avr-preview", org_id="test-avr-preview-id")
        algoritme = make_algoritme(rollback_db, org, lars="00010007")
        make_version(rollback_db, algoritme)

        result = repo.preview_latest_by_lars("00010007")

        assert result is not None
        assert result.preview_active is True

    def test_returns_none_when_there_is_no_nld_version(self, repo):
        assert repo.preview_latest_by_lars("00019999") is None


class TestUnpreviewByLars:
    def test_clears_the_preview_flag(self, repo, rollback_db):
        org = make_org(rollback_db, code="test-avr-unpreview", org_id="test-avr-unpreview-id")
        algoritme = make_algoritme(rollback_db, org, lars="00010008")
        version = make_version(rollback_db, algoritme, preview_active=True)

        repo.unpreview_by_lars("00010008")

        refreshed = rollback_db.get(models.AlgoritmeVersion, version.id)
        assert refreshed is not None
        assert refreshed.preview_active is False

    def test_returns_none_when_no_version_is_in_preview(self, repo, rollback_db):
        org = make_org(rollback_db, code="test-avr-nopreview", org_id="test-avr-nopreview-id")
        algoritme = make_algoritme(rollback_db, org, lars="00010009")
        make_version(rollback_db, algoritme, preview_active=False)

        assert repo.unpreview_by_lars("00010009") is None


class TestGetLatestByLarsByLang:
    def test_returns_the_most_recently_created_version(self, repo, rollback_db):
        org = make_org(rollback_db, code="test-avr-latestlars", org_id="test-avr-latestlars-id")
        algoritme = make_algoritme(rollback_db, org, lars="00010010")
        # Postgres' now() is fixed for the lifetime of a transaction, so two rows
        # inserted in the same test transaction get an identical server-default
        # create_dt -- ordering by it is only meaningful with explicit timestamps.
        make_version(
            rollback_db, algoritme, name="first", create_dt=datetime(2024, 1, 1, tzinfo=UTC)
        )
        newest = make_version(
            rollback_db, algoritme, name="second", create_dt=datetime(2024, 1, 2, tzinfo=UTC)
        )

        result = repo.get_latest_by_lars_by_lang("00010010", Language.NLD)

        assert result is not None
        assert result.id == newest.id


class TestGetLatestByLang:
    def test_returns_only_the_newest_version_per_algoritme(self, repo, rollback_db):
        org = make_org(rollback_db, code="test-avr-latestlang", org_id="test-avr-latestlang-id")
        algoritme = make_algoritme(rollback_db, org, lars="00010011")
        make_version(
            rollback_db, algoritme, name="first", create_dt=datetime(2024, 1, 1, tzinfo=UTC)
        )
        newest = make_version(
            rollback_db, algoritme, name="second", create_dt=datetime(2024, 1, 2, tzinfo=UTC)
        )

        result = repo.get_latest_by_lang(Language.NLD)

        matching = [v for v in result if v.lars == "00010011"]
        assert len(matching) == 1
        assert matching[0].id == newest.id


class TestGetLatestByOrgByLang:
    def test_returns_the_latest_version_for_that_org(self, repo, rollback_db):
        org = make_org(rollback_db, code="test-avr-latestorg", org_id="test-avr-latestorg-id")
        algoritme = make_algoritme(rollback_db, org, lars="00010012")
        newest = make_version(rollback_db, algoritme)

        result = repo.get_latest_by_org_by_lang("test-avr-latestorg-id", Language.NLD)

        assert [v.id for v in result] == [newest.id]

    def test_empty_for_an_unrelated_org(self, repo, rollback_db):
        org = make_org(rollback_db, code="test-avr-otherorg", org_id="test-avr-otherorg-id")
        algoritme = make_algoritme(rollback_db, org, lars="00010013")
        make_version(rollback_db, algoritme)

        assert repo.get_latest_by_org_by_lang("does-not-exist", Language.NLD) == []


class TestGetPublishedByLars:
    def test_returns_only_published_versions_for_that_lars(self, repo, rollback_db):
        org = make_org(rollback_db, code="test-avr-pubbylars", org_id="test-avr-pubbylars-id")
        algoritme = make_algoritme(rollback_db, org, lars="00010014")
        make_version(rollback_db, algoritme, state=State.PUBLISHED)
        make_version(rollback_db, algoritme, state=State.STATE_1)

        result = repo.get_published_by_lars("00010014")

        assert len(result) == 1
        assert result[0].state == State.PUBLISHED


class TestGetPublishedByLarsByLang:
    def test_returns_the_published_version_with_its_publish_date(self, repo, rollback_db):
        org = make_org(rollback_db, code="test-avr-pubbylarslang", org_id="test-avr-pubbylang-id")
        algoritme = make_algoritme(rollback_db, org, lars="00010015")
        version = make_version(rollback_db, algoritme, state=State.PUBLISHED)
        make_action(rollback_db, version, operation=OperationEnum.published)

        result = repo.get_published_by_lars_by_lang("00010015", Language.NLD)

        assert result is not None
        assert result.id == version.id
        assert result.publication_dt is not None

    def test_none_when_never_published(self, repo, rollback_db):
        org = make_org(rollback_db, code="test-avr-neverpub", org_id="test-avr-neverpub-id")
        algoritme = make_algoritme(rollback_db, org, lars="00010016")
        make_version(rollback_db, algoritme, state=State.STATE_1)

        assert repo.get_published_by_lars_by_lang("00010016", Language.NLD) is None


class TestGetPublishedByOrgByLang:
    def test_returns_published_versions_owned_by_that_org(self, repo, rollback_db):
        org = make_org(rollback_db, code="test-avr-pubbyorg", org_id="test-avr-pubbyorg-id")
        algoritme = make_algoritme(rollback_db, org, lars="00010017")
        make_version(rollback_db, algoritme, state=State.PUBLISHED)

        result = repo.get_published_by_org_by_lang("test-avr-pubbyorg-id", Language.NLD)

        assert len(result) == 1
        assert result[0].owner == "test-avr-pubbyorg-id"


class TestGetCountByFilter:
    def test_counts_matching_rows(self, repo, rollback_db):
        org = make_org(rollback_db, code="test-avr-countfilter", org_id="test-avr-countfilter-id")
        algoritme = make_algoritme(rollback_db, org, lars="00010018")
        make_version(rollback_db, algoritme, state=State.PUBLISHED)

        stmt_filter = select(models.AlgoritmeVersion.id).where(
            models.AlgoritmeVersion.algoritme_id == algoritme.id
        )
        count = repo.get_count_by_filter(
            models.AlgoritmeVersion.id.in_(stmt_filter.scalar_subquery())
        )

        assert count == 1
