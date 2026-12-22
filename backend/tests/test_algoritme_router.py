"""`app/routers/algoritme.py` (the aanleverapi router, not the versioned
`app/routers/{v0_1,v0_4,v1_0}/algoritme.py` files) was mostly untested (65%)
-- every endpoint delegates one line to a controller, and none of those
lines were covered. Auth is enforced via router-decorator `dependencies=`,
not consumed by the view functions themselves (aside from `user`, passed
straight through), so calling them directly is auth-free.

`algoritme.py` does `from app.controllers.X import Y`, binding its own local
name -- patching must target that name on the router module itself, not on
`app.controllers.X`, or the router's own reference is left untouched.
"""

from app.routers import algoritme as algoritme_router


class _FakeScalarResult:
    def scalar_one(self):
        return 42


class _FakeDb:
    def execute(self, *_args, **_kwargs):
        return _FakeScalarResult()


def get_archived_algorithm_versions(organisation_id: str):
    return algoritme_router.get_archived_algorithm_versions(
        organisation_id=organisation_id,
        db=object(),  # ty:ignore[invalid-argument-type]
    )


def find_algoritme_owner(lars: str):
    return algoritme_router.find_algoritme_owner(
        db=object(),  # ty:ignore[invalid-argument-type]
        user=object(),  # ty:ignore[invalid-argument-type]
        lars=lars,
    )


def get_all_versions(lars: str, include_archived: bool):
    return algoritme_router.get_all_versions(
        db=object(),  # ty:ignore[invalid-argument-type]
        lars=lars,
        include_archived=include_archived,
    )


def get_available_actions(lars: str, organisation_id: str):
    return algoritme_router.get_available_actions(
        db=object(),  # ty:ignore[invalid-argument-type]
        user=object(),  # ty:ignore[invalid-argument-type]
        lars=lars,
        _=organisation_id,
    )


def update_state(lars: str, as_org: str, action_name: str):
    return algoritme_router.update_state(
        background_tasks=object(),  # ty:ignore[invalid-argument-type]
        db=object(),  # ty:ignore[invalid-argument-type]
        user=object(),  # ty:ignore[invalid-argument-type]
        lars=lars,
        as_org=as_org,
        action_name=action_name,
    )


def get_total_count():
    return algoritme_router.get_total_count(db=_FakeDb())  # ty:ignore[invalid-argument-type]


class TestGetArchivedAlgorithmVersions:
    def test_delegates_to_the_controller(self, monkeypatch):
        captured = {}
        monkeypatch.setattr(
            algoritme_router,
            "get_archived_versions",
            lambda db, organisation_id: (
                captured.update(organisation_id=organisation_id) or "result"
            ),
        )

        result = get_archived_algorithm_versions("org-a")

        assert result == "result"
        assert captured["organisation_id"] == "org-a"


class TestFindAlgoritmeOwner:
    def test_delegates_to_the_controller(self, monkeypatch):
        captured = {}
        monkeypatch.setattr(
            algoritme_router,
            "get_algoritme_owner",
            lambda db, user, lars: captured.update(lars=lars) or "owner",
        )

        result = find_algoritme_owner("00000001")

        assert result == "owner"
        assert captured["lars"] == "00000001"


class TestGetAllVersions:
    def test_delegates_with_include_archived(self, monkeypatch):
        captured = {}
        monkeypatch.setattr(
            algoritme_router,
            "get_algoritme_versions_by_id",
            lambda db, lars, include_archived: (
                captured.update(lars=lars, include_archived=include_archived) or "versions"
            ),
        )

        result = get_all_versions("00000001", True)

        assert result == "versions"
        assert captured == {"lars": "00000001", "include_archived": True}


class TestGetAvailableActions:
    def test_delegates_to_the_controller(self, monkeypatch):
        captured = {}
        monkeypatch.setattr(
            algoritme_router,
            "get_available_actions_by_lars",
            lambda db, user, lars: captured.update(lars=lars) or "actions",
        )

        result = get_available_actions("00000001", "org-a")

        assert result == "actions"
        assert captured == {"lars": "00000001"}


class TestUpdateState:
    def test_forwards_all_arguments_to_the_controller(self, monkeypatch):
        captured = {}
        monkeypatch.setattr(
            algoritme_router,
            "update_state_by_lars",
            lambda **kwargs: captured.update(kwargs) or "updated",
        )

        result = update_state("00000001", "org-a", "publish")

        assert result == "updated"
        assert captured["lars"] == "00000001"
        assert captured["as_org"] == "org-a"
        assert captured["action_key"] == "publish"
        # no client-supplied version id reaches the controller.
        assert "algorithm_version_id" not in captured


class TestGetTotalCount:
    def test_returns_the_scalar_count(self):
        assert get_total_count() == 42
