"""
Tests for the shared grouped-map controller (app.controllers.grouped_map),
used by both the tax-collaboration and jeugdzorgregio dashboard maps.

All tests use small fixture CSVs and mock out the Keycloak / DB enrichment.
"""

import pathlib
import types

import pytest

from app.schemas.organization import OrganisationGovernmental

# Representative fixtures (a `name;org_id;gemeente_identifier` CSV is generic).
FIXTURE_CSV = str(pathlib.Path(__file__).parent / "files" / "belastingsamenwerkingen_fixture.csv")
# Fixture with two groups that have NO register org_id (empty column).
EMPTY_ORGID_FIXTURE = str(
    pathlib.Path(__file__).parent / "files" / "belastingsamenwerkingen_empty_orgid_fixture.csv"
)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _make_joined_date(org_id: str):
    from datetime import datetime

    from app.schemas.organization import OrganisationJoinedDate

    return OrganisationJoinedDate(org_id=org_id, create_dt=datetime(2023, 1, 1))


def _make_published(org_id: str):
    return types.SimpleNamespace(org_id=org_id)


def _make_db_org(org_id: str, *, show_page: bool = True):
    from app.middleware.authorisation.config._base import Flow
    from app.schemas.organization import OrganisationDB

    return OrganisationDB(
        id=1,
        code=org_id,
        org_id=org_id,
        roo_type=None,
        show_page=show_page,
        flow=Flow.SELF_PUBLISH_TWO,
    )


def _stub_enrichment(mocker, *, joined=None, published=None, db_orgs=None, roo_known=None):
    mocker.patch(
        "app.controllers.grouped_map.get_all_organisations_joined_date",
        return_value=joined or [],
    )
    mocker.patch(
        "app.controllers.grouped_map.AlgoritmeVersionRepository.get_all_published_first_version",
        return_value=published or [],
    )
    mocker.patch(
        "app.controllers.grouped_map.OrganisationRepository.get_by_type",
        return_value=db_orgs or [],
    )
    mocker.patch(
        "app.controllers.grouped_map.OrganisationRepository.get_roo_known_org_ids",
        return_value=set(roo_known or []),
    )


# ---------------------------------------------------------------------------
# Controller tests
# ---------------------------------------------------------------------------


@pytest.mark.critical
def test_returns_one_row_per_gemeente(mocker):
    """Fixture has 2 groups with 3+2 = 5 member gemeenten -> 5 rows."""
    import app.controllers.grouped_map as ctrl

    _stub_enrichment(mocker)
    result = ctrl.get_grouped_map(mocker.MagicMock(), FIXTURE_CSV)

    assert len(result) == 5
    assert all(isinstance(r, OrganisationGovernmental) for r in result)


@pytest.mark.critical
def test_identifiers_are_gemeente_statcodes(mocker):
    """Each row's identifier must be a GM#### statcode, not the org_id."""
    import app.controllers.grouped_map as ctrl

    _stub_enrichment(mocker)
    result = ctrl.get_grouped_map(mocker.MagicMock(), FIXTURE_CSV)

    identifiers = {r.identifier for r in result}
    assert identifiers == {"GM0363", "GM0392", "GM0400", "GM0917", "GM0928"}
    for row in result:
        assert row.identifier.startswith("GM")


@pytest.mark.critical
def test_members_share_group_attributes(mocker):
    """
    All member rows of one group share name / code / org_id and the
    group-level count/joined/show_page. Fixture:
      - Cocensus (so0753): 3 gemeenten — give it 1 published algo, show_page
      - BsGW (so0680): 2 gemeenten — no publications, but joined
    """
    import app.controllers.grouped_map as ctrl

    _stub_enrichment(
        mocker,
        joined=[_make_joined_date("so0680")],
        published=[_make_published("so0753")],
        db_orgs=[_make_db_org("so0753", show_page=True), _make_db_org("so0680", show_page=False)],
    )
    result = ctrl.get_grouped_map(mocker.MagicMock(), FIXTURE_CSV)

    cocensus_rows = [r for r in result if r.org_id == "so0753"]
    bsgw_rows = [r for r in result if r.org_id == "so0680"]

    assert len(cocensus_rows) == 3
    assert len(bsgw_rows) == 2

    for row in cocensus_rows:
        assert row.name == "Cocensus"
        assert row.number_of_algorithmdescriptions == 1
        assert row.joined is False
        assert row.show_page is True

    for row in bsgw_rows:
        assert row.name == "BsGW"
        assert row.number_of_algorithmdescriptions == 0
        assert row.joined is True
        assert row.show_page is False

    assert len({r.code for r in cocensus_rows}) == 1
    assert len({r.code for r in bsgw_rows}) == 1


