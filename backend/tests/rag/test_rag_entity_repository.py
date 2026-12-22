import pytest

from app.crud.rag_entity import RagEntityRepository
from app.middleware.middleware import get_db

_DIM = 1536


def _vec(seed: float) -> list[float]:
    return [seed] + [0.0] * (_DIM - 1)


@pytest.mark.integration
class TestRagEntityRepository:
    @classmethod
    def setup_class(cls) -> None:
        cls.session = next(get_db())
        cls.repo = RagEntityRepository(cls.session)
        cls.repo.replace(
            "publication",
            "TEST-L1",
            title="Test Parkeercontrole",
            path="/nl/algoritme/TEST-L1",
            card="Algoritme «Test Parkeercontrole» van Testgemeente.",
            embedding=_vec(1.0),
            organisation_code="test-gm",
            organisation_name="Testgemeente",
            status="In gebruik",
        )
        cls.repo.replace(
            "publication",
            "TEST-L2",
            title="Test Afvalroute",
            path="/nl/algoritme/TEST-L2",
            card="Algoritme «Test Afvalroute» van Andere Gemeente.",
            embedding=_vec(-1.0),
            organisation_code="test-other",
        )
        cls.session.commit()

    @classmethod
    def teardown_class(cls) -> None:
        cls.repo.delete("publication", "TEST-L1")
        cls.repo.delete("publication", "TEST-L2")
        cls.session.commit()
        cls.session.close()

    def test_replace_is_idempotent(self):
        self.repo.replace(
            "publication",
            "TEST-L1",
            title="Test Parkeercontrole",
            path="/nl/algoritme/TEST-L1",
            card="kaart",
            embedding=_vec(1.0),
            organisation_code="test-gm",
        )
        self.session.commit()
        hit = self.repo.get("publication", "TEST-L1")
        assert hit is not None
        assert hit.card == "kaart"

    def test_search_fuses_title_words_and_vector(self):
        hits = self.repo.search(_vec(1.0), "Parkeercontrole", entity_type="publication", limit=5)
        assert hits[0].entity_id == "TEST-L1"

    def test_search_can_be_scoped_to_an_organisation(self):
        hits = self.repo.search(_vec(1.0), "test", organisation_code="test-other", limit=5)
        assert [h.entity_id for h in hits] == ["TEST-L2"]

    def test_publications_of_lists_only_that_organisation(self):
        assert [h.entity_id for h in self.repo.publications_of("test-gm")] == ["TEST-L1"]
