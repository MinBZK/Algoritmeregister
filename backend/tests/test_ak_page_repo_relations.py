"""`AkPageRepository`'s relation graph and the two related-pages read
queries (badge/filterable-table macros, brok 3.4) were almost entirely
untested. `rollback_db` savepoint session, same reasoning as
`test_ak_page_repo_metadata.py`.
"""

import pytest

from app import schemas
from app.crud.ak_page import AkPageRepository
from app.domain.ak_content import AkPageType, AkTaxonomyType
from app.domain.errors import EntityValidationError


@pytest.fixture
def repo(rollback_db):
    return AkPageRepository(rollback_db)


def _make_published_page(repo, slug: str, *, title: str = "Titel") -> schemas.AkPageDB:
    page, _ = repo.upsert_page(schemas.AkPageIn(slug=slug, page_type=AkPageType.VEREISTE))
    revision, _ = repo.upsert_revision_if_changed(
        page.id,
        schemas.AkPageRevisionUpdatable(title=title, body=f"# {title}"),
        edited_by="test",
    )
    repo.publish_page(page.id, revision.id)
    return page


class TestAddRelation:
    def test_rejects_a_page_relating_to_itself(self, repo):
        page = _make_published_page(repo, "test-relation-self")

        with pytest.raises(EntityValidationError, match="cannot relate to itself"):
            repo.add_relation(page.id, page.id, AkPageType.MAATREGEL)

    def test_creates_a_directed_relation(self, repo):
        from_page = _make_published_page(repo, "test-relation-from")
        to_page = _make_published_page(repo, "test-relation-to")

        relation = repo.add_relation(from_page.id, to_page.id, AkPageType.MAATREGEL)

        assert relation.from_page_id == from_page.id
        assert relation.to_page_id == to_page.id


class TestGetRelations:
    def test_get_relations_from_returns_outgoing_relations(self, repo):
        from_page = _make_published_page(repo, "test-relations-from-a")
        to_page = _make_published_page(repo, "test-relations-from-b")
        repo.add_relation(from_page.id, to_page.id, AkPageType.MAATREGEL)

        relations = repo.get_relations_from(from_page.id)

        assert [r.to_page_id for r in relations] == [to_page.id]
        assert repo.get_relations_from(to_page.id) == []

    def test_get_relations_from_filters_by_relation_type(self, repo):
        from_page = _make_published_page(repo, "test-relations-filter-a")
        to_page = _make_published_page(repo, "test-relations-filter-b")
        repo.add_relation(from_page.id, to_page.id, AkPageType.MAATREGEL)

        assert repo.get_relations_from(from_page.id, AkPageType.MAATREGEL) != []
        assert repo.get_relations_from(from_page.id, AkPageType.HULPMIDDEL) == []

    def test_get_relations_to_returns_incoming_relations(self, repo):
        from_page = _make_published_page(repo, "test-relations-to-a")
        to_page = _make_published_page(repo, "test-relations-to-b")
        repo.add_relation(from_page.id, to_page.id, AkPageType.MAATREGEL)

        relations = repo.get_relations_to(to_page.id)

        assert [r.from_page_id for r in relations] == [from_page.id]
        assert repo.get_relations_to(from_page.id) == []

    def test_delete_relation(self, repo):
        from_page = _make_published_page(repo, "test-relations-delete-a")
        to_page = _make_published_page(repo, "test-relations-delete-b")
        repo.add_relation(from_page.id, to_page.id, AkPageType.MAATREGEL)

        repo.delete_relation(from_page.id, to_page.id, AkPageType.MAATREGEL)

        assert repo.get_relations_from(from_page.id) == []

    def test_delete_relation_is_a_no_op_when_it_does_not_exist(self, repo):
        from_page = _make_published_page(repo, "test-relations-noop-a")
        to_page = _make_published_page(repo, "test-relations-noop-b")

        repo.delete_relation(from_page.id, to_page.id, AkPageType.MAATREGEL)  # must not raise


