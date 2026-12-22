from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app import models
from app.core.settings import Bigo, Rag
from app.crud.rag_chunk import RagChunkRepository
from app.crud.rag_entity import RagEntityRepository
from app.db.database import SessionLocal
from app.domain.enums import Language
from app.infrastructure.llm.bigo_client import get_bigo_client
from app.middleware.authorisation.schemas import State
from app.services.rag.chunking import SourceChunk, build_glossary_chunk, build_page_chunks
from app.services.rag.paths import (
    SJABLONEN_PATH,
    ak_page_path,
    ar_content_path,
    glossary_path,
    organisation_path,
    publication_path,
)
from app.services.rag.sources import (
    ar_content_chunks,
    embed_text,
    organisation_card,
    organisation_chunks,
    page_fields,
    publication_card,
    publication_chunks,
    sjabloon_chunks,
)
from app.utils.logger import get_logger

logger = get_logger(__name__)

_EMBED_BATCH = 64
SOURCES = ("ak_page", "ak_glossary", "publication", "organisation", "sjabloon", "ar_content")


def source_ids(session: Session, source: str) -> list:
    """De ids die de index voor dit brontype hoort te bevatten, in het type dat
    de indexeerjob verwacht (int voor AK-pagina's en begrippen)."""
    if source == "ak_page":
        return list(
            session.scalars(
                select(models.AkPage.id).where(models.AkPage.published_revision_id.isnot(None))
            )
        )
    if source == "ak_glossary":
        return list(session.scalars(select(models.AkGlossaryTerm.id)))
    if source == "publication":
        return list(
            session.scalars(
                select(models.Algoritme.lars)
                .join(models.AlgoritmeVersion)
                .where(
                    models.AlgoritmeVersion.state == State.PUBLISHED,
                    models.AlgoritmeVersion.language == Language.NLD,
                )
                .distinct()
            )
        )
    if source == "organisation":
        return list(
            session.scalars(
                select(models.Organisation.code).where(models.Organisation.show_page.is_(True))
            )
        )
    if source == "ar_content":
        return list(session.scalars(select(models.ArContentGroup.group_key)))
    if source == "sjabloon":
        from app.controllers.templates import get_supplier_names, get_supplier_templates

        return [
            str(template.id)
            for supplier in get_supplier_names(Language.NLD, "1.0")
            for template in get_supplier_templates(supplier, "1.0", Language.NLD)[1]
        ]
    return []


def indexed_ids(session: Session, source: str) -> tuple[set[str], set[str] | None]:
    """Wat er nu in de index staat: de bron-ids met chunks en, voor publicaties
    en organisaties, die met een kaart."""
    chunk_ids = set(
        session.scalars(
            select(models.RagChunk.source_id)
            .where(models.RagChunk.source_type == source)
            .distinct()
        )
    )
    if source not in ("publication", "organisation"):
        return chunk_ids, None
    entity_ids = set(
        session.scalars(
            select(models.RagEntity.entity_id).where(models.RagEntity.entity_type == source)
        )
    )
    return chunk_ids, entity_ids


def _load_published_page(session: Session, page_id: int):
    page = session.scalars(
        select(models.AkPage).where(
            models.AkPage.id == page_id, models.AkPage.published_revision_id.isnot(None)
        )
    ).one_or_none()
    if page is None:
        return None

    revision = session.scalars(
        select(models.AkPageRevision).where(models.AkPageRevision.id == page.published_revision_id)
    ).one_or_none()
    if revision is None:
        return None

    term_labels = list(
        session.scalars(
            select(models.AkTaxonomyTerm.label)
            .join(models.AkPageTerm, models.AkPageTerm.term_id == models.AkTaxonomyTerm.id)
            .where(models.AkPageTerm.page_id == page_id)
        ).all()
    )
    sources = [
        f"{key}: {value}"
        for key, value in session.execute(
            select(models.AkPageSource.source_key, models.AkPageSource.source_value).where(
                models.AkPageSource.page_id == page_id
            )
        ).all()
    ]
    return page, revision, term_labels, sources


def _write_chunks(
    session: Session, source_type: str, source_id: str, chunks, embeddings, **kwargs
) -> None:
    RagChunkRepository(session).replace(
        source_type, source_id, chunks=chunks, embeddings=embeddings, **kwargs
    )
    session.commit()


def _write_entity(
    session: Session, entity_type: str, entity_id: str, card: str, embedding, **kwargs
) -> None:
    RagEntityRepository(session).replace(
        entity_type, entity_id, card=card, embedding=embedding, **kwargs
    )
    session.commit()


def _remove(session: Session, source_type: str, source_id: str) -> None:
    RagChunkRepository(session).delete_for(source_type, source_id)
    if source_type in ("publication", "organisation"):
        RagEntityRepository(session).delete(source_type, source_id)
    session.commit()


