import re
from dataclasses import dataclass

from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import selectinload

from app import models
from app.controllers.vector_search import search_similar
from app.core.settings import Rag
from app.crud.algoritme_version import AlgoritmeVersionRepository
from app.crud.organisation import OrganisationRepository
from app.crud.rag_entity import RagEntityRepository
from app.domain.enums import Language, OperationEnum
from app.middleware.authorisation.schemas import State
from app.schemas.organization import OrganisationNameMatch
from app.services.rag.fusion import EntityHit
from app.services.rag.paths import publication_path
from app.services.rag.sources import publication_card

_AMBIGUOUS_MAX = 4
# Onder deze score is een naam eerder een andere organisatie dan een tikfout.
_ORGANISATION_MIN_SCORE = 0.75
_ARTICLE_RE = re.compile(r"^(de|het)\s+")
_MINISTRY_PREFIX_RE = re.compile(r"^(het\s+)?ministerie\s+van\s+")
_RECENT_LOAD = selectinload(models.AlgoritmeVersion.algoritme).selectinload(
    models.Algoritme.organisation
)


@dataclass(frozen=True)
class Resolution:
    hit: EntityHit | None
    candidates: tuple[EntityHit, ...]

    @property
    def status(self) -> str:
        if self.hit is not None:
            return "resolved"
        return "ambiguous" if self.candidates else "none"


@dataclass(frozen=True)
class OrganisationResolution:
    match: OrganisationNameMatch | None
    candidates: tuple[OrganisationNameMatch, ...]


def resolve_organisation(session, mention: str) -> OrganisationResolution:
    """Zoekt in alle publicerende organisaties, niet in de RAG-index: die kent alleen
    organisaties met een eigen pagina, en een vectormatch koos daar een andere
    gemeente met een gelijkende naam. Gelijk bovenaan betekent dubbelzinnig
    ("Utrecht": gemeente en provincie)."""
    wanted = _ARTICLE_RE.sub("", mention.casefold().strip())
    matches = OrganisationRepository(session).find_publishing_by_name(
        wanted, _ORGANISATION_MIN_SCORE
    )
    if not matches:
        return OrganisationResolution(None, ())
    top = [m for m in matches if m.score == matches[0].score]
    if len(top) == 1:
        return OrganisationResolution(top[0], ())
    return OrganisationResolution(None, tuple(top[:_AMBIGUOUS_MAX]))


def resolve_filter_value(session, key: str, mention: str) -> str | None:
    """Leverancier en ministerie zijn vrije tekst in het register: de zoekfunctie
    filtert op "Centric Netherlands BV", de bezoeker schrijft "Centric"."""
    wanted = mention.casefold().strip()
    if key == "relatie_ministerie":
        wanted = _MINISTRY_PREFIX_RE.sub("", wanted)
    return AlgoritmeVersionRepository(session).best_filter_value(
        key, wanted, _ORGANISATION_MIN_SCORE
    )


def resolve(
    session,
    mention: str,
    vector: list[float],
    *,
    entity_type: str | None = None,
    organisation_code: str | None = None,
) -> Resolution:
    """Noemt de bezoeker een organisatie, dan zoekt hij binnen die organisatie:
    79 publicaties heten 'Anonimiseren' en 'Meldingen openbare ruimte' bestaat bij
    tientallen gemeenten. Zonder die begrenzing koos de exacte-titelmatch er
    willekeurig een, en het antwoord ging met bronvermelding over de verkeerde
    gemeente."""
    settings = Rag()
    hits = RagEntityRepository(session).search(
        vector,
        mention,
        entity_type=entity_type,
        organisation_code=organisation_code,
        limit=settings.entity_top_k,
    )
    wanted = mention.casefold().strip()
    exact = [h for h in hits if h.title.casefold().strip() == wanted]
    if exact:
        return Resolution(exact[0], ())
    named = [h for h in hits if h.title.casefold().partition(" (")[0].strip() == wanted]
    if len(named) == 1:
        return Resolution(named[0], ())
    acceptable = [
        h for h in hits if h.distance is not None and h.distance <= settings.entity_max_distance
    ]
    if not acceptable:
        return Resolution(None, ())
    if (
        len(acceptable) >= 2
        and acceptable[1].distance - acceptable[0].distance  # ty:ignore[unsupported-operator]
        < settings.entity_ambiguity_gap
    ):
        return Resolution(None, tuple(acceptable[:_AMBIGUOUS_MAX]))
    return Resolution(acceptable[0], ())


def similar_publications(session, lars: str, limit: int = 5) -> list[EntityHit]:
    try:
        response = search_similar(
            lars, session, Language.NLD, model=models.AlgoritmeVersion.embedding_nfi, min_score=45
        )
    except HTTPException:
        return []
    repo = RagEntityRepository(session)
    hits = [repo.get("publication", item.lars) for item in response.results[:limit]]
    return [hit for hit in hits if hit is not None]


def most_recent_publications(
    session, organisation_code: str | None = None, limit: int = 5, oldest: bool = False
) -> list[EntityHit]:
    """Ordered by real publish date, not semantic similarity -- unlike the
    embedding-ranked search paths, "most recent" must never be a topical guess.

    Nieuwste = eerst gepubliceerd (action_history, zoals de maandgrafiek van het
    dashboard), niet laatst gewijzigd: een publicatie uit 2025 die gisteren is
    bijgewerkt, kwam anders als nieuwste bovenaan. Oudste = langst in gebruik.
    """
    first = (
        select(
            func.min(models.ActionHistory.create_dt).label("at"),
            models.AlgoritmeVersion.algoritme_id,
        )
        .join(
            models.ActionHistory,
            models.AlgoritmeVersion.id == models.ActionHistory.algoritme_version_id,
        )
        .where(models.ActionHistory.operation == OperationEnum.published)
        .group_by(models.AlgoritmeVersion.algoritme_id)
        .subquery()
    )
    published_at = func.coalesce(first.c.at, models.AlgoritmeVersion.create_dt)
    query = (
        select(models.AlgoritmeVersion, published_at)
        .join(models.Algoritme)
        .outerjoin(first, first.c.algoritme_id == models.AlgoritmeVersion.algoritme_id)
        .options(_RECENT_LOAD)
        .where(
            models.AlgoritmeVersion.state == State.PUBLISHED,
            models.AlgoritmeVersion.language == Language.NLD,
            models.AlgoritmeVersion.create_dt.isnot(None),
        )
    )
    if organisation_code:
        query = query.join(
            models.Organisation, models.Algoritme.organisation_id == models.Organisation.id
        ).where(models.Organisation.code == organisation_code)
    if oldest:
        query = query.where(models.AlgoritmeVersion.begin_date.op("~")(r"^\d{4}-\d{2}$"))
        query = query.order_by(models.AlgoritmeVersion.begin_date, published_at)
    else:
        query = query.order_by(published_at.desc(), models.AlgoritmeVersion.create_dt.desc())
    rows = session.execute(query.limit(limit)).all()
    return [
        EntityHit(
            entity_type="publication",
            entity_id=version.algoritme.lars,
            title=version.name or version.algoritme.lars,
            path=publication_path(version.algoritme.lars),
            card=(
                f"In gebruik sinds {version.begin_date}. "
                if oldest
                else f"Gepubliceerd op {at:%d-%m-%Y}. "
            )
            + publication_card(version),
            organisation_code=(
                version.algoritme.organisation.code if version.algoritme.organisation else None
            ),
            organisation_name=version.organization,
            status=version.status,
            category=version.category,
        )
        for version, at in rows
    ]
