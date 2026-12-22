"""`get_governmental_organisations` (Cognitive Complexity 17, SonarQube
`python:S3776`) is only exercised by `test_public_dashboard_router.py`, which
monkeypatches the whole function away and never runs its real logic. Refactored
the CSV-loading, joined-marking, published-count-marking and show_page-applying
steps into standalone helpers, and combined the three near-identical
veiligheidsregio/omgevingsdienst/ggdregio filter blocks into `_REGIONAL_ORG_TYPES`.
Tested directly here, both per-helper and through the full function using the
real (small) Provincies.csv fixture.
"""

from types import SimpleNamespace

from app.controllers import governmental_organisations as gov
from app.schemas.misc import OrgType
from app.schemas.organization import OrganisationGovernmental


class _FakeDb:
    def commit(self):
        pass  # satisfies OrganisationRepository's __del__, which unconditionally calls commit()


def _org(org_id: str, **kwargs) -> OrganisationGovernmental:
    return OrganisationGovernmental(
        name=org_id, identifier=org_id, code=org_id, org_id=org_id, **kwargs
    )


class TestMarkJoinedOrganisations:
    def test_marks_only_organisations_present_in_both_sets(self):
        orgs = {"pv21": _org("pv21"), "pv22": _org("pv22")}
        gov._mark_joined_organisations(
            orgs,
            {"pv21", "pv22"},
            [SimpleNamespace(org_id="pv21"), SimpleNamespace(org_id="unknown")],
        )

        assert orgs["pv21"].joined is True
        assert orgs["pv22"].joined is False


class TestAddPublishedCounts:
    def test_increments_only_for_known_org_ids(self):
        orgs = {"pv21": _org("pv21")}
        gov._add_published_counts(
            orgs,
            {"pv21"},
            [
                SimpleNamespace(org_id="pv21"),
                SimpleNamespace(org_id="pv21"),
                SimpleNamespace(org_id="other"),
            ],
        )

        assert orgs["pv21"].number_of_algorithmdescriptions == 2


class TestApplyShowPage:
    def test_applies_show_page_directly_for_a_non_regional_type(self):
        orgs = {"pv21": _org("pv21")}
        db_orgs = [SimpleNamespace(org_id="pv21", show_page=True)]

        gov._apply_show_page(orgs, {"pv21"}, db_orgs, OrgType.provincie)

        assert orgs["pv21"].show_page is True

    def test_filters_regional_types_down_to_the_csv_org_ids_first(self):
        orgs = {"vr21": _org("vr21")}
        # The DB returns every regionaal_samenwerkingsorgaan, including ones
        # that aren't safety regions at all -- those must be filtered out
        # instead of raising a KeyError.
        db_orgs = [
            SimpleNamespace(org_id="vr21", show_page=True),
            SimpleNamespace(org_id="not-a-safety-region", show_page=True),
        ]

        gov._apply_show_page(orgs, {"vr21"}, db_orgs, OrgType.veiligheidsregio)

        assert orgs["vr21"].show_page is True

    def test_gemeente_logs_and_skips_unknown_org_ids_instead_of_raising(self):
        orgs = {"gm001": _org("gm001")}
        db_orgs = [SimpleNamespace(org_id="unknown-gemeente", show_page=True)]

        gov._apply_show_page(orgs, {"gm001"}, db_orgs, OrgType.gemeente)

        assert orgs["gm001"].show_page is False


class TestGetGovernmentalOrganisations:
    def test_builds_full_summaries_from_the_real_provincies_csv(self, monkeypatch):
        monkeypatch.setattr(
            gov, "get_all_organisations_joined_date", lambda db: [SimpleNamespace(org_id="pv21")]
        )
        monkeypatch.setattr(
            gov.AlgoritmeVersionRepository,
            "get_all_published_first_version",
            lambda self: [SimpleNamespace(org_id="pv21"), SimpleNamespace(org_id="pv21")],
        )
        monkeypatch.setattr(
            gov.OrganisationRepository,
            "get_by_type",
            lambda self, org_type: [SimpleNamespace(org_id="pv21", show_page=True)],
        )

        result = gov.get_governmental_organisations(_FakeDb(), OrgType.provincie)  # ty:ignore[invalid-argument-type]

        assert len(result) == 12
        pv21 = next(o for o in result if o.org_id == "pv21")
        assert pv21.joined is True
        assert pv21.number_of_algorithmdescriptions == 2
        assert pv21.show_page is True
        pv22 = next(o for o in result if o.org_id == "pv22")
        assert pv22.joined is False
        assert pv22.number_of_algorithmdescriptions == 0
        assert pv22.show_page is False

    def test_regional_org_type_queries_the_db_under_the_shared_regionaal_type(self, monkeypatch):
        monkeypatch.setattr(gov, "get_all_organisations_joined_date", lambda db: [])
        monkeypatch.setattr(
            gov.AlgoritmeVersionRepository, "get_all_published_first_version", lambda self: []
        )
        queried_with = []

        def fake_get_by_type(self, org_type):
            queried_with.append(org_type)
            return []

        monkeypatch.setattr(gov.OrganisationRepository, "get_by_type", fake_get_by_type)

        gov.get_governmental_organisations(_FakeDb(), OrgType.veiligheidsregio)  # ty:ignore[invalid-argument-type]

        assert queried_with == [OrgType.regionaal_samenwerkingsorgaan]
