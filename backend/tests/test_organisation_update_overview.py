"""`OrganisationRepository.update_overview` (Cognitive Complexity 21, SonarQube
`python:S3776`) had no test coverage. Extracted the per-row key-matching logic into
`_matching_cluster_key`; both are pure Python (no DB), so unit-tested directly here.
"""

from types import SimpleNamespace

from app.crud.organisation import OrganisationRepository
from app.schemas.misc import OrganisationCluster


class _FakeDb:
    def commit(self):
        pass  # satisfies the repository's __del__, which unconditionally calls commit()


def _repo() -> OrganisationRepository:
    return OrganisationRepository(_FakeDb())  # ty:ignore[invalid-argument-type]


def _row(*, relation_with_ministry=None, official_name_without_type=None, part_of=None, count=1):
    return SimpleNamespace(
        relation_with_ministry=relation_with_ministry,
        official_name_without_type=official_name_without_type,
        part_of=part_of,
        count=count,
    )


def _dict_nat_org(*names: str) -> dict:
    return {
        OrganisationCluster.Name: set(names),
        OrganisationCluster.KD: 0,
        OrganisationCluster.Total: 0,
    }


class TestMatchingClusterKey:
    def test_matches_on_relation_with_ministry_when_not_kd(self):
        row = _row(relation_with_ministry="Justitie en Veiligheid")
        dict_nat_org = _dict_nat_org("Justitie en Veiligheid")

        assert (
            OrganisationRepository._matching_cluster_key(row, dict_nat_org, kd=False)
            == "Justitie en Veiligheid"
        )

    def test_matches_on_official_name_without_type_when_kd(self):
        row = _row(
            relation_with_ministry="should be ignored",
            official_name_without_type="Economische Zaken",
        )
        dict_nat_org = _dict_nat_org("Economische Zaken")

        assert (
            OrganisationRepository._matching_cluster_key(row, dict_nat_org, kd=True)
            == "Economische Zaken"
        )

    def test_falls_back_to_part_of_when_the_ministry_key_does_not_match(self):
        row = _row(relation_with_ministry="Unknown Ministry", part_of="Justitie en Veiligheid")
        dict_nat_org = _dict_nat_org("Justitie en Veiligheid")

        assert (
            OrganisationRepository._matching_cluster_key(row, dict_nat_org, kd=False)
            == "Justitie en Veiligheid"
        )

    def test_returns_none_when_neither_matches(self):
        row = _row(relation_with_ministry="Unknown", part_of="Also unknown")
        dict_nat_org = _dict_nat_org("Justitie en Veiligheid")

        assert OrganisationRepository._matching_cluster_key(row, dict_nat_org, kd=False) is None

    def test_returns_none_when_both_are_none(self):
        row = _row()
        dict_nat_org = _dict_nat_org("Justitie en Veiligheid")

        assert OrganisationRepository._matching_cluster_key(row, dict_nat_org, kd=False) is None


class TestUpdateOverview:
    def test_accumulates_counts_into_the_matching_cluster_and_total(self):
        repo = _repo()
        dict_nat_org = _dict_nat_org("Justitie en Veiligheid")
        results = [
            _row(relation_with_ministry="Justitie en Veiligheid", count=3),
            _row(relation_with_ministry="Unknown", count=99),
        ]

        repo.update_overview([dict_nat_org], results, OrganisationCluster.KD)

        assert dict_nat_org[OrganisationCluster.KD] == 3
        assert dict_nat_org[OrganisationCluster.Total] == 3

    def test_applies_to_every_org_in_the_overview_list(self):
        repo = _repo()
        org_a = _dict_nat_org("A")
        org_b = _dict_nat_org("B")
        results = [
            _row(relation_with_ministry="A", count=1),
            _row(relation_with_ministry="B", count=2),
        ]

        repo.update_overview([org_a, org_b], results, OrganisationCluster.KD)

        assert org_a[OrganisationCluster.KD] == 1
        assert org_b[OrganisationCluster.KD] == 2
