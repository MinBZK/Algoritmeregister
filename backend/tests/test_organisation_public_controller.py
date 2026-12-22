import datetime

import pytest
from fastapi import HTTPException
from sqlalchemy import true

from app import schemas
from app.controllers.organisation import public
from app.schemas.misc import Language, OrgType
from app.services.keycloak.schemas import KeycloakUserFromRepo


class _FakeDb:
    def commit(self):
        pass  # satisfies the repositories' __del__, which unconditionally calls commit()

    def execute(self, statement):
        pass  # the search's statement timeout


def _org_overview(
    *, org_id: str, roo_type: str | None, count: int = 1, name: str | None = None
) -> schemas.OrganisationOverview:
    return schemas.OrganisationOverview(
        code=org_id, count=count, name=name, show_page=True, roo_type=roo_type, org_id=org_id
    )


class TestBuildOrgFilterDataByLang:
    def test_groups_and_counts_by_orgtype(self):
        # `roo_type=None` maps to `OrgType.overig` (get_orgtype_from_roo_type's documented default).
        organisations = [
            _org_overview(org_id="a", roo_type=None),
            _org_overview(org_id="b", roo_type=None),
        ]
        result = public.build_org_filter_data_by_lang(organisations, Language.NLD)

        assert len(result) == 1
        assert result[0].count == 2
        assert result[0].key == OrgType.overig

    def test_sorts_by_count_descending_then_label(self):
        organisations = [_org_overview(org_id="a", roo_type=None)]
        result = public.build_org_filter_data_by_lang(organisations, Language.NLD)
        assert result == sorted(result, key=lambda x: (-x.count, x.label))


class TestPrepSearchForQuery:
    def test_replaces_dutch_of_with_or(self):
        assert public.prep_search_for_query("aap of noot") == "aap or noot"

    def test_leaves_text_without_of_unchanged(self):
        assert public.prep_search_for_query("aap noot mies") == "aap noot mies"


class TestGetOrgsCount:
    def test_returns_the_number_of_organisations(self, monkeypatch):
        monkeypatch.setattr(
            public.OrganisationRepository,
            "get_overview_by_type_by_lang",
            lambda self, type, lang, filter_clause, include_children: [1, 2, 3],
        )

        assert public.get_orgs_count(_FakeDb(), Language.NLD) == 3  # ty:ignore[invalid-argument-type]


class TestGetOrgIdByOrgCode:
    def test_returns_the_org_id_for_a_known_code(self, monkeypatch):
        monkeypatch.setattr(
            public.OrganisationRepository,
            "get_by_code",
            lambda self, code: schemas.OrganisationDB(
                id=1, code=code, org_id="test-org-id", show_page=True, flow="ictu_last"
            ),
        )

        result = public.get_org_id_by_org_code(_FakeDb(), "test-code")  # ty:ignore[invalid-argument-type]
        assert result.org_id == "test-org-id"

    def test_raises_404_for_an_unknown_code(self, monkeypatch):
        monkeypatch.setattr(public.OrganisationRepository, "get_by_code", lambda self, code: None)

        with pytest.raises(HTTPException) as exc_info:
            public.get_org_id_by_org_code(_FakeDb(), "does-not-exist")  # ty:ignore[invalid-argument-type]
        assert exc_info.value.status_code == 404


class TestGetOrgRelationBasedOnOrgId:
    def test_delegates_to_the_repository(self, monkeypatch):
        sentinel = schemas.OrganisationRelationResponse(
            org_id="a", hierarchy_path="a", hierarchy=[]
        )
        monkeypatch.setattr(
            public.OrganisationRepository,
            "get_org_relation_based_on_org_id",
            lambda self, org_id: sentinel,
        )

        result = public.get_org_relation_based_on_org_id(_FakeDb(), "a")  # ty:ignore[invalid-argument-type]
        assert result is sentinel


class TestGetOrgChildRelationBasedOnOrgId:
    def test_delegates_to_the_repository(self, monkeypatch):
        sentinel = schemas.OrganisationChildRelationResponse(
            org_id="a", name="A", count=0, children=[]
        )
        monkeypatch.setattr(
            public.OrganisationRepository,
            "get_org_child_relation_based_on_org_id",
            lambda self, org_id, lang: sentinel,
        )

        result = public.get_org_child_relation_based_on_org_id(_FakeDb(), Language.NLD, "a")  # ty:ignore[invalid-argument-type]
        assert result is sentinel