@pytest.mark.critical
def test_codes_differ_between_groups(mocker):
    """Different groups must have different codes (the hover group key)."""
    import app.controllers.grouped_map as ctrl

    _stub_enrichment(mocker)
    result = ctrl.get_grouped_map(mocker.MagicMock(), FIXTURE_CSV)

    codes_by_group: dict[str, set[str]] = {}
    for row in result:
        codes_by_group.setdefault(row.org_id, set()).add(row.code)

    for org_id, codes in codes_by_group.items():
        assert len(codes) == 1, f"{org_id} has multiple codes: {codes}"
    all_codes = [next(iter(v)) for v in codes_by_group.values()]
    assert len(all_codes) == len(set(all_codes)), "Two groups share the same code"


@pytest.mark.critical
def test_org_id_less_groups_stay_separate(mocker):
    """
    Regression: groups without a register org_id (empty org_id column) must stay
    DISTINCT, keyed by group name. Keying by org_id would collapse them all into
    one (empty-string key).
    """
    import app.controllers.grouped_map as ctrl

    _stub_enrichment(mocker)
    result = ctrl.get_grouped_map(mocker.MagicMock(), EMPTY_ORGID_FIXTURE)

    baarn = [r for r in result if r.name == "Samenwerking Baarn Eemnes"]
    munitax = [r for r in result if r.name == "Munitax"]

    assert len(baarn) == 2
    assert len(munitax) == 1
    assert baarn[0].code != munitax[0].code, "org-less groups collapsed into one"

    for row in baarn + munitax:
        assert row.org_id == ""
        assert row.joined is False
        assert row.number_of_algorithmdescriptions == 0
        assert row.identifier.startswith("GM")


@pytest.mark.critical
def test_known_in_roo_reflects_roo_sourced_org_ids(mocker):
    """
    ROO is the golden standard: a group is known_in_roo only if its org_id is in
    the ROO-known set (last_updated_dt_tooi set in the DB). Fixture groups:
    Cocensus (so0753) is ROO-known, BsGW (so0680) is not.
    """
    import app.controllers.grouped_map as ctrl

    _stub_enrichment(mocker, roo_known=["so0753"])
    result = ctrl.get_grouped_map(mocker.MagicMock(), FIXTURE_CSV)

    cocensus_rows = [r for r in result if r.org_id == "so0753"]
    bsgw_rows = [r for r in result if r.org_id == "so0680"]

    assert cocensus_rows and all(r.known_in_roo is True for r in cocensus_rows)
    assert bsgw_rows and all(r.known_in_roo is False for r in bsgw_rows)


@pytest.mark.critical
def test_known_in_roo_false_for_org_id_less_groups(mocker):
    """Groups without a register org_id can never be known in ROO, even when the
    ROO-known set is non-empty (the org_id-less groups stay greyed)."""
    import app.controllers.grouped_map as ctrl

    _stub_enrichment(mocker, roo_known=["so0753"])
    result = ctrl.get_grouped_map(mocker.MagicMock(), EMPTY_ORGID_FIXTURE)

    org_id_less = [r for r in result if r.org_id == ""]
    assert org_id_less and all(r.known_in_roo is False for r in org_id_less)
    # The ROO-known group in the same fixture stays interactive.
    assert all(r.known_in_roo is True for r in result if r.org_id == "so0753")


@pytest.mark.critical
def test_wrappers_use_their_own_csv(mocker):
    """The tax and jeugdzorg wrappers delegate to get_grouped_map with their CSV."""
    import app.controllers.jeugdzorgregios as jeugd
    import app.controllers.tax_collaborations as tax

    tax_spy = mocker.patch("app.controllers.tax_collaborations.get_grouped_map", return_value=[])
    jeugd_spy = mocker.patch("app.controllers.jeugdzorgregios.get_grouped_map", return_value=[])

    db = mocker.MagicMock()
    tax.get_tax_collaborations(db)
    jeugd.get_jeugdzorgregios(db)

    tax_spy.assert_called_once_with(db, tax.CSV_PATH)
    jeugd_spy.assert_called_once_with(db, jeugd.CSV_PATH)
    assert tax.CSV_PATH.endswith("Belastingsamenwerkingen.csv")
    assert jeugd.CSV_PATH.endswith("Jeugdzorgregios.csv")
