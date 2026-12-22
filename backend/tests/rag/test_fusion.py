from dataclasses import replace

import pytest

from app.services.rag.fusion import (
    ChunkHit,
    EntityHit,
    cap_per_source,
    entity_as_hit,
    entity_key,
    rrf_merge,
    rrf_rank,
    source_key,
)


def hit(page_id: int, field: str = "body", chunk_index: int = 0) -> ChunkHit:
    return ChunkHit(
        source_type="ak_page",
        source_id=str(page_id),
        title=f"Pagina {page_id}",
        path=f"/p/{page_id}",
        page_type="PAGE",
        field=field,
        chunk_index=chunk_index,
        content=f"inhoud {page_id} {field} {chunk_index}",
        distance=None,
    )


def glossary_hit(term_id: int) -> ChunkHit:
    return ChunkHit(
        source_type="ak_glossary",
        source_id=str(term_id),
        title=f"term {term_id}",
        path=None,
        page_type=None,
        field="definition",
        chunk_index=0,
        content=f"term {term_id}: definitie",
        distance=None,
    )


@pytest.mark.critical
def test_a_chunk_found_by_both_legs_outranks_single_leg_hits():
    both = hit(1)
    merged = rrf_merge([hit(2), both], [hit(3), both], top_k=3)

    assert merged[0].source_id == "1"


@pytest.mark.critical
def test_dedup_key_is_the_chunk_not_the_page():
    merged = rrf_merge([hit(1, "body", 0), hit(1, "toelichting", 0)], [], top_k=5)

    assert len(merged) == 2
    assert {c.field for c in merged} == {"body", "toelichting"}


@pytest.mark.critical
def test_no_more_than_two_chunks_from_one_page_while_others_are_available():
    vector = [hit(1, "body", 0), hit(1, "body", 1), hit(1, "summary", 0), hit(2), hit(3)]
    merged = rrf_merge(vector, [], top_k=4)

    assert sum(1 for c in merged if c.source_id == "1") == 2
    assert {c.source_id for c in merged} == {"1", "2", "3"}


@pytest.mark.critical
def test_the_cap_relaxes_when_there_are_not_enough_distinct_pages():
    vector = [hit(1, "body", 0), hit(1, "body", 1), hit(1, "summary", 0)]
    merged = rrf_merge(vector, [], top_k=3)

    assert len(merged) == 3


@pytest.mark.critical
def test_glossary_terms_are_capped_independently_of_pages():
    vector = [glossary_hit(1), hit(1, "body", 0), glossary_hit(2)]
    merged = rrf_merge(vector, [], top_k=3)

    assert len(merged) == 3


@pytest.mark.critical
def test_empty_legs_merge_to_nothing():
    assert rrf_merge([], [], top_k=5) == []


@pytest.mark.critical
def test_cap_preserves_input_order():
    hits = [hit(1, "body", 0), hit(1, "body", 1), hit(1, "summary", 0), hit(2)]
    capped = cap_per_source(hits, per_source=2, limit=10)

    assert [(c.source_id, c.field, c.chunk_index) for c in capped] == [
        ("1", "body", 0),
        ("1", "body", 1),
        ("2", "body", 0),
    ]


def _entity(entity_id: str, distance: float | None = None) -> EntityHit:
    return EntityHit(
        entity_type="publication",
        entity_id=entity_id,
        title=f"Algoritme {entity_id}",
        path=f"/nl/algoritme/{entity_id}",
        card=f"kaart {entity_id}",
        distance=distance,
    )


@pytest.mark.critical
def test_source_key_is_type_and_id():
    hit = ChunkHit("publication", "L1", "t", "/nl/algoritme/L1", None, "goal", 0, "c")
    assert source_key(hit) == "publication:L1"


@pytest.mark.critical
def test_an_entity_becomes_a_card_chunk_with_the_same_key():
    hit = entity_as_hit(_entity("L1", 0.1))
    assert (hit.source_type, hit.source_id, hit.field, hit.chunk_index) == (
        "publication",
        "L1",
        "card",
        0,
    )
    assert hit.content == "kaart L1"
    named: EntityHit = replace(_entity("L1"), organisation_name="Gemeente Best")
    assert entity_as_hit(named).organisation == "Gemeente Best"
    assert source_key(hit) == entity_key(_entity("L1"))


@pytest.mark.critical
def test_rrf_rank_rewards_agreement_between_lists():
    a, b, c = _entity("a"), _entity("b"), _entity("c")
    merged = rrf_rank([[a, b], [b, c]], key=entity_key)
    assert [entity_key(e) for e in merged] == ["publication:b", "publication:a", "publication:c"]
