"""HTTP-level authorisation tests.

The rest of the suite runs with ENABLE_AUTH=False, which turns every request
into a global administrator, and tests the guard classes in isolation. That
cannot catch every mistake: both guards were correct on their own, the bug
was that a *different* identifier reached the controller afterwards.

These tests send real requests through the real `Authoriser`,
`RequireOwnership`, controllers and database. Only two things are swapped:
the token check (`get_current_user` returns a crafted user, as a verified
token would) and `get_db` (a session whose writes are always rolled back).
"""

import datetime
from collections.abc import Iterator

import pytest
from fastapi import HTTPException, Response
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import models
from app.bootstrap.app import api as aanleverapi
from app.controllers import user as user_controller
from app.main import app
from app.middleware import keycloak_authenticator
from app.middleware.authorisation.config._base import Flow
from app.middleware.authorisation.schemas import Role, State
from app.middleware.keycloak_authenticator import get_current_user
from app.middleware.middleware import get_db
from app.routers import downloads as downloads_router
from app.routers.v1_0.algoritme import api as v1_0_api
from app.schemas.misc import Language
from app.services.keycloak.schemas import KeycloakUser, KeycloakUserNew

pytestmark = pytest.mark.critical

ORG_A = "sectest-org-a"
ORG_B = "sectest-org-b"
LARS_A = "90000001"
LARS_B = "90000002"
AUTHOR = "author@sectest.example"
APPROVER = "approver@sectest.example"

T0 = datetime.datetime(2026, 1, 1, tzinfo=datetime.UTC)


def _user(username: str, *, roles: list[str], groups: list[str]) -> KeycloakUser:
    return KeycloakUser(
        id=username, username=username, first_name="", last_name="", roles=roles, groups=groups
    )


def _add_org(db: Session, org_id: str, flow: Flow) -> models.Organisation:
    org = models.Organisation(code=org_id, org_id=org_id, flow=flow)
    db.add(org)
    db.flush()
    db.add(models.OrganisationDetails(organisation_id=org.id, language=Language.NLD, name=org_id))
    return org


def _add_version(
    db: Session, algoritme: models.Algoritme, state: State, age_minutes: int
) -> models.AlgoritmeVersion:
    version = models.AlgoritmeVersion(
        algoritme_id=algoritme.id,
        language=Language.NLD,
        state=state,
        name=f"sectest {state}",
        # Explicit, because now() is the same for every row in one transaction
        # and "latest version" is decided by create_dt.
        create_dt=T0 - datetime.timedelta(minutes=age_minutes),
    )
    db.add(version)
    db.flush()
    return version


@pytest.fixture
def world(rollback_db: Session) -> Iterator[dict]:
    """Two organisations on the four-eyes flow, one algorithm each.

    ORG_A's algorithm has an old EXPIRED version and a latest version in STATE_2
    (released, awaiting approval), authored by AUTHOR. ORG_B's is PUBLISHED.
    """
    db = rollback_db
    org_a = _add_org(db, ORG_A, Flow.SELF_PUBLISH_TWO)
    org_b = _add_org(db, ORG_B, Flow.SELF_PUBLISH_TWO)
    algo_a = models.Algoritme(lars=LARS_A, organisation_id=org_a.id)
    algo_b = models.Algoritme(lars=LARS_B, organisation_id=org_b.id)
    db.add_all([algo_a, algo_b])
    db.flush()
    old_a = _add_version(db, algo_a, State.EXPIRED, age_minutes=10)
    draft_a = _add_version(db, algo_a, State.STATE_2, age_minutes=1)
    published_b = _add_version(db, algo_b, State.PUBLISHED, age_minutes=1)
    db.add(models.SelfServiceLogging(algoritme_version_id=draft_a.id, user_id=AUTHOR))
    db.flush()

    def use_db():
        yield db

    apps = (aanleverapi, v1_0_api)
    for sub_app in apps:
        sub_app.dependency_overrides[get_db] = use_db
    limiter_was = aanleverapi.state.limiter.enabled
    aanleverapi.state.limiter.enabled = False  # 25/min would trip across a test run
    try:
        yield {
            "db": db,
            "old_a": old_a.id,
            "draft_a": draft_a.id,
            "published_b": published_b.id,
        }
    finally:
        aanleverapi.state.limiter.enabled = limiter_was
        for sub_app in apps:
            sub_app.dependency_overrides.pop(get_db, None)
            sub_app.dependency_overrides.pop(get_current_user, None)


def _as(user: KeycloakUser) -> TestClient:
    for sub_app in (aanleverapi, v1_0_api):
        sub_app.dependency_overrides[get_current_user] = lambda: user
    return TestClient(app)