def remove_source(source_type: str, source_id: str) -> None:
    with SessionLocal() as session:
        _remove(session, source_type, source_id)


def schedule(background_tasks, job, *args) -> None:
    """Gated on the gateway credential, not the feature flag: keeping the index
    warm while the flag is off is deliberate, but a task that can only fail
    just leaves a traceback on every publish.
    """
    if background_tasks is None or not Bigo().bigo_client_id:
        return
    background_tasks.add_task(job, *args)


async def _embed_all(texts: list[str]) -> list[list[float]]:
    client = get_bigo_client()
    model = Bigo().embedding_model
    vectors: list[list[float]] = []
    for start in range(0, len(texts), _EMBED_BATCH):
        vectors.extend(await client.embed(model, texts[start : start + _EMBED_BATCH]))
    return vectors


def _ak_context(title: str) -> str:
    return f"Algoritmekader — {title}"


async def index_page(page_id: int) -> int:
    settings = Rag()
    with SessionLocal() as session:
        loaded = _load_published_page(session, page_id)
        if loaded is None:
            _remove(session, "ak_page", str(page_id))
            return 0
        page, revision, term_labels, sources_list = loaded
        chunks = build_page_chunks(
            page,
            revision,
            term_labels,
            sources_list,
            settings.chunk_size,
            settings.chunk_overlap,
        )
        if not chunks:
            _remove(session, "ak_page", str(page_id))
            return 0
        items = [SourceChunk(chunk, _ak_context(revision.title)) for chunk in chunks]
        embeddings = await _embed_all([embed_text(item) for item in items])
        _write_chunks(
            session,
            "ak_page",
            str(page_id),
            items,
            embeddings,
            title=revision.title,
            path=ak_page_path(page.path),
            page_type=str(page.page_type),
            revision_id=revision.id,
        )
        return len(items)


async def deindex_pages(page_ids: list[int]) -> int:
    if not page_ids:
        return 0
    with SessionLocal() as session:
        for page_id in page_ids:
            _remove(session, "ak_page", str(page_id))
    return len(page_ids)


async def index_glossary(term_id: int) -> int:
    with SessionLocal() as session:
        term = session.scalars(
            select(models.AkGlossaryTerm).where(models.AkGlossaryTerm.id == term_id)
        ).one_or_none()
        if term is None:
            _remove(session, "ak_glossary", str(term_id))
            return 0
        item = SourceChunk(
            build_glossary_chunk(term.term, term.definition),
            f"Algoritmekader woordenlijst — {term.term}",
        )
        embeddings = await _embed_all([embed_text(item)])
        _write_chunks(
            session,
            "ak_glossary",
            str(term_id),
            [item],
            embeddings,
            title=term.term,
            path=glossary_path(term.term, term.id),
        )
        return 1


def load_published_version(session: Session, lars: str):
    return session.scalars(
        select(models.AlgoritmeVersion)
        .join(models.Algoritme)
        .options(
            selectinload(models.AlgoritmeVersion.algoritme).selectinload(
                models.Algoritme.organisation
            )
        )
        .where(
            models.Algoritme.lars == lars,
            models.AlgoritmeVersion.language == Language.NLD,
            models.AlgoritmeVersion.state == State.PUBLISHED,
        )
        .order_by(models.AlgoritmeVersion.create_dt.desc())
    ).first()


async def index_publication(lars: str) -> int:
    settings = Rag()
    with SessionLocal() as session:
        version = load_published_version(session, lars)
        if version is None:
            _remove(session, "publication", lars)
            return 0
        items = publication_chunks(version, settings.chunk_size, settings.chunk_overlap)
        card = publication_card(version)
        vectors = await _embed_all([embed_text(item) for item in items] + [card])
        org = version.algoritme.organisation
        path = publication_path(lars)
        _write_chunks(
            session,
            "publication",
            lars,
            items,
            vectors[: len(items)],
            title=version.name or lars,
            path=path,
        )
        _write_entity(
            session,
            "publication",
            lars,
            card,
            vectors[-1],
            title=version.name or lars,
            path=path,
            organisation_code=org.code if org else None,
            organisation_name=version.organization,
            status=version.status,
            category=version.category,
            type_=version.type,
        )
        return len(items)


async def index_organisation(code: str) -> int:
    with SessionLocal() as session:
        org = session.scalars(
            select(models.Organisation).where(models.Organisation.code == code)
        ).one_or_none()
        if org is None or not org.show_page:
            _remove(session, "organisation", code)
            return 0
        items = organisation_chunks(org)
        card = organisation_card(org)
        vectors = await _embed_all([embed_text(item) for item in items] + [card])
        path = organisation_path(code)
        title = org.official_name or code
        _write_chunks(session, "organisation", code, items, vectors[:-1], title=title, path=path)
        _write_entity(
            session,
            "organisation",
            code,
            card,
            vectors[-1],
            title=title,
            path=path,
            organisation_code=code,
            organisation_name=title,
            type_=getattr(org.type, "value", org.type),
        )
        return len(items)