class TestGetRelatedPages:
    def test_unscoped_returns_every_published_page_of_that_type(self, repo):
        page = _make_published_page(repo, "test-related-unscoped", title="Vereiste Een")

        results = repo.get_related_pages(AkPageType.VEREISTE)

        assert page.id in [r.id for r in results]

    def test_excludes_pages_of_a_different_type(self, repo):
        page, _ = repo.upsert_page(
            schemas.AkPageIn(slug="test-related-wrong-type", page_type=AkPageType.MAATREGEL)
        )
        revision, _ = repo.upsert_revision_if_changed(
            page.id,
            schemas.AkPageRevisionUpdatable(title="Een maatregel", body="# Een maatregel"),
            edited_by="test",
        )
        repo.publish_page(page.id, revision.id)

        results = repo.get_related_pages(AkPageType.VEREISTE)

        assert page.id not in [r.id for r in results]

    def test_excludes_unpublished_pages(self, repo):
        page, _ = repo.upsert_page(
            schemas.AkPageIn(slug="test-related-unpublished", page_type=AkPageType.VEREISTE)
        )
        repo.upsert_revision_if_changed(
            page.id,
            schemas.AkPageRevisionUpdatable(title="Nooit gepubliceerd", body="# Concept"),
            edited_by="test",
        )
        # deliberately not calling publish_page

        results = repo.get_related_pages(AkPageType.VEREISTE)

        assert page.id not in [r.id for r in results]

    def test_scoped_by_taxonomy_value(self, repo):
        matching = _make_published_page(repo, "test-related-tax-match", title="Matcht")
        other = _make_published_page(repo, "test-related-tax-other", title="Matcht niet")
        term = repo.add_term(
            schemas.AkTaxonomyTermIn(
                slug="test-tax-scope",
                label="Scope",
                taxonomy_type=AkTaxonomyType.ONDERWERP,
            )
        )
        repo.assign_term(matching.id, term.id)

        results = repo.get_related_pages(
            AkPageType.VEREISTE,
            taxonomy_type=AkTaxonomyType.ONDERWERP,
            taxonomy_value="test-tax-scope",
        )

        result_ids = [r.id for r in results]
        assert matching.id in result_ids
        assert other.id not in result_ids
        # the matched row should also carry the term as a tag chip
        matched_row = next(r for r in results if r.id == matching.id)
        assert "Scope" in matched_row.onderwerp

    def test_scoped_by_relation_target_path(self, repo):
        target = _make_published_page(repo, "test-related-target")
        pointing = _make_published_page(repo, "test-related-pointing")
        not_pointing = _make_published_page(repo, "test-related-not-pointing")
        repo.add_relation(pointing.id, target.id, AkPageType.VEREISTE)

        results = repo.get_related_pages(AkPageType.VEREISTE, relation_target_path=target.path)

        result_ids = [r.id for r in results]
        assert pointing.id in result_ids
        assert not_pointing.id not in result_ids


class TestGetRelationsFromResolved:
    def test_resolves_outgoing_relations_to_display_data(self, repo):
        source = _make_published_page(repo, "test-resolved-source")
        target = _make_published_page(repo, "test-resolved-target", title="Doelpagina")
        repo.add_relation(source.id, target.id, AkPageType.MAATREGEL)

        results = repo.get_relations_from_resolved(source.id, AkPageType.MAATREGEL)

        assert [r.title for r in results] == ["Doelpagina"]
        assert results[0].rol == []

    def test_filters_by_relation_type(self, repo):
        source = _make_published_page(repo, "test-resolved-filter-source")
        target = _make_published_page(repo, "test-resolved-filter-target")
        repo.add_relation(source.id, target.id, AkPageType.MAATREGEL)

        assert repo.get_relations_from_resolved(source.id, AkPageType.HULPMIDDEL) == []
