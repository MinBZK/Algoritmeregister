"""`app/controllers/smart_search.py::perform_smart_search` had a Cognitive Complexity of 27
(SonarQube `python:S3776`), driven mostly by its ~12 independent optional-filter blocks and the
nested `organisationtype`/`organisation` branches inside them. Refactored into one pure helper
per filter (`_status_filter`, `_organisationtype_filter`, ...), each returning
``(SelectedFilters | None, [query_filter]) | None`` (``None`` meaning "not applicable"), assembled
by `_build_optional_filters`. These tests exercise those helpers directly -- no DB needed, since
none of them (except the two that delegate to `org_repo`, faked here) touch the database.
"""

from typing import cast

from sqlalchemy.orm import Session

from app import models, schemas
from app.controllers.smart_search import (
    _build_optional_filters,
    _category_filter,
    _ministry_filter,
    _ministry_national_orgtype_filter,
    _open_source_filter,
    _organisation_filter,
    _organisationtype_filter,
    _provider_filter,
    _publicationcategory_filter,
    _relatie_ministerie_filter,
    _searchtext_filter,
    _status_filter,
)
from app.schemas.misc import Language, OrgType


class _FakeOrgRepo:
    def __init__(self, *, name=None, descendants=None, ministry_name=None):
        self._name = name
        self._descendants = descendants or []
        self._ministry_name = ministry_name

    def get_name_by_org_id(self, _org_id, _language):
        return self._name

    def get_descendant_org_ids(self, _org_id):
        return self._descendants

    def get_ministry_name_by_relation(self, _ministry, _language):
        return self._ministry_name


def _unwrap(
    result: tuple[schemas.SelectedFilters | None, list] | None,
) -> tuple[schemas.SelectedFilters | None, list]:
    assert result is not None
    return result


class TestStatusFilter:
    def test_returns_none_when_absent(self):
        assert _status_filter(None) is None
        assert _status_filter("") is None

    def test_builds_selected_and_query_filter(self):
        selected, filters = _unwrap(_status_filter("In gebruik"))
        assert selected == schemas.SelectedFilters(key="status", value="In gebruik")
        assert len(filters) == 1
        assert filters[0].compare(models.AlgoritmeVersion.status == "In gebruik")


class TestProviderFilter:
    def test_returns_none_when_absent(self):
        assert _provider_filter(None) is None

    def test_builds_selected_and_query_filter(self):
        selected, filters = _unwrap(_provider_filter("ACME"))
        assert selected == schemas.SelectedFilters(key="provider", value="ACME")
        assert filters[0].compare(models.AlgoritmeVersion.provider == "ACME")


class TestPublicationcategoryFilter:
    def test_returns_none_when_absent(self):
        assert _publicationcategory_filter(None) is None

    def test_builds_selected_and_query_filter(self):
        selected, filters = _unwrap(_publicationcategory_filter("Hoog-risico AI-systeem"))
        assert selected is not None
        assert selected.value == "Hoog-risico AI-systeem"
        assert filters[0].compare(
            models.AlgoritmeVersion.publication_category == "Hoog-risico AI-systeem"
        )


class TestCategoryFilter:
    def test_returns_none_when_absent(self):
        assert _category_filter(None) is None

    def test_builds_ilike_query_filter(self):
        selected, filters = _unwrap(_category_filter("zorg"))
        assert selected is not None
        assert selected.value == "zorg"
        assert filters[0].compare(models.AlgoritmeVersion.category.ilike("%zorg%", escape="\\"))


class TestOpenSourceFilter:
    def test_returns_none_when_none(self):
        assert _open_source_filter(None) is None

    def test_true(self):
        selected, filters = _unwrap(_open_source_filter(True))
        assert selected == schemas.SelectedFilters(key="open_source", value="true")
        assert len(filters) == 1

    def test_false_is_not_treated_as_absent(self):
        # `open_source is None` is the guard, not falsiness -- False must still apply.
        selected, filters = _unwrap(_open_source_filter(False))
        assert selected == schemas.SelectedFilters(key="open_source", value="false")
        assert len(filters) == 1


class TestSearchtextFilter:
    def test_returns_none_when_absent(self):
        assert _searchtext_filter("", "", Language.NLD) is None

    def test_uses_the_original_searchtext_for_the_chip(self):
        # searchtext (the "of"->"or"-adjusted, query-ready value) can differ from
        # algoritme_query.searchtext (what the user actually typed and should see back).
        selected, filters = _unwrap(
            _searchtext_filter(
                "kunstmatige or intelligentie", "kunstmatige of intelligentie", Language.NLD
            )
        )
        assert selected == schemas.SelectedFilters(
            key="searchtext", value="kunstmatige of intelligentie"
        )
        assert len(filters) == 1


class TestOrganisationtypeFilter:
    def test_returns_none_when_absent(self):
        assert _organisationtype_filter(None, Language.NLD) is None

    def test_overig_branch(self):
        selected, filters = _unwrap(_organisationtype_filter(OrgType.overig, Language.NLD))
        assert selected is not None
        assert selected.key == "organisationtype"
        assert len(filters) == 1

    def test_nationaal_overig_branch(self):
        selected, filters = _unwrap(
            _organisationtype_filter(OrgType.nationaal_overig, Language.NLD)
        )
        assert selected is not None
        assert selected.key == "organisationtype"
        assert len(filters) == 1

    def test_default_branch(self):
        selected, filters = _unwrap(_organisationtype_filter(OrgType.gemeente, Language.NLD))
        assert selected is not None
        assert selected.key == "organisationtype"
        assert len(filters) == 1


