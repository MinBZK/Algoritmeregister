"""`AkPageRepository`'s tree-navigation and tree-mutation methods
(`get_navigation_tree`, `get_subtree_ids`, `next_position`,
`get_ancestor_ids`, `count_descendants`, `get_children`,
`renumber_siblings`, `reorder_siblings`, `move_page`) were almost entirely
untested. `rollback_db` savepoint session.
"""

import pytest

from app import schemas
from app.crud.ak_page import AkPageRepository
from app.domain.ak_content import AkPageType


@pytest.fixture
def repo(rollback_db):
    return AkPageRepository(rollback_db)


def _page(repo, slug: str, *, parent_id: int | None = None) -> schemas.AkPageDB:
    # Mirrors app/controllers/ak_page.py's create-page flow: upsert_page()
    # itself always defaults position to 0, the caller is responsible for
    # calling next_position() first.
    page, _ = repo.upsert_page(
        schemas.AkPageIn(
            slug=slug,
            page_type=AkPageType.PAGE,
            parent_id=parent_id,
            position=repo.next_position(parent_id),
        )
    )
    return page


def _publish(
    repo,
    page: schemas.AkPageDB,
    *,
    title: str,
    body: str = "# Inhoud",
    body_html: str | None = None,
):
    revision, _ = repo.upsert_revision_if_changed(
        page.id,
        schemas.AkPageRevisionUpdatable(title=title, body=body, body_html=body_html),
        edited_by="test",
    )
    repo.publish_page(page.id, revision.id)


class TestGetNavigationTree:
    def test_lists_a_published_page_with_its_title_and_is_published(self, repo):
        page = _page(repo, "test-tree-nav-a")
        _publish(repo, page, title="Navigatietitel")

        tree = {n.id: n for n in repo.get_navigation_tree()}

        assert tree[page.id].title == "Navigatietitel"
        assert tree[page.id].is_published is True

    def test_an_unpublished_page_has_no_title_and_is_not_published(self, repo):
        page = _page(repo, "test-tree-nav-draft")

        tree = {n.id: n for n in repo.get_navigation_tree()}

        assert tree[page.id].title is None
        assert tree[page.id].is_published is False

    def test_excludes_pages_hidden_from_navigation_by_default(self, repo):
        page, _ = repo.upsert_page(
            schemas.AkPageIn(slug="test-tree-nav-hidden", page_type=AkPageType.PAGE)
        )
        repo.update_page_metadata(
            page.id, schemas.AkPageUpdatable(slug=page.slug, in_navigation=False)
        )

        visible_ids = [n.id for n in repo.get_navigation_tree()]
        all_ids = [n.id for n in repo.get_navigation_tree(include_hidden=True)]

        assert page.id not in visible_ids
        assert page.id in all_ids

    def test_falls_back_to_a_derived_summary_when_none_was_entered(self, repo):
        page = _page(repo, "test-tree-nav-summary")
        _publish(
            repo,
            page,
            title="Titel",
            body="Een lange inleidende alinea over het onderwerp.",
            body_html="<p>Een lange inleidende alinea over het onderwerp.</p>",
        )

        node = next(n for n in repo.get_navigation_tree() if n.id == page.id)

        assert node.summary
        assert node.summary != ""


class TestGetSubtreeIds:
    def test_returns_the_page_itself_and_every_descendant(self, repo):
        root = _page(repo, "test-tree-subtree-root")
        child = _page(repo, "test-tree-subtree-child", parent_id=root.id)
        grandchild = _page(repo, "test-tree-subtree-grandchild", parent_id=child.id)
        unrelated = _page(repo, "test-tree-subtree-unrelated")

        subtree_ids = repo.get_subtree_ids(root.id)

        assert set(subtree_ids) == {root.id, child.id, grandchild.id}
        assert unrelated.id not in subtree_ids

    def test_a_leaf_page_returns_only_itself(self, repo):
        leaf = _page(repo, "test-tree-subtree-leaf")

        assert repo.get_subtree_ids(leaf.id) == [leaf.id]


