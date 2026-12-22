import datetime
from types import SimpleNamespace

import pytest
from fastapi import HTTPException
from sqlalchemy import delete, select

from app import models
from app.domain.enums import Language
from app.middleware.authorisation.schemas import State
from app.middleware.middleware import get_db
from app.services.rag import entities
from app.services.rag.fusion import EntityHit


def _hit(entity_id, title, distance):
    return EntityHit(
        "publication", entity_id, title, f"/nl/algoritme/{entity_id}", "kaart", distance=distance
    )


def _repo(hits):
    return lambda session: SimpleNamespace(search=lambda *a, **k: hits, get=lambda t, i: None)


@pytest.mark.critical
def test_exact_title_match_resolves_even_at_a_poor_distance(monkeypatch):
    monkeypatch.setattr(
        entities,
        "RagEntityRepository",
        _repo([_hit("L2", "Ander", 0.20), _hit("L1", "Parkeercontrole", 0.60)]),
    )
    result = entities.resolve(None, "parkeercontrole", [0.0])
    assert result.status == "resolved" and result.hit.entity_id == "L1"  # ty:ignore[unresolved-attribute]


@pytest.mark.critical
def test_close_distance_resolves(monkeypatch):
    monkeypatch.setattr(
        entities,
        "RagEntityRepository",
        _repo([_hit("L1", "Parkeerscan", 0.20), _hit("L2", "Afval", 0.40)]),
    )
    assert entities.resolve(None, "parkeer", [0.0]).hit.entity_id == "L1"  # ty:ignore[unresolved-attribute]


@pytest.mark.critical
def test_two_close_candidates_are_ambiguous(monkeypatch):
    monkeypatch.setattr(
        entities,
        "RagEntityRepository",
        _repo([_hit("L1", "Fraude A", 0.20), _hit("L2", "Fraude B", 0.22), _hit("L3", "X", 0.50)]),
    )
    result = entities.resolve(None, "het fraude-algoritme", [0.0])
    assert result.status == "ambiguous"
    assert [c.entity_id for c in result.candidates] == ["L1", "L2"]


@pytest.mark.critical
def test_nothing_acceptable_is_none(monkeypatch):
    monkeypatch.setattr(entities, "RagEntityRepository", _repo([_hit("L1", "X", 0.80)]))
    assert entities.resolve(None, "onbekend", [0.0]).status == "none"


@pytest.mark.critical
def test_similar_publications_maps_the_existing_endpoint_and_swallows_404(monkeypatch):
    response = SimpleNamespace(results=[SimpleNamespace(lars="L2"), SimpleNamespace(lars="L3")])
    monkeypatch.setattr(entities, "search_similar", lambda *a, **k: response)
    found = {"L2": _hit("L2", "B", None)}
    monkeypatch.setattr(
        entities, "RagEntityRepository", lambda s: SimpleNamespace(get=lambda t, i: found.get(i))
    )
    assert [h.entity_id for h in entities.similar_publications(None, "L1")] == ["L2"]

    def missing(*a, **k):
        raise HTTPException(404)

    monkeypatch.setattr(entities, "search_similar", missing)
    assert entities.similar_publications(None, "L1") == []