class TestOrganisationFilter:
    def test_returns_none_when_absent(self):
        assert _organisation_filter(None, False, _FakeOrgRepo(), Language.NLD) is None

    def test_falls_back_to_the_org_id_when_name_lookup_returns_none(self):
        selected, _filters = _unwrap(
            _organisation_filter("org-a", False, _FakeOrgRepo(name=None), Language.NLD)
        )
        assert selected is not None
        assert selected.value == "org-a"

    def test_includes_children_widens_to_descendant_ids(self):
        repo = _FakeOrgRepo(name="Org A", descendants=["org-a", "org-b"])
        selected, filters = _unwrap(_organisation_filter("org-a", True, repo, Language.NLD))
        assert selected is not None
        assert selected.value == "Org A"
        assert filters[0].compare(models.Organisation.org_id.in_(["org-a", "org-b"]))

    def test_excludes_children_matches_exact_org_id(self):
        repo = _FakeOrgRepo(name="Org A")
        _selected, filters = _unwrap(_organisation_filter("org-a", False, repo, Language.NLD))
        assert filters[0].compare(models.Organisation.org_id == "org-a")


class TestMinistryFilter:
    def test_returns_none_when_absent(self):
        assert _ministry_filter(None, Language.NLD, _FakeOrgRepo()) is None

    def test_nld_uses_the_raw_value_directly(self):
        # NLD keeps the raw Dutch value even though a translation lookup exists,
        # matching the dashboard rows.
        repo = _FakeOrgRepo(ministry_name="Should not be used")
        selected, _filters = _unwrap(_ministry_filter("Justitie en Veiligheid", Language.NLD, repo))
        assert selected is not None
        assert selected.value == "Justitie en Veiligheid"

    def test_non_nld_translates_via_the_repo(self):
        # `Language` only has an `NLD` member today (other locales aren't wired up
        # backend-side yet); a non-Language.NLD sentinel exercises the forward-looking
        # translation branch without needing a real second enum member.
        not_nld = cast(Language, "not-nld")
        repo = _FakeOrgRepo(ministry_name="Justice and Security")
        selected, _filters = _unwrap(_ministry_filter("Justitie en Veiligheid", not_nld, repo))
        assert selected is not None
        assert selected.value == "Justice and Security"

    def test_non_nld_falls_back_to_the_raw_value_when_translation_is_missing(self):
        not_nld = cast(Language, "not-nld")
        repo = _FakeOrgRepo(ministry_name=None)
        selected, _filters = _unwrap(_ministry_filter("Justitie en Veiligheid", not_nld, repo))
        assert selected is not None
        assert selected.value == "Justitie en Veiligheid"


class TestMinistryNationalOrgtypeFilter:
    def test_none_when_no_ministry(self):
        assert _ministry_national_orgtype_filter(None, None) is None

    def test_none_when_organisationtype_already_set(self):
        # organisationtype already narrows the org-type facet; this filter would
        # conflict with it, so it only applies when organisationtype is absent.
        assert _ministry_national_orgtype_filter("Justitie en Veiligheid", OrgType.gemeente) is None

    def test_applies_when_ministry_set_and_organisationtype_absent(self):
        selected, filters = _unwrap(
            _ministry_national_orgtype_filter("Justitie en Veiligheid", None)
        )
        assert selected is None
        assert len(filters) == 1


class TestRelatieMinisterieFilter:
    def test_returns_none_when_absent(self):
        assert _relatie_ministerie_filter(None, Language.NLD, _FakeOrgRepo()) is None

    def test_falls_back_to_the_raw_value(self):
        selected, _filters = _unwrap(
            _relatie_ministerie_filter(
                "Justitie en Veiligheid", Language.NLD, _FakeOrgRepo(ministry_name=None)
            )
        )
        assert selected is not None
        assert selected.value == "Justitie en Veiligheid"


class TestBuildOptionalFilters:
    def test_the_searchtext_filter_is_always_last_when_present(self):
        # `perform_smart_search` relies on this: on a no-results retry it replaces
        # `query_filters[-1]` with a similarity-search clause ("Last entry is the
        # search filter!!"), so searchtext must stay last whenever it's present.
        query = schemas.algoritme_version.AlgoritmeQuery(
            limit=10,
            searchtext="zorg",
            status="In gebruik",
            provider="ACME",
            category="zorg",
        )
        results = _build_optional_filters(
            query,
            "zorg",
            Language.NLD,
            db=cast(Session, object()),  # none of these filters touch db, so a stand-in is enough
            org_repo=_FakeOrgRepo(),
        )
        non_none = [r for r in results if r is not None]
        assert non_none[-1][0] == schemas.SelectedFilters(key="searchtext", value="zorg")

    def test_absent_filters_are_all_none(self):
        query = schemas.algoritme_version.AlgoritmeQuery(limit=10, searchtext="")
        results = _build_optional_filters(
            query,
            "",
            Language.NLD,
            db=cast(Session, object()),  # none of these filters touch db, so a stand-in is enough
            org_repo=_FakeOrgRepo(),
        )
        assert all(r is None for r in results)
