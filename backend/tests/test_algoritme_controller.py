from types import SimpleNamespace

import pytest
from fastapi import HTTPException

from app import schemas
from app.controllers import algoritme
from app.middleware.authorisation.config._base import Flow
from app.middleware.authorisation.schemas import Role, State
from app.schemas.organization import OrganisationIn
from app.services.keycloak import KeycloakUser


class _FakeDb:
    def commit(self):
        pass  # satisfies the repositories' __del__, which unconditionally calls commit()


def _user(*, groups: list[str], roles: list[str]) -> KeycloakUser:
    return KeycloakUser(
        groups=groups, roles=roles, first_name="", last_name="", username="test", id="1"
    )


def _org(org_id: str = "test-org-id") -> OrganisationIn:
    return OrganisationIn(code="test", org_id=org_id, show_page=True, flow=Flow.SELF_PUBLISH_TWO)


class TestGetAlgoritmeOwner:
    def test_raises_404_when_the_lars_is_unknown(self, monkeypatch):
        monkeypatch.setattr(
            algoritme.OrganisationRepository, "get_by_lars", lambda self, lars: None
        )

        with pytest.raises(HTTPException) as exc_info:
            algoritme.get_algoritme_owner(
                _FakeDb(),  # ty:ignore[invalid-argument-type]
                _user(groups=[], roles=[]),
                "00000001",
            )
        assert exc_info.value.status_code == 404
        assert exc_info.value.detail == "NOT_FOUND"

    def test_an_administrator_bypasses_the_group_check(self, monkeypatch):
        monkeypatch.setattr(
            algoritme.OrganisationRepository, "get_by_lars", lambda self, lars: _org()
        )

        result = algoritme.get_algoritme_owner(
            _FakeDb(),  # ty:ignore[invalid-argument-type]
            _user(groups=[], roles=[Role.Administrator]),
            "00000001",
        )
        assert result.org_id == "test-org-id"

    def test_allgroups_bypasses_the_group_check(self, monkeypatch):
        monkeypatch.setattr(
            algoritme.OrganisationRepository, "get_by_lars", lambda self, lars: _org()
        )

        result = algoritme.get_algoritme_owner(
            _FakeDb(),  # ty:ignore[invalid-argument-type]
            _user(groups=[], roles=[Role.AllGroups]),
            "00000001",
        )
        assert result.org_id == "test-org-id"

    def test_a_regular_member_of_the_owning_org_is_allowed(self, monkeypatch):
        monkeypatch.setattr(
            algoritme.OrganisationRepository, "get_by_lars", lambda self, lars: _org()
        )

        result = algoritme.get_algoritme_owner(
            _FakeDb(),  # ty:ignore[invalid-argument-type]
            _user(groups=["test-org-id"], roles=[Role.ROLE_1]),
            "00000001",
        )
        assert result.org_id == "test-org-id"

    def test_raises_403_for_a_user_outside_the_owning_org(self, monkeypatch):
        monkeypatch.setattr(
            algoritme.OrganisationRepository, "get_by_lars", lambda self, lars: _org()
        )

        with pytest.raises(HTTPException) as exc_info:
            algoritme.get_algoritme_owner(
                _FakeDb(),  # ty:ignore[invalid-argument-type]
                _user(groups=["some-other-org"], roles=[Role.ROLE_1]),
                "00000001",
            )
        assert exc_info.value.status_code == 403
        assert exc_info.value.detail == "NO_ACCESS"


class TestGetAlgoritmeVersionsById:
    def test_excludes_archived_versions_by_default(self, monkeypatch):
        monkeypatch.setattr(
            algoritme.AlgoritmeVersionRepository,
            "get_all_versions_by_lars_by_lang",
            lambda self, lars, lang: [
                SimpleNamespace(state=State.ARCHIVED),
                SimpleNamespace(state=State.PUBLISHED),
            ],
        )

        result = algoritme.get_algoritme_versions_by_id(
            _FakeDb(),  # ty:ignore[invalid-argument-type]
            "00000001",
        )

        assert [v.state for v in result] == [State.PUBLISHED]

    def test_includes_archived_versions_when_requested(self, monkeypatch):
        monkeypatch.setattr(
            algoritme.AlgoritmeVersionRepository,
            "get_all_versions_by_lars_by_lang",
            lambda self, lars, lang: [
                SimpleNamespace(state=State.ARCHIVED),
                SimpleNamespace(state=State.PUBLISHED),
            ],
        )

        result = algoritme.get_algoritme_versions_by_id(
            _FakeDb(),  # ty:ignore[invalid-argument-type]
            "00000001",
            include_archived=True,
        )

        assert len(result) == 2


class TestGetArchivedVersions:
    def test_validates_every_returned_version(self, monkeypatch):
        version = schemas.AlgoritmeVersionLastEdit(
            id=1,
            state=State.ARCHIVED,
            lars="00000001",
            user_id="tester",
            create_dt="2024-01-01T00:00:00Z",
            archive_dt="2024-01-01T00:00:00Z",
        )
        monkeypatch.setattr(
            algoritme.AlgoritmeVersionRepository,
            "get_archive",
            lambda self, org, lang: [version],
        )

        result = algoritme.get_archived_versions(
            _FakeDb(),  # ty:ignore[invalid-argument-type]
            "test-org-id",
        )

        assert len(result) == 1
        assert result[0].lars == "00000001"


class TestEmbedVersion:
    def test_raises_when_no_version_is_found(self, monkeypatch):
        monkeypatch.setattr(
            algoritme.AlgoritmeVersionRepository,
            "get_latest_by_lars_by_lang",
            lambda self, lars, lang: None,
        )

        with pytest.raises(ValueError, match="No algoritme version found"):
            algoritme.embed_version(_FakeDb(), "00000001")  # ty:ignore[invalid-argument-type]

    def test_raises_when_required_fields_are_missing(self, monkeypatch):
        monkeypatch.setattr(
            algoritme.AlgoritmeVersionRepository,
            "get_latest_by_lars_by_lang",
            lambda self, lars, lang: SimpleNamespace(name="", description_short=""),
        )

        with pytest.raises(ValueError, match="missing required fields"):
            algoritme.embed_version(_FakeDb(), "00000001")  # ty:ignore[invalid-argument-type]

    def test_embeds_and_saves_the_vector(self, monkeypatch):
        version = SimpleNamespace(
            name="Voorbeeld", description_short="Korte beschrijving", embedding_nfi=None
        )
        monkeypatch.setattr(
            algoritme.AlgoritmeVersionRepository,
            "get_latest_by_lars_by_lang",
            lambda self, lars, lang: version,
        )

        captured_text = {}

        class _FakeEmbeddor:
            def embed_query(self, text):
                captured_text["value"] = text
                return [0.1, 0.2, 0.3]

        monkeypatch.setattr(algoritme, "get_embeddor", lambda: _FakeEmbeddor())

        class _FakeDb:
            def __init__(self):
                self.added = None
                self.committed = False

            def add(self, obj):
                self.added = obj

            def commit(self):
                self.committed = True

        db = _FakeDb()
        algoritme.embed_version(db, "00000001")  # ty:ignore[invalid-argument-type]

        assert captured_text["value"] == "Voorbeeld - Korte beschrijving"
        assert version.embedding_nfi == [0.1, 0.2, 0.3]
        assert db.added is version
        assert db.committed is True