@pytest.mark.integration
class TestMostRecentPublications:
    """Real join + order-by against AlgoritmeVersion -- not worth mocking. Uses
    test-prefixed lars/codes so teardown can't touch real imported data, and
    dates in the future so imported publications never outrank them.
    """

    @classmethod
    def setup_class(cls):
        cls.session = next(get_db())
        cls.org_a = models.Organisation(code="test-recent-a")
        cls.org_b = models.Organisation(code="test-recent-b")
        cls.session.add_all([cls.org_a, cls.org_b])
        cls.session.flush()

        cls.algo_old = models.Algoritme(lars="TESTREC1", organisation_id=cls.org_a.id)
        cls.algo_new = models.Algoritme(lars="TESTREC2", organisation_id=cls.org_a.id)
        cls.algo_other_org = models.Algoritme(lars="TESTREC3", organisation_id=cls.org_b.id)
        cls.session.add_all([cls.algo_old, cls.algo_new, cls.algo_other_org])
        cls.session.flush()

        def _version(algoritme, name, create_dt, begin_date=None):
            return models.AlgoritmeVersion(
                algoritme_id=algoritme.id,
                language=Language.NLD,
                state=State.PUBLISHED.value,
                name=name,
                organization="Test Organisatie",
                status="In gebruik",
                category="Test",
                create_dt=create_dt,
                begin_date=begin_date,
            )

        cls.session.add_all(
            [
                _version(
                    cls.algo_old,
                    "Oud",
                    datetime.datetime(2097, 1, 1, tzinfo=datetime.UTC),
                    "1001-01",
                ),
                _version(
                    cls.algo_new,
                    "Nieuw",
                    datetime.datetime(2098, 6, 1, tzinfo=datetime.UTC),
                    "1002-01",
                ),
                _version(
                    cls.algo_other_org,
                    "Andere org",
                    datetime.datetime(2098, 7, 1, tzinfo=datetime.UTC),
                ),
            ]
        )
        cls.session.commit()

    @classmethod
    def teardown_class(cls):
        cls.session.execute(
            delete(models.AlgoritmeVersion).where(
                models.AlgoritmeVersion.algoritme_id.in_(
                    select(models.Algoritme.id).where(models.Algoritme.lars.like("TESTREC%"))
                )
            )
        )
        cls.session.execute(delete(models.Algoritme).where(models.Algoritme.lars.like("TESTREC%")))
        cls.session.execute(
            delete(models.Organisation).where(models.Organisation.code.like("test-recent-%"))
        )
        cls.session.commit()
        cls.session.close()

    def test_orders_newest_first(self):
        results = entities.most_recent_publications(self.session, limit=5)
        ids = [h.entity_id for h in results]
        assert ids.index("TESTREC3") < ids.index("TESTREC2") < ids.index("TESTREC1")

    def test_organisation_filter_scopes_the_results(self):
        results = entities.most_recent_publications(self.session, organisation_code="test-recent-a")
        assert [h.entity_id for h in results] == ["TESTREC2", "TESTREC1"]

    def test_the_publication_date_is_visible_in_the_card(self):
        results = entities.most_recent_publications(self.session, organisation_code="test-recent-a")
        assert "Gepubliceerd op 01-06-2098" in results[0].card

    def test_an_old_publication_edited_recently_is_not_the_newest(self):
        version = self.session.scalars(
            select(models.AlgoritmeVersion).where(models.AlgoritmeVersion.name == "Nieuw")
        ).one()
        self.session.add(
            models.ActionHistory(
                algoritme_version_id=version.id,
                operation="published",
                user_id="test",
                create_dt=datetime.datetime(2096, 1, 1, tzinfo=datetime.UTC),
            )
        )
        self.session.commit()
        results = entities.most_recent_publications(self.session, organisation_code="test-recent-a")
        assert [h.entity_id for h in results] == ["TESTREC1", "TESTREC2"]

    def test_oldest_orders_by_the_date_in_use(self):
        results = entities.most_recent_publications(
            self.session, organisation_code="test-recent-a", oldest=True
        )
        assert [h.entity_id for h in results] == ["TESTREC1", "TESTREC2"]
        assert "In gebruik sinds 1001-01" in results[0].card


def _org(name, score):
    from app.schemas.organization import OrganisationNameMatch

    return OrganisationNameMatch(code=name.lower(), org_id=f"id-{name}", name=name, score=score)


@pytest.mark.critical
@pytest.mark.parametrize(
    ("matches", "resolved", "candidates"),
    [
        ([], None, []),
        ([_org("Politie", 2.0), _org("Politieacademie", 0.8)], "Politie", []),
        (
            [_org("Gemeente Utrecht", 2.0), _org("Provincie Utrecht", 2.0)],
            None,
            ["Gemeente Utrecht", "Provincie Utrecht"],
        ),
    ],
)
def test_an_organisation_resolves_to_the_best_name_or_asks_on_a_tie(
    monkeypatch, matches, resolved, candidates
):
    seen = {}

    class Repository:
        def __init__(self, session):
            """De dubbel bewaart de sessie niet: de testen zetten de antwoorden
            rechtstreeks in de methoden hieronder, er gaat niets naar de database."""

        def find_publishing_by_name(self, mention, _min_score):
            seen["mention"] = mention
            return matches

    monkeypatch.setattr(entities, "OrganisationRepository", Repository)
    result = entities.resolve_organisation(None, "  de Politie ")

    assert seen["mention"] == "politie"
    assert (result.match.name if result.match else None) == resolved
    assert [c.name for c in result.candidates] == candidates


@pytest.mark.critical
def test_a_short_name_resolves_to_the_one_title_that_explains_it_in_brackets(monkeypatch):
    catch = "CATCH (Centrale Automatische TeChnologie voor Herkenning van personen)"
    monkeypatch.setattr(
        entities,
        "RagEntityRepository",
        _repo([_hit("L2", "Catchment", 0.50), _hit("L1", catch, 0.58)]),
    )
    assert entities.resolve(None, "CATCH", [0.0]).hit.entity_id == "L1"  # ty:ignore[unresolved-attribute]


@pytest.mark.critical
def test_a_short_name_shared_by_several_titles_does_not_resolve_on_the_name(monkeypatch):
    monkeypatch.setattr(
        entities,
        "RagEntityRepository",
        _repo(
            [_hit("L1", "Anonimiseren (xxllnc)", 0.6), _hit("L2", "Anonimiseren (Datamask)", 0.6)]
        ),
    )
    assert entities.resolve(None, "Anonimiseren", [0.0]).hit is None