async def index_ar_content(group_key: str) -> int:
    settings = Rag()
    with SessionLocal() as session:
        group = session.scalars(
            select(models.ArContentGroup).where(models.ArContentGroup.group_key == group_key)
        ).one_or_none()
        if group is None:
            _remove(session, "ar_content", group_key)
            return 0
        fields = session.scalars(
            select(models.ArContentField).where(
                models.ArContentField.group_id == group.id,
                models.ArContentField.language == "nl",
                models.ArContentField.published_revision_id.isnot(None),
            )
        ).all()
        published = {}
        for field in fields:
            revision = session.get(models.ArContentRevision, field.published_revision_id)
            if revision is not None:
                published[field.field_key] = (revision.body, field.is_html)
        page_title, bodies = page_fields(
            group.description or group_key, {key: body for key, (body, _) in published.items()}
        )
        items: list[SourceChunk] = []
        for key, body in bodies.items():
            items += ar_content_chunks(
                page_title,
                key,
                body,
                published[key][1],
                settings.chunk_size,
                settings.chunk_overlap,
            )
        if not items:
            _remove(session, "ar_content", group_key)
            return 0
        embeddings = await _embed_all([embed_text(item) for item in items])
        _write_chunks(
            session,
            "ar_content",
            group_key,
            items,
            embeddings,
            title=page_title,
            path=ar_content_path(group_key),
        )
        return len(items)


async def index_sjablonen() -> int:
    from app.controllers.templates import get_supplier_names, get_supplier_templates

    settings = Rag()
    total = 0
    with SessionLocal() as session:
        for supplier in get_supplier_names(Language.NLD, "1.0"):
            supplier_name, templates = get_supplier_templates(supplier, "1.0", Language.NLD)
            for template in templates:
                items = sjabloon_chunks(
                    supplier_name, template, settings.chunk_size, settings.chunk_overlap
                )
                if not items:
                    continue
                embeddings = await _embed_all([embed_text(item) for item in items])
                _write_chunks(
                    session,
                    "sjabloon",
                    template.id,
                    items,
                    embeddings,
                    title=f"{template.name} ({supplier_name})",
                    path=SJABLONEN_PATH,
                )
                total += len(items)
    return total


_INDEX_JOBS = {
    "ak_page": index_page,
    "ak_glossary": index_glossary,
    "publication": index_publication,
    "organisation": index_organisation,
    "ar_content": index_ar_content,
}


async def reconcile() -> dict[str, dict[str, int]]:
    """Wat de schrijfhooks lieten liggen. Een achtergrondtaak die faalde, een 429
    tijdens een herbouw of een pod die herstartte liet een publicatie stil uit de
    index, en niets pikte die later op: op dev ontbraken zo zes gepubliceerde
    beschrijvingen. Per brontype: wat ontbreekt wordt geïndexeerd, wat er niet
    meer hoort te zijn wordt verwijderd."""
    report: dict[str, dict[str, int]] = {}
    for source in SOURCES:
        with SessionLocal() as session:
            wanted = {str(identifier): identifier for identifier in source_ids(session, source)}
            chunk_ids, entity_ids = indexed_ids(session, source)
        present = chunk_ids if entity_ids is None else chunk_ids & entity_ids
        missing = [wanted[key] for key in wanted if key not in present]
        stale = sorted((chunk_ids | (entity_ids or set())) - set(wanted))
        counts = {
            "missing": len(missing),
            "stale": len(stale),
            "indexed": 0,
            "removed": 0,
            "failed": 0,
        }
        for identifier in stale:
            remove_source(source, identifier)
            counts["removed"] += 1
        counts["indexed"], counts["failed"] = await _index_missing(source, missing)
        report[source] = counts
    logger.info("RAG index reconciled: %s", report)
    return report


async def _index_missing(source: str, missing: list) -> tuple[int, int]:
    """How many of ``missing`` were indexed, and how many failed."""
    if source == "sjabloon":
        if not missing:
            return 0, 0
        # Sjablonen komen uit één JSON per leverancier; de job indexeert ze alleen samen.
        try:
            await index_sjablonen()
        except Exception:
            logger.exception("Reconcile sjablonen failed")
            return 0, len(missing)
        return len(missing), 0
    indexed = failed = 0
    for identifier in missing:
        try:
            await _INDEX_JOBS[source](identifier)
            indexed += 1
        except Exception:
            logger.exception("Reconcile %s %s failed", source, identifier)
            failed += 1
    return indexed, failed