class TestNextPosition:
    def test_is_zero_for_the_first_child(self, repo):
        parent = _page(repo, "test-tree-position-parent")

        assert repo.next_position(parent.id) == 0

    def test_increments_after_each_sibling(self, repo):
        parent = _page(repo, "test-tree-position-parent-b")
        _page(repo, "test-tree-position-child-1", parent_id=parent.id)

        assert repo.next_position(parent.id) == 1

        _page(repo, "test-tree-position-child-2", parent_id=parent.id)

        assert repo.next_position(parent.id) == 2


class TestGetAncestorIds:
    def test_returns_every_ancestor_up_to_the_root(self, repo):
        root = _page(repo, "test-tree-ancestors-root")
        child = _page(repo, "test-tree-ancestors-child", parent_id=root.id)
        grandchild = _page(repo, "test-tree-ancestors-grandchild", parent_id=child.id)

        ancestors = repo.get_ancestor_ids(grandchild.id)

        assert set(ancestors) == {root.id, child.id}

    def test_a_root_page_has_no_ancestors(self, repo):
        root = _page(repo, "test-tree-ancestors-only-root")

        assert repo.get_ancestor_ids(root.id) == []


class TestCountDescendants:
    def test_counts_the_subtree_excluding_the_page_itself(self, repo):
        root = _page(repo, "test-tree-count-root")
        _page(repo, "test-tree-count-child-1", parent_id=root.id)
        _page(repo, "test-tree-count-child-2", parent_id=root.id)

        assert repo.count_descendants(root.id) == 2

    def test_count_published_descendants_only_counts_live_pages(self, repo):
        root = _page(repo, "test-tree-count-pub-root")
        published_child = _page(repo, "test-tree-count-pub-child", parent_id=root.id)
        _publish(repo, published_child, title="Gepubliceerd")
        _page(repo, "test-tree-count-pub-draft", parent_id=root.id)

        assert repo.count_published_descendants(root.id) == 1

    def test_count_published_descendants_is_zero_for_a_leaf(self, repo):
        leaf = _page(repo, "test-tree-count-pub-leaf")

        assert repo.count_published_descendants(leaf.id) == 0


class TestGetChildren:
    def test_orders_children_by_position(self, repo):
        parent = _page(repo, "test-tree-children-parent")
        first = _page(repo, "test-tree-children-a", parent_id=parent.id)
        second = _page(repo, "test-tree-children-b", parent_id=parent.id)

        children = repo.get_children(parent.id)

        assert [c.id for c in children] == [first.id, second.id]

    def test_root_level_uses_none_as_the_parent(self, repo):
        root = _page(repo, "test-tree-children-root-level")

        assert root.id in [c.id for c in repo.get_children(None)]


class TestRenumberAndReorderSiblings:
    def test_renumber_siblings_closes_gaps(self, repo):
        parent = _page(repo, "test-tree-renumber-parent")
        first = _page(repo, "test-tree-renumber-a", parent_id=parent.id)
        second = _page(repo, "test-tree-renumber-b", parent_id=parent.id)
        third = _page(repo, "test-tree-renumber-c", parent_id=parent.id)
        # Simulate a gap the way a delete would leave one, by reordering
        # around a missing middle position.
        repo.reorder_siblings(parent.id, [first.id, third.id, second.id])

        repo.renumber_siblings(parent.id)

        positions = {c.id: c.position for c in repo.get_children(parent.id)}
        assert sorted(positions.values()) == [0, 1, 2]

    def test_reorder_siblings_applies_the_given_order(self, repo):
        parent = _page(repo, "test-tree-reorder-parent")
        first = _page(repo, "test-tree-reorder-a", parent_id=parent.id)
        second = _page(repo, "test-tree-reorder-b", parent_id=parent.id)

        repo.reorder_siblings(parent.id, [second.id, first.id])

        children = repo.get_children(parent.id)
        assert [c.id for c in children] == [second.id, first.id]

    def test_reorder_siblings_appends_ids_missing_from_the_given_order(self, repo):
        parent = _page(repo, "test-tree-reorder-stale-parent")
        first = _page(repo, "test-tree-reorder-stale-a", parent_id=parent.id)
        second = _page(repo, "test-tree-reorder-stale-b", parent_id=parent.id)

        # A stale client list that only knows about `second`.
        repo.reorder_siblings(parent.id, [second.id])

        children = repo.get_children(parent.id)
        assert [c.id for c in children] == [second.id, first.id]


