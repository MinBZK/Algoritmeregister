"""`RequireOwnership` -- the algorithm-ownership dependency guarding routes
like publish/retract -- was only partially covered (67%): the missing lines
are all three of its rejection branches. Repository is monkeypatched; no
real DB needed.
"""

from types import SimpleNamespace

import pytest
from fastapi import HTTPException

from app.crud.algoritme import AlgoritmeRepository
from app.middleware.authorisation.require_ownership import RequireOwnership


def fake_request(path_params) -> SimpleNamespace:
    return SimpleNamespace(path_params=path_params)


class _FakeDb:
    # AlgoritmeRepository.__del__ commits on GC.
    def commit(self):
        pass


def require_ownership(path_params) -> None:
    RequireOwnership(
        request=fake_request(path_params),  # ty:ignore[invalid-argument-type]
        db=_FakeDb(),  # ty:ignore[invalid-argument-type]
    )


class TestRequireOwnership:
    def test_missing_algorithm_id_is_a_bad_request(self):
        with pytest.raises(HTTPException) as ei:
            require_ownership({"organisation_id": "org-a"})

        assert ei.value.status_code == 400

    def test_unknown_algorithm_is_a_404(self, monkeypatch):
        monkeypatch.setattr(AlgoritmeRepository, "get_by_lars", lambda self, lars: None)

        with pytest.raises(HTTPException) as ei:
            require_ownership({"organisation_id": "org-a", "algorithm_id": "00000001"})

        assert ei.value.status_code == 404

    def test_algorithm_owned_by_a_different_org_is_a_403(self, monkeypatch):
        monkeypatch.setattr(
            AlgoritmeRepository,
            "get_by_lars",
            lambda self, lars: SimpleNamespace(owner="org-b"),
        )

        with pytest.raises(HTTPException) as ei:
            require_ownership({"organisation_id": "org-a", "algorithm_id": "00000001"})

        assert ei.value.status_code == 403

    def test_passes_when_the_org_owns_the_algorithm(self, monkeypatch):
        monkeypatch.setattr(
            AlgoritmeRepository,
            "get_by_lars",
            lambda self, lars: SimpleNamespace(owner="org-a"),
        )

        require_ownership(
            {"organisation_id": "org-a", "algorithm_id": "00000001"}
        )  # must not raise