def _state(db: Session, version_id: int) -> State:
    db.expire_all()
    return db.execute(
        select(models.AlgoritmeVersion.state).where(models.AlgoritmeVersion.id == version_id)
    ).scalar_one()


class TestFourEyes:
    """The author of a draft must not be able to approve it."""

    def test_author_cannot_publish_own_draft_by_passing_another_version_id(self, world):
        author = _user(AUTHOR, roles=[Role.ROLE_1, Role.ROLE_2], groups=[ORG_A])

        response = _as(author).put(
            f"/aanleverapi/organisations/{ORG_A}/algorithms/{LARS_A}/state/publish",
            params={"algorithm_version_id": world["published_b"]},
        )

        assert response.status_code == 403
        assert _state(world["db"], world["draft_a"]) == State.STATE_2

    @pytest.mark.usefixtures("world")
    def test_author_cannot_publish_own_draft_without_a_version_id(self):
        author = _user(AUTHOR, roles=[Role.ROLE_1, Role.ROLE_2], groups=[ORG_A])

        response = _as(author).put(
            f"/aanleverapi/organisations/{ORG_A}/algorithms/{LARS_A}/state/publish"
        )

        assert response.status_code == 403

    def test_the_publish_does_not_touch_another_organisations_logging_rows(self, world):
        # The approver sends a version id that is not LARS_A's latest
        # (here ORG_B's published version). That mismatch is now refused with 409
        # before any state change, so ORG_B's self-service logging row is never
        # touched. (Previously the id was ignored and the publish proceeded on
        # LARS_A's own latest; the cross-org row was left alone then too, but
        # refusing a version the approver never reviewed is the safer answer.)
        db = world["db"]
        db.add(models.SelfServiceLogging(algoritme_version_id=world["published_b"], user_id="x"))
        db.flush()
        approver = _user(APPROVER, roles=[Role.ROLE_1, Role.ROLE_2], groups=[ORG_A])

        response = _as(approver).put(
            f"/aanleverapi/organisations/{ORG_A}/algorithms/{LARS_A}/state/publish",
            params={"algorithm_version_id": world["published_b"]},
        )

        assert response.status_code == 409
        remaining = db.execute(
            select(models.SelfServiceLogging.algoritme_version_id).where(
                models.SelfServiceLogging.algoritme_version_id == world["published_b"]
            )
        ).all()
        assert len(remaining) == 1

    def test_a_different_user_can_still_approve_and_publish(self, world):
        """Unchanged functionality: the normal second step of the flow, sent the
        way frontend-beheer-2024 sends it (the version id on both calls)."""
        approver = _user(APPROVER, roles=[Role.ROLE_1, Role.ROLE_2], groups=[ORG_A])
        client = _as(approver)

        actions = client.get(
            f"/aanleverapi/organisations/{ORG_A}/algorithms/{LARS_A}/available-actions",
            params={"algorithm_version_id": world["draft_a"]},
        )
        assert actions.status_code == 200
        assert {a["key"] for a in actions.json() if a["enabled"]} >= {"publish", "reject_to_1"}

        response = client.put(
            f"/aanleverapi/organisations/{ORG_A}/algorithms/{LARS_A}/state/publish",
            params={"algorithm_version_id": world["draft_a"]},
        )

        assert response.status_code == 204
        assert _state(world["db"], world["draft_a"]) == State.PUBLISHED

    def test_the_author_is_offered_no_approval_actions(self, world):
        author = _user(AUTHOR, roles=[Role.ROLE_1, Role.ROLE_2], groups=[ORG_A])

        actions = _as(author).get(
            f"/aanleverapi/organisations/{ORG_A}/algorithms/{LARS_A}/available-actions",
            params={"algorithm_version_id": world["published_b"]},
        )

        assert actions.status_code == 200
        assert {a["key"] for a in actions.json()} == {"release_to_2"}


