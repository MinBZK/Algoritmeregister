"""`OrganisationRepository.recalculate_hierarchy_stats` (Cognitive Complexity 25,
SonarQube `python:S3776`) recomputes the pre-computed hierarchy columns
(`has_published_descendants`, `descendant_algorithm_count`, `has_navigable_children`)
used throughout the org overview/navigation queries -- CLAUDE.md calls it out as
running "on every publish/retract". It had **zero real test coverage**: the only
existing reference (`test_organisation_router.py::TestRecalculateHierarchyStats`)
monkeypatches the method away to test that the router calls it, never the logic
itself.

Refactored the two pure-Python hotspots (the descendant-count propagation loop and
the navigable-org set-building) out into `_propagate_descendant_counts`,
`_navigable_org_ids`, `_parent_ids_with_navigable_children` -- the SQL-construction
steps around them have almost no branching and were left inline. These tests cover
the extracted functions directly (no DB) plus one end-to-end test of the full method
via `rollback_db` (savepoint session, never committed).
"""

from types import SimpleNamespace

import pytest

from app import models
from app.crud.organisation import OrganisationRepository
from app.middleware.authorisation.config._base import Flow
from app.middleware.authorisation.schemas import State
from app.schemas.misc import Language


def _row(org_id, parent_id, show_page=False, has_published_descendants=False):
    return SimpleNamespace(
        org_id=org_id,
        parent_id=parent_id,
        show_page=show_page,
        has_published_descendants=has_published_descendants,
    )


class TestPropagateDescendantCounts:
    def test_empty_map_yields_no_counts(self):
        assert OrganisationRepository._propagate_descendant_counts({}) == {}

    def test_orgs_with_no_own_count_contribute_nothing(self):
        org_map: dict[str, tuple[str | None, int]] = {"a": (None, 0), "b": ("a", 0)}
        assert OrganisationRepository._propagate_descendant_counts(org_map) == {}

    def test_propagates_a_leafs_count_to_every_ancestor(self):
        # root <- child <- grandchild(own_count=3)
        org_map: dict[str, tuple[str | None, int]] = {
            "root": (None, 0),
            "child": ("root", 0),
            "grandchild": ("child", 3),
        }
        result = OrganisationRepository._propagate_descendant_counts(org_map)
        assert result == {"child": 3, "root": 3}
        # The leaf's own count is never added to itself.
        assert "grandchild" not in result

    def test_sums_contributions_from_multiple_descendants(self):
        # root has two children, each with their own published count.
        org_map: dict[str, tuple[str | None, int]] = {
            "root": (None, 0),
            "child_a": ("root", 2),
            "child_b": ("root", 5),
        }
        result = OrganisationRepository._propagate_descendant_counts(org_map)
        assert result == {"root": 7}

    def test_a_root_orgs_own_count_is_never_propagated_to_itself(self):
        org_map: dict[str, tuple[str | None, int]] = {"root": (None, 4)}
        assert OrganisationRepository._propagate_descendant_counts(org_map) == {}

    def test_stops_walking_at_a_parent_id_missing_from_the_map(self):
        # Defensive case: a parent_id that isn't itself a key in org_map (shouldn't
        # happen for real data, but the walk must not raise).
        org_map: dict[str, tuple[str | None, int]] = {"orphan": ("ghost-parent", 1)}
        result = OrganisationRepository._propagate_descendant_counts(org_map)
        assert result == {"ghost-parent": 1}


class TestNavigableOrgIds:
    def test_own_published_algorithms_make_an_org_navigable(self):
        details = [_row("a", None)]
        assert OrganisationRepository._navigable_org_ids(details, {"a"}) == {"a"}

    def test_show_page_makes_an_org_navigable_even_without_algorithms(self):
        details = [_row("a", None, show_page=True)]
        assert OrganisationRepository._navigable_org_ids(details, set()) == {"a"}

    def test_a_published_descendant_makes_an_org_navigable(self):
        details = [_row("a", None, has_published_descendants=True)]
        assert OrganisationRepository._navigable_org_ids(details, set()) == {"a"}

    def test_an_org_with_none_of_the_three_is_not_navigable(self):
        details = [_row("a", None)]
        assert OrganisationRepository._navigable_org_ids(details, set()) == set()