class TestMovePage:
    def test_reparents_the_page(self, repo):
        old_parent = _page(repo, "test-tree-move-old-parent")
        new_parent = _page(repo, "test-tree-move-new-parent")
        page = _page(repo, "test-tree-move-page", parent_id=old_parent.id)

        repo.move_page(page.id, new_parent.id)

        assert page.id in [c.id for c in repo.get_children(new_parent.id)]
        assert page.id not in [c.id for c in repo.get_children(old_parent.id)]

    def test_rewrites_the_path_of_the_page_and_its_descendants(self, repo):
        old_parent = _page(repo, "test-tree-move-path-old")
        new_parent = _page(repo, "test-tree-move-path-new")
        page = _page(repo, "test-tree-move-path-page", parent_id=old_parent.id)
        child = _page(repo, "test-tree-move-path-child", parent_id=page.id)

        old_page_path = page.path
        old_child_path = child.path

        repo.move_page(page.id, new_parent.id)

        moved_page = repo.get_by_path(f"{new_parent.path}/test-tree-move-path-page")
        assert moved_page is not None
        moved_child = repo.get_children(moved_page.id)[0]
        assert moved_child.path == f"{moved_page.path}/test-tree-move-path-child"
        assert moved_page.path != old_page_path
        assert moved_child.path != old_child_path

    def test_leaves_a_redirect_behind_at_the_old_path(self, repo):
        old_parent = _page(repo, "test-tree-move-redirect-old")
        new_parent = _page(repo, "test-tree-move-redirect-new")
        page = _page(repo, "test-tree-move-redirect-page", parent_id=old_parent.id)
        old_path = page.path

        repo.move_page(page.id, new_parent.id)

        redirect = repo.get_redirect_by_old_path(old_path)
        assert redirect is not None
        assert redirect.page_id == page.id

    def test_renaming_via_new_slug_also_leaves_a_redirect(self, repo):
        page = _page(repo, "test-tree-move-rename-page")
        old_path = page.path

        repo.move_page(page.id, page.parent_id, new_slug="test-tree-move-renamed")

        assert repo.get_redirect_by_old_path(old_path) is not None
        assert repo.get_by_path(old_path) is None

    def test_moving_a_missing_page_returns_an_empty_list_of_changes(self, repo):
        assert repo.move_page(999999, None) == []

    def test_reordering_within_the_new_parent_is_applied(self, repo):
        new_parent = _page(repo, "test-tree-move-position-parent")
        existing = _page(repo, "test-tree-move-position-existing", parent_id=new_parent.id)
        moved = _page(repo, "test-tree-move-position-page")

        repo.move_page(moved.id, new_parent.id, new_position=0)

        children = repo.get_children(new_parent.id)
        assert [c.id for c in children] == [moved.id, existing.id]


class TestGetPageByRedirect:
    def test_resolves_to_the_pages_current_content(self, repo):
        old_parent = _page(repo, "test-tree-redirect-resolve-old")
        new_parent = _page(repo, "test-tree-redirect-resolve-new")
        page = _page(repo, "test-tree-redirect-resolve-page", parent_id=old_parent.id)
        _publish(repo, page, title="Verplaatste pagina")
        old_path = page.path

        repo.move_page(page.id, new_parent.id)

        resolved = repo.get_page_by_redirect(old_path)
        assert resolved is not None
        assert resolved.title == "Verplaatste pagina"

    def test_returns_none_for_an_unknown_path(self, repo):
        assert repo.get_page_by_redirect("/nooit-bestaan") is None
