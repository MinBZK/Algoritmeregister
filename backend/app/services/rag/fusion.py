from collections.abc import Callable
from dataclasses import dataclass

# The constant from the original Reciprocal Rank Fusion paper (Cormack et al.).
RRF_K = 60
MAX_CHUNKS_PER_SOURCE = 2


@dataclass(frozen=True)
class ChunkHit:
    source_type: str
    source_id: str
    title: str
    path: str | None
    page_type: str | None
    field: str
    chunk_index: int
    content: str
    distance: float | None = None
    organisation: str | None = None


@dataclass(frozen=True)
class EntityHit:
    entity_type: str
    entity_id: str
    title: str
    path: str
    card: str
    organisation_code: str | None = None
    organisation_name: str | None = None
    status: str | None = None
    category: str | None = None
    distance: float | None = None


def source_key(hit: ChunkHit) -> str:
    return f"{hit.source_type}:{hit.source_id}"


def entity_key(hit: EntityHit) -> str:
    return f"{hit.entity_type}:{hit.entity_id}"


def entity_as_hit(hit: EntityHit) -> ChunkHit:
    return ChunkHit(
        source_type=hit.entity_type,
        source_id=hit.entity_id,
        title=hit.title,
        path=hit.path,
        page_type=None,
        field="card",
        chunk_index=0,
        content=hit.card,
        distance=hit.distance,
        organisation=hit.organisation_name,
    )


def rrf_rank(ranked_lists: list[list], key: Callable) -> list:
    scores: dict = {}
    first: dict = {}
    for ranked in ranked_lists:
        for rank, item in enumerate(ranked, start=1):
            k = key(item)
            scores[k] = scores.get(k, 0.0) + 1.0 / (RRF_K + rank)
            first.setdefault(k, item)
    return [first[k] for k in sorted(first, key=lambda k: scores[k], reverse=True)]


def _chunk_key(hit: ChunkHit) -> tuple[str, str, int]:
    return (source_key(hit), hit.field, hit.chunk_index)


def cap_per_source(hits: list[ChunkHit], per_source: int, limit: int) -> list[ChunkHit]:
    seen: dict[str, int] = {}
    kept: list[ChunkHit] = []
    for hit in hits:
        if len(kept) >= limit:
            break
        key = source_key(hit)
        if seen.get(key, 0) >= per_source:
            continue
        seen[key] = seen.get(key, 0) + 1
        kept.append(hit)
    return kept


def rrf_merge(
    vector_ranked: list[ChunkHit],
    text_ranked: list[ChunkHit],
    top_k: int,
) -> list[ChunkHit]:
    scores: dict[tuple[str, str, int], float] = {}
    by_key: dict[tuple[str, str, int], ChunkHit] = {}

    for ranked in (vector_ranked, text_ranked):
        for rank, hit in enumerate(ranked, start=1):
            key = _chunk_key(hit)
            scores[key] = scores.get(key, 0.0) + 1.0 / (RRF_K + rank)
            by_key.setdefault(key, hit)

    ordered = sorted(by_key, key=lambda key: scores[key], reverse=True)
    capped = cap_per_source([by_key[key] for key in ordered], MAX_CHUNKS_PER_SOURCE, top_k)
    picked_keys = [_chunk_key(hit) for hit in capped]

    if len(picked_keys) < top_k:
        chosen = set(picked_keys)
        for key in ordered:
            if len(picked_keys) >= top_k:
                break
            if key not in chosen:
                picked_keys.append(key)
        picked_keys.sort(key=lambda key: scores[key], reverse=True)

    return [by_key[key] for key in picked_keys]
