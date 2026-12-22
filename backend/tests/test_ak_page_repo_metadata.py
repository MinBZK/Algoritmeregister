"""`AkPageRepository`'s small side-table CRUD (sources, exceptions,
redirects, glossary terms, taxonomy terms) was almost entirely untested --
466 statements in this file, only 66.8% covered. These methods have no
dependency on the page tree's structure, so a `rollback_db` savepoint session
(never committed) is enough, matching the plan's stated preference for new
repository tests.
"""

import pytest

from app import schemas
from app.crud.ak_page import AkPageRepository
from app.domain.ak_content import AkPageRedirectReason, AkPageType, AkTaxonomyType
from app.domain.errors import EntityConflictError


@pytest.fixture
def repo(rollback_db):
    return AkPageRepository(rollback_db)


@pytest.fixture
def page(repo):
    created, _ = repo.upsert_page(
        schemas.AkPageIn(slug="test-metadata-page", page_type=AkPageType.PAGE)
    )
    return created


class TestSources:
    def test_add_and_list_sources_for_a_page(self, repo, page):
        repo.add_source(page.id, "vindplaats", "AVG art. 5")

        sources = repo.get_sources_for_page(page.id)

        assert [s.source_value for s in sources] == ["AVG art. 5"]

    def test_delete_source(self, repo, page):
        created = repo.add_source(page.id, "vindplaats", "AVG art. 5")

        repo.delete_source(created.id)

        assert repo.get_sources_for_page(page.id) == []

    def test_delete_source_is_a_no_op_for_an_unknown_id(self, repo):
        repo.delete_source(999999)  # must not raise


class TestExceptions:
    def test_add_and_list_exceptions_ordered_by_position(self, repo, page):
        repo.add_exception(page.id, 2, "Uitzondering B")
        repo.add_exception(page.id, 1, "Uitzondering A")

        exceptions = repo.get_exceptions_for_page(page.id)

        assert [e.expression for e in exceptions] == ["Uitzondering A", "Uitzondering B"]

    def test_delete_exception(self, repo, page):
        created = repo.add_exception(page.id, 1, "Uitzondering A")

        repo.delete_exception(created.id)

        assert repo.get_exceptions_for_page(page.id) == []

    def test_delete_exception_is_a_no_op_for_an_unknown_id(self, repo):
        repo.delete_exception(999999)  # must not raise


class TestRedirects:
    def test_add_and_find_a_redirect_by_old_path(self, repo, page):
        repo.add_redirect("/oude/pad", page.id, AkPageRedirectReason.MOVE)

        redirect = repo.get_redirect_by_old_path("/oude/pad")

        assert redirect is not None
        assert redirect.page_id == page.id
        assert redirect.reason == AkPageRedirectReason.MOVE

    def test_returns_none_for_an_unknown_path(self, repo):
        assert repo.get_redirect_by_old_path("/nooit-bestaan") is None

    def test_delete_redirect(self, repo, page):
        created = repo.add_redirect("/oude/pad", page.id, AkPageRedirectReason.RENAME)

        repo.delete_redirect(created.id)

        assert repo.get_redirect_by_old_path("/oude/pad") is None

    def test_delete_redirect_is_a_no_op_for_an_unknown_id(self, repo):
        repo.delete_redirect(999999)  # must not raise


class TestGlossaryTerms:
    def test_add_get_and_delete_a_term(self, repo):
        created = repo.add_glossary_term("test-term-aanbieder", "Een natuurlijke persoon...")

        assert repo.get_glossary_term_by_term("test-term-aanbieder").definition == (
            "Een natuurlijke persoon..."
        )
        assert created.term in [t.term for t in repo.get_glossary_terms()]

        repo.delete_glossary_term(created.id)

        assert repo.get_glossary_term_by_term("test-term-aanbieder") is None

    def test_get_glossary_term_by_term_returns_none_when_absent(self, repo):
        assert repo.get_glossary_term_by_term("test-term-does-not-exist") is None

    def test_delete_glossary_term_is_a_no_op_for_an_unknown_id(self, repo):
        repo.delete_glossary_term(999999)  # must not raise

    def test_upsert_creates_when_the_term_is_new(self, repo):
        term, created = repo.upsert_glossary_term("test-term-nieuw", "Definitie 1")

        assert created is True
        assert term.definition == "Definitie 1"

    def test_upsert_updates_the_definition_when_the_term_already_exists(self, repo):
        repo.upsert_glossary_term("test-term-bestaand", "Oude definitie")

        term, created = repo.upsert_glossary_term("test-term-bestaand", "Nieuwe definitie")

        assert created is False
        assert term.definition == "Nieuwe definitie"
        assert repo.get_glossary_term_by_term("test-term-bestaand").definition == (
            "Nieuwe definitie"
        )