class TestParentIdsWithNavigableChildren:
    def test_collects_parents_of_navigable_orgs(self):
        details = [_row("child", "parent")]
        result = OrganisationRepository._parent_ids_with_navigable_children(details, {"child"})
        assert result == {"parent"}

    def test_a_root_navigable_org_contributes_no_parent(self):
        details = [_row("root", None)]
        result = OrganisationRepository._parent_ids_with_navigable_children(details, {"root"})
        assert result == set()

    def test_a_non_navigable_orgs_parent_is_not_included(self):
        details = [_row("child", "parent")]
        result = OrganisationRepository._parent_ids_with_navigable_children(details, set())
        assert result == set()


@pytest.fixture
def repo(rollback_db):
    return OrganisationRepository(rollback_db)


def make_org(
    session, *, code: str, org_id: str, parent_id: str | None = None
) -> models.Organisation:
    org = models.Organisation(
        code=code, org_id=org_id, parent_id=parent_id, flow=Flow.SELF_PUBLISH_TWO
    )
    session.add(org)
    session.flush()
    return org


def make_published_algoritme(session, org: models.Organisation, *, lars: str) -> None:
    algoritme = models.Algoritme(lars=lars, organisation_id=org.id)
    session.add(algoritme)
    session.flush()
    session.add(
        models.AlgoritmeVersion(
            algoritme_id=algoritme.id, language=Language.NLD, state=State.PUBLISHED
        )
    )
    session.flush()


class TestRecalculateHierarchyStatsEndToEnd:
    def test_propagates_stats_up_a_three_level_hierarchy(self, repo, rollback_db):
        root = make_org(rollback_db, code="test-hs-root", org_id="test-hs-root-id")
        child = make_org(
            rollback_db, code="test-hs-child", org_id="test-hs-child-id", parent_id=root.org_id
        )
        grandchild = make_org(
            rollback_db,
            code="test-hs-grandchild",
            org_id="test-hs-grandchild-id",
            parent_id=child.org_id,
        )
        make_published_algoritme(rollback_db, grandchild, lars="00020001")

        repo.recalculate_hierarchy_stats()
        rollback_db.expire_all()

        refreshed_root = rollback_db.get(models.Organisation, root.id)
        refreshed_child = rollback_db.get(models.Organisation, child.id)
        refreshed_grandchild = rollback_db.get(models.Organisation, grandchild.id)
        assert refreshed_root is not None
        assert refreshed_child is not None
        assert refreshed_grandchild is not None

        # The leaf itself: no descendants of its own.
        assert refreshed_grandchild.descendant_algorithm_count == 0
        assert refreshed_grandchild.has_published_descendants is False
        # It has no children at all, so it can't have navigable ones either.
        assert refreshed_grandchild.has_navigable_children is False

        # Both ancestors get the leaf's published count propagated up.
        assert refreshed_child.descendant_algorithm_count == 1
        assert refreshed_child.has_published_descendants is True
        # child's own direct child (grandchild) has its own published algorithm,
        # which makes it navigable, which makes child.has_navigable_children True.
        assert refreshed_child.has_navigable_children is True

        assert refreshed_root.descendant_algorithm_count == 1
        assert refreshed_root.has_published_descendants is True
        # root's own direct child (child) is itself navigable -- not because child
        # has its own algorithm, but because child.has_published_descendants is now
        # True (set earlier in the very same recalculation).
        assert refreshed_root.has_navigable_children is True

    def test_an_org_with_no_published_algorithms_anywhere_gets_all_false_zero(
        self, repo, rollback_db
    ):
        org = make_org(rollback_db, code="test-hs-empty", org_id="test-hs-empty-id")

        repo.recalculate_hierarchy_stats()
        rollback_db.expire_all()

        refreshed = rollback_db.get(models.Organisation, org.id)
        assert refreshed is not None
        assert refreshed.descendant_algorithm_count == 0
        assert refreshed.has_published_descendants is False
        assert refreshed.has_navigable_children is False
