"""`app/routers/organisation.py` (the aanleverapi router) was mostly
untested (65%) -- every endpoint delegates one line to a controller, none
of those lines were covered. Auth is enforced via router-decorator
`dependencies=`, not consumed by the view functions themselves, so calling
them directly is auth-free.
"""

from types import SimpleNamespace

from fastapi import BackgroundTasks

from app.crud.organisation import OrganisationRepository
from app.routers import organisation as organisation_router
from app.schemas.misc import SortOrder


class _FakeDb:
    # OrganisationRepository.__del__ commits on GC.
    def commit(self):
        pass


class TestGetAllOrgs:
    def test_forwards_all_query_params_to_the_controller(self, monkeypatch):
        captured = {}
        monkeypatch.setattr(
            organisation_router,
            "get_orgs",
            lambda db, **kwargs: captured.update(kwargs) or "orgs",
        )

        fake_user = object()
        result = organisation_router.get_all_orgs(
            db=object(),  # ty:ignore[invalid-argument-type]
            user=fake_user,  # ty:ignore[invalid-argument-type]
            limit=50,
            skip=10,
            q="amsterdam",
            sort_by="name",
            order=SortOrder.desc,
        )

        assert result == "orgs"
        assert captured == {
            "user": fake_user,
            "limit": 50,
            "skip": 10,
            "q": "amsterdam",
            "sort_by": "name",
            "order": SortOrder.desc,
        }


class TestPostOrg:
    def test_delegates_to_the_controller(self, monkeypatch):
        captured = {}
        monkeypatch.setattr(
            organisation_router,
            "create_org",
            lambda db, body: captured.update(body=body) or "created",
        )
        monkeypatch.setattr(
            organisation_router, "schedule", lambda tasks, job, code: captured.update(indexed=code)
        )
        body = SimpleNamespace(code="org-a")

        result = organisation_router.post_org(
            body=body,  # ty:ignore[invalid-argument-type]
            db=object(),  # ty:ignore[invalid-argument-type]
            background_tasks=BackgroundTasks(),
        )

        assert result == "created"
        assert captured["body"] is body
        # De assistent moet de nieuwe organisatie kunnen vinden.
        assert captured["indexed"] == "org-a"


class TestPutOrg:
    def test_delegates_to_the_controller(self, monkeypatch):
        captured = {}
        monkeypatch.setattr(
            organisation_router,
            "update_org",
            lambda db, as_org, body: captured.update(as_org=as_org, body=body) or "updated",
        )
        monkeypatch.setattr(
            organisation_router, "schedule", lambda tasks, job, code: captured.update(indexed=code)
        )
        body = SimpleNamespace(code="org-a")

        result = organisation_router.put_org(
            body=body,  # ty:ignore[invalid-argument-type]
            db=object(),  # ty:ignore[invalid-argument-type]
            as_org="org-a",
            background_tasks=BackgroundTasks(),
        )

        assert result == "updated"
        assert captured == {"as_org": "org-a", "body": body, "indexed": "org-a"}


class TestDeleteOrg:
    def test_delegates_to_the_controller(self, monkeypatch):
        captured = {}
        monkeypatch.setattr(
            organisation_router,
            "remove_org",
            lambda db, as_org: captured.update(as_org=as_org),
        )
        monkeypatch.setattr(
            organisation_router,
            "OrganisationRepository",
            lambda db: SimpleNamespace(get_by_org_id=lambda org_id: SimpleNamespace(code="code-a")),
        )
        monkeypatch.setattr(
            organisation_router,
            "remove_source",
            lambda source_type, code: captured.update(removed=(source_type, code)),
        )

        organisation_router.delete_org(
            db=object(),  # ty:ignore[invalid-argument-type]
            as_org="org-a",
            background_tasks=BackgroundTasks(),
        )

        assert captured == {"as_org": "org-a", "removed": ("organisation", "code-a")}


class TestPutOrgShowPage:
    def test_delegates_to_the_controller_and_reindexes_the_page(self, monkeypatch):
        captured = {}
        updated = SimpleNamespace(code="code-a")
        monkeypatch.setattr(
            organisation_router,
            "update_org_show_page",
            lambda db, as_org, show_page: (
                captured.update(as_org=as_org, show_page=show_page) or updated
            ),
        )
        monkeypatch.setattr(
            organisation_router,
            "schedule",
            lambda tasks, job, code: captured.update(indexed=(job, code)),
        )

        result = organisation_router.put_org_show_page(
            db=object(),  # ty:ignore[invalid-argument-type]
            as_org="org-a",
            show_page=False,
            background_tasks=BackgroundTasks(),
        )

        assert result is updated
        # taking the page offline must reach the assistant's index too.
        assert captured == {
            "as_org": "org-a",
            "show_page": False,
            "indexed": (organisation_router.index_organisation, "code-a"),
        }


class TestGetOneFlow:
    def test_delegates_to_the_flow_controller(self, monkeypatch):
        captured = {}
        monkeypatch.setattr(
            organisation_router.flow_controller,
            "get_one",
            lambda db, as_org: captured.update(as_org=as_org) or "flow",
        )

        result = organisation_router.get_one_flow(
            db=object(),  # ty:ignore[invalid-argument-type]
            as_org="org-a",
        )

        assert result == "flow"
        assert captured == {"as_org": "org-a"}


class TestGetAltNames:
    def test_delegates_to_the_controller(self, monkeypatch):
        captured = {}
        monkeypatch.setattr(
            organisation_router,
            "get_alternative_values_from_columns",
            lambda db, as_org: captured.update(as_org=as_org) or ["alt1", "alt2"],
        )

        result = organisation_router.get_alt_names(
            db=object(),  # ty:ignore[invalid-argument-type]
            as_org="Some Org",
        )

        assert result == ["alt1", "alt2"]
        assert captured == {"as_org": "Some Org"}


class TestRecalculateHierarchyStats:
    def test_calls_the_repository_and_returns_a_status_message(self, monkeypatch):
        called = {"n": 0}
        monkeypatch.setattr(
            OrganisationRepository,
            "recalculate_hierarchy_stats",
            lambda self: called.update(n=called["n"] + 1),
        )

        result = organisation_router.recalculate_hierarchy_stats(
            db=_FakeDb()  # ty:ignore[invalid-argument-type]
        )

        assert called["n"] == 1
        assert result == {"status": "success", "message": "Hierarchy stats recalculated"}