class TestArchiveVersion:
    """IDOR and depublishing through the archive route."""

    URL = "/aanleverapi/v1_0/organizations/{org}/algorithms/{lars}/{action}"

    def _put(self, user, org, lars, action, version_id):
        return _as(user).put(
            self.URL.format(org=org, lars=lars, action=action),
            json={"algorithm_version_id": version_id},
        )

    def test_cannot_archive_another_organisations_version(self, world):
        editor_a = _user("editor@a", roles=[Role.ROLE_1], groups=[ORG_A])

        response = self._put(editor_a, ORG_A, LARS_A, "archive_version", world["published_b"])

        assert response.status_code == 404
        assert _state(world["db"], world["published_b"]) == State.PUBLISHED

    def test_cannot_unarchive_another_organisations_version(self, world):
        editor_a = _user("editor@a", roles=[Role.ROLE_1], groups=[ORG_A])

        response = self._put(editor_a, ORG_A, LARS_A, "unarchive_version", world["published_b"])

        assert response.status_code == 404
        assert _state(world["db"], world["published_b"]) == State.PUBLISHED

    def test_cannot_archive_a_published_version(self, world):
        editor_b = _user("editor@b", roles=[Role.ROLE_1], groups=[ORG_B])

        response = self._put(editor_b, ORG_B, LARS_B, "archive_version", world["published_b"])

        assert response.status_code == 409
        assert _state(world["db"], world["published_b"]) == State.PUBLISHED

    def test_cannot_unarchive_a_version_that_is_not_archived(self, world):
        editor_b = _user("editor@b", roles=[Role.ROLE_1], groups=[ORG_B])

        response = self._put(editor_b, ORG_B, LARS_B, "unarchive_version", world["published_b"])

        assert response.status_code == 409
        assert _state(world["db"], world["published_b"]) == State.PUBLISHED

    def test_archive_and_unarchive_of_an_old_own_version_still_work(self, world):
        """Unchanged functionality: what the version drawer in beheer does."""
        editor_a = _user("editor@a", roles=[Role.ROLE_1], groups=[ORG_A])

        archived = self._put(editor_a, ORG_A, LARS_A, "archive_version", world["old_a"])
        assert archived.status_code == 204
        assert _state(world["db"], world["old_a"]) == State.ARCHIVED

        unarchived = self._put(editor_a, ORG_A, LARS_A, "unarchive_version", world["old_a"])
        assert unarchived.status_code == 204
        assert _state(world["db"], world["old_a"]) == State.STATE_1


class TestCreateUser:
    """An ICTU user must not be able to create an Administrator."""

    @pytest.fixture(autouse=True)
    def _no_keycloak(self, monkeypatch):
        created = []

        class FakeRepo:
            def __init__(self, settings):
                """The fake talks to no Keycloak, so it needs no settings."""

            def create_user(self, body):
                created.append(body)
                return _user(body.username, roles=body.roles or [], groups=body.groups or [])

        monkeypatch.setattr(user_controller, "KeycloakRepository", FakeRepo)
        monkeypatch.setattr(
            user_controller, "get_user_from_keycloak_data", lambda db, kc_user: kc_user
        )
        self.created = created

    def _post(self, creator, body):
        with pytest.raises(HTTPException) as ei:
            user_controller.create_user(db=None, body=body, granted_by=creator)  # ty:ignore[invalid-argument-type]
        return ei.value

    def test_ictu_cannot_grant_admin(self):
        ictu = _user("ictu@x", roles=[Role.ICTU, Role.AllGroups], groups=[])

        error = self._post(ictu, KeycloakUserNew(username="evil@x", roles=[Role.Administrator]))

        assert error.status_code == 403
        assert self.created == []

    def test_ictu_cannot_grant_a_role_it_does_not_hold(self):
        ictu = _user("ictu@x", roles=[Role.ICTU], groups=[ORG_A])

        error = self._post(ictu, KeycloakUserNew(username="e@x", roles=[Role.AllGroups]))

        assert error.status_code == 403

    def test_unknown_roles_are_rejected(self):
        ictu = _user("ictu@x", roles=[Role.ICTU, Role.AllGroups], groups=[])

        error = self._post(ictu, KeycloakUserNew(username="e@x", roles=["superuser"]))

        assert error.status_code == 422

    def test_ictu_without_all_groups_cannot_assign_a_foreign_organisation(self):
        ictu = _user("ictu@x", roles=[Role.ICTU], groups=[ORG_A])

        error = self._post(
            ictu, KeycloakUserNew(username="e@x", roles=[Role.ROLE_1], groups=[ORG_B])
        )

        assert error.status_code == 403

    def test_ictu_can_still_onboard_an_organisation_user(self):
        """Unchanged functionality: org-level roles for any org (with all_groups)."""
        ictu = _user("ictu@x", roles=[Role.ICTU, Role.AllGroups], groups=[])
        body = KeycloakUserNew(
            username="new@org", roles=[Role.ROLE_1, Role.ROLE_2, Role.OrgDetail], groups=[ORG_B]
        )

        user_controller.create_user(db=None, body=body, granted_by=ictu)  # ty:ignore[invalid-argument-type]

        assert self.created == [body]

    def test_admin_can_still_grant_anything(self):
        admin = _user("admin@x", roles=[Role.Administrator], groups=[])
        body = KeycloakUserNew(username="a2@x", roles=[Role.Administrator, Role.ICTU])

        user_controller.create_user(db=None, body=body, granted_by=admin)  # ty:ignore[invalid-argument-type]

        assert self.created == [body]

    def test_the_route_passes_the_caller_as_the_granter(self, rollback_db):
        ictu = _user("ictu@x", roles=[Role.ICTU, Role.AllGroups], groups=[])
        aanleverapi.dependency_overrides[get_db] = lambda: rollback_db
        limiter_was = aanleverapi.state.limiter.enabled
        aanleverapi.state.limiter.enabled = False
        try:
            response = _as(ictu).post(
                "/aanleverapi/user", json={"username": "evil@x", "roles": ["admin"]}
            )
        finally:
            aanleverapi.state.limiter.enabled = limiter_was
            aanleverapi.dependency_overrides.pop(get_db, None)
            aanleverapi.dependency_overrides.pop(get_current_user, None)
            v1_0_api.dependency_overrides.pop(get_current_user, None)

        assert response.status_code == 403
        assert self.created == []