class TestGetAllOrganisationsJoinedDate:
    def test_takes_the_oldest_account_per_organisation(self, monkeypatch):
        early = datetime.datetime(2020, 1, 1, tzinfo=datetime.UTC)
        late = datetime.datetime(2023, 1, 1, tzinfo=datetime.UTC)
        users = [
            KeycloakUserFromRepo(
                groups=["org-a"],
                roles=[],
                first_name="",
                last_name="",
                username="u1",
                id="1",
                created_at=late,
            ),
            KeycloakUserFromRepo(
                groups=["org-a"],
                roles=[],
                first_name="",
                last_name="",
                username="u2",
                id="2",
                created_at=early,
            ),
        ]
        monkeypatch.setattr(public.KeycloakRepository, "get_all", lambda self: users)
        monkeypatch.setattr(
            public.OrganisationRepository, "get_org_code_to_org_id_mapping", lambda self: {}
        )

        result = public.get_all_organisations_joined_date(_FakeDb())  # ty:ignore[invalid-argument-type]

        assert len(result) == 1
        assert result[0].org_id == "org-a"
        assert result[0].create_dt == early

    def test_normalises_a_group_code_to_its_org_id(self, monkeypatch):
        created_at = datetime.datetime(2022, 1, 1, tzinfo=datetime.UTC)
        users = [
            KeycloakUserFromRepo(
                groups=["legacy-code"],
                roles=[],
                first_name="",
                last_name="",
                username="u1",
                id="1",
                created_at=created_at,
            ),
        ]
        monkeypatch.setattr(public.KeycloakRepository, "get_all", lambda self: users)
        monkeypatch.setattr(
            public.OrganisationRepository,
            "get_org_code_to_org_id_mapping",
            lambda self: {"legacy-code": "resolved-org-id"},
        )

        result = public.get_all_organisations_joined_date(_FakeDb())  # ty:ignore[invalid-argument-type]

        assert result[0].org_id == "resolved-org-id"


class TestBuildPublishingOrganisationsPermonth:
    def test_joins_publish_dates_and_publishing_org_ids(self, monkeypatch):
        create_dt = datetime.datetime(2024, 1, 15, tzinfo=datetime.UTC)
        monkeypatch.setattr(
            public.AlgoritmeVersionRepository,
            "get_organisations_first_publish_date",
            lambda self: [
                schemas.AlgoritmeVersionEarliestPublish(
                    organization="org-a",
                    org_id="org-a",
                    code="org-a",
                    create_dt=create_dt,
                    algoritme_id=1,
                )
            ],
        )
        monkeypatch.setattr(
            public.OrganisationRepository,
            "get_publishing_org_ids",
            lambda self, lang: ["org-a"],
        )

        result = public.build_publishing_organisations_permonth(_FakeDb())  # ty:ignore[invalid-argument-type]

        # `create_dict` turns this into a cumulative monthly series from the earliest
        # publish date up to the current month, so there's one entry per month --
        # never more than one org published here, so every entry's count stays 1.
        assert result[0].date == "1-2024"
        assert all(entry.count == 1 for entry in result)


class TestGetOrgsByQuery:
    def test_filters_paginates_and_sorts_by_count(self, monkeypatch):
        data = [
            _org_overview(org_id="low", roo_type=None, count=1),
            _org_overview(org_id="high", roo_type=None, count=5),
        ]
        monkeypatch.setattr(
            public.OrganisationRepository,
            "get_overview_by_type_by_lang",
            lambda self, org_type, lang, filter_clause, include_children: data,
        )

        result = public.get_orgs_by_query(
            _FakeDb(),  # ty:ignore[invalid-argument-type]
            schemas.OrganisationQuery(limit=10),
            Language.NLD,
        )

        assert result.total_count == 2
        assert [r.org_id for r in result.results] == ["high", "low"]
        assert result.selected_filters == []

    def test_records_the_selected_organisationtype_filter(self, monkeypatch):
        monkeypatch.setattr(
            public.OrganisationRepository,
            "get_overview_by_type_by_lang",
            lambda self, org_type, lang, filter_clause, include_children: [],
        )

        result = public.get_orgs_by_query(
            _FakeDb(),  # ty:ignore[invalid-argument-type]
            schemas.OrganisationQuery(limit=10, organisationtype=OrgType.gemeente),
            Language.NLD,
        )

        assert result.selected_filters == [
            schemas.SelectedFilters(
                key="organisationtype",
                value=public.org_type_mapping[Language.NLD][OrgType.gemeente],
            )
        ]

    def test_falls_back_to_similarity_search_when_the_basic_search_finds_nothing(self, monkeypatch):
        calls = []

        def fake_overview(self, org_type, lang, filter_clause, include_children):
            calls.append(filter_clause)
            return [] if len(calls) == 1 else [_org_overview(org_id="found", roo_type=None)]

        monkeypatch.setattr(
            public.OrganisationRepository, "get_overview_by_type_by_lang", fake_overview
        )
        monkeypatch.setattr(
            public,
            "get_similarity_search_clause",
            lambda db, searchtext, language: true(),
        )

        result = public.get_orgs_by_query(
            _FakeDb(),  # ty:ignore[invalid-argument-type]
            schemas.OrganisationQuery(limit=10, searchtext="zorg"),
            Language.NLD,
        )

        assert len(calls) == 2
        assert result.total_count == 1