@pytest.fixture
def term(repo):
    return repo.add_term(
        schemas.AkTaxonomyTermIn(
            slug="test-term-privacy", label="Privacy", taxonomy_type=AkTaxonomyType.ONDERWERP
        )
    )


class TestTaxonomyTerms:
    def test_get_terms_by_type_returns_only_that_axis(self, repo, term):
        repo.add_term(
            schemas.AkTaxonomyTermIn(
                slug="test-term-rol-a", label="Rol A", taxonomy_type=AkTaxonomyType.ROL
            )
        )

        # The dev DB already holds the real ONDERWERP/ROL terms, so this
        # checks membership/exclusion against that real data rather than
        # assuming an empty table.
        onderwerp_slugs = [t.slug for t in repo.get_terms_by_type(AkTaxonomyType.ONDERWERP)]

        assert term.slug in onderwerp_slugs
        assert "test-term-rol-a" not in onderwerp_slugs

    def test_set_term_page_links_a_term_to_its_describing_page(self, repo, term, page):
        repo.set_term_page(term.id, page.id)

        onderwerp_terms = repo.get_terms_by_type(AkTaxonomyType.ONDERWERP)
        updated = next(t for t in onderwerp_terms if t.id == term.id)
        assert updated.page_id == page.id

    def test_set_term_page_can_clear_the_link(self, repo, term, page):
        repo.set_term_page(term.id, page.id)

        repo.set_term_page(term.id, None)

        onderwerp_terms = repo.get_terms_by_type(AkTaxonomyType.ONDERWERP)
        updated = next(t for t in onderwerp_terms if t.id == term.id)
        assert updated.page_id is None

    def test_set_term_page_is_a_no_op_for_an_unknown_term(self, repo):
        repo.set_term_page(999999, 1)  # must not raise

    def test_assign_and_list_terms_for_a_page(self, repo, term, page):
        repo.assign_term(page.id, term.id)

        terms = repo.get_terms_for_page(page.id)

        assert [t.id for t in terms] == [term.id]

    def test_unassign_term(self, repo, term, page):
        repo.assign_term(page.id, term.id)

        repo.unassign_term(page.id, term.id)

        assert repo.get_terms_for_page(page.id) == []

    def test_unassign_term_is_a_no_op_when_never_assigned(self, repo, term, page):
        repo.unassign_term(page.id, term.id)  # must not raise

    def test_count_pages_for_term(self, repo, term, page):
        assert repo.count_pages_for_term(term.id) == 0

        repo.assign_term(page.id, term.id)

        assert repo.count_pages_for_term(term.id) == 1

    def test_delete_term_removes_an_unused_term(self, repo, term):
        repo.delete_term(term.id)

        remaining_ids = [t.id for t in repo.get_terms_by_type(AkTaxonomyType.ONDERWERP)]
        assert term.id not in remaining_ids

    def test_delete_term_is_a_no_op_for_an_unknown_id(self, repo):
        repo.delete_term(999999)  # must not raise

    def test_delete_term_refuses_when_still_assigned_to_a_page(self, repo, term, page):
        repo.assign_term(page.id, term.id)
        # delete_term rolls back on the RESTRICT violation below. Under the
        # rollback_db savepoint session that would otherwise unwind the
        # assignment above too (it has no commit of its own yet) -- a commit
        # here releases a savepoint (per rollback_db's own docstring), giving
        # the internal rollback a boundary that stops at the failed delete
        # instead of undoing the assignment as well.
        repo.session.commit()

        with pytest.raises(EntityConflictError, match="1 page"):
            repo.delete_term(term.id)

        # The RESTRICT violation's rollback must not have taken the
        # assignment (or the term) down with it.
        assert repo.count_pages_for_term(term.id) == 1