class TestRemainingGuards:
    """One HTTP-level check per remaining AuthType, plus the 401."""

    @pytest.mark.usefixtures("world")
    def test_org_only_refuses_a_non_member_and_admits_a_member(self, monkeypatch):
        served = []
        monkeypatch.setattr(
            downloads_router,
            "generate_download_file",
            lambda db, **kw: served.append(kw["org_name"]) or Response(b"xlsx"),
        )
        url = f"/aanleverapi/downloads/organizations/{ORG_B}?filetype=excel"

        outsider = _as(_user("editor@a", roles=[Role.ROLE_1], groups=[ORG_A])).get(url)
        assert outsider.status_code == 403
        assert served == []

        member = _as(_user("editor@b", roles=[Role.ROLE_1], groups=[ORG_B])).get(url)
        assert member.status_code == 200
        assert served == [ORG_B]

    @pytest.mark.usefixtures("world")
    def test_org_role_needs_both_the_organisation_and_the_role(self):
        url = f"/aanleverapi/organisation-details/{ORG_A}"
        body = {"about": "Over ons", "contact_info": "info@example.org"}

        no_role = _as(_user("editor@a", roles=[Role.ROLE_1], groups=[ORG_A])).put(url, json=body)
        assert no_role.status_code == 403
        assert "ROLE_ORGDETAIL_MISSING" in no_role.json()["detail"]

        wrong_org = _as(_user("od@b", roles=[Role.OrgDetail], groups=[ORG_B])).put(url, json=body)
        assert wrong_org.status_code == 403

        allowed = _as(_user("od@a", roles=[Role.OrgDetail], groups=[ORG_A])).put(url, json=body)
        assert allowed.status_code == 200
        assert "Over ons" in allowed.json()["about"]

    @pytest.mark.usefixtures("world")
    def test_base_only_admits_any_activated_user_but_not_a_disabled_one(self):
        url = "/aanleverapi/algoritme/total-count"

        disabled = _as(_user("off@x", roles=[Role.Disabled], groups=[])).get(url)
        assert disabled.status_code == 403
        assert disabled.json()["detail"] == "USER_NOT_ACTIVATED"

        activated = _as(_user("on@x", roles=[], groups=[])).get(url)
        assert activated.status_code == 200
        assert isinstance(activated.json(), int)

    @pytest.mark.usefixtures("world")
    def test_a_request_without_a_token_is_401_when_auth_is_on(self, monkeypatch):
        """The suite runs with ENABLE_AUTH=False; this is the one real 401."""
        monkeypatch.setattr(keycloak_authenticator.settings, "enable_auth", True)

        response = TestClient(app).get("/aanleverapi/algoritme/total-count")

        assert response.status_code == 401
        assert response.json()["detail"] == "TOKEN_NOT_FOUND"


class TestCmsRoutesRequireContentEditor:
    """The /cms router is guarded by Authoriser(RoleOnly, ContentEditor),
    but the suite sent no request to it, so removing that guard would fail
    nothing. A caller without the content_editor role must get 403 -- the guard
    runs before the handler, so no database is needed."""

    def test_a_non_editor_is_forbidden_from_the_cms(self):
        non_editor = _user("outsider@sectest.example", roles=[], groups=[])
        try:
            response = _as(non_editor).get("/aanleverapi/cms/ak/pages")
        finally:
            for sub_app in (aanleverapi, v1_0_api):
                sub_app.dependency_overrides.pop(get_current_user, None)
        assert response.status_code == 403
