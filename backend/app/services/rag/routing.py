import re
from collections import Counter
from dataclasses import dataclass, field, replace

from sqlalchemy import select
from starlette.concurrency import run_in_threadpool

from app import models
from app.controllers.governmental_organisations import governmental_organisations_from_csv
from app.controllers.smart_search import perform_smart_search
from app.core.settings import Rag
from app.crud.algoritme_version import AlgoritmeVersionRepository
from app.crud.organisation import OrganisationRepository
from app.crud.rag_chunk import RagChunkRepository
from app.crud.rag_entity import RagEntityRepository
from app.db.database import SessionLocal
from app.domain.enums import Language, OrgType
from app.schemas.algoritme_version import AlgoritmeQuery
from app.schemas.organization import OrganisationNameMatch
from app.services.rag.entities import (
    Resolution,
    most_recent_publications,
    resolve,
    resolve_filter_value,
    resolve_organisation,
    similar_publications,
)
from app.services.rag.fusion import ChunkHit, EntityHit, entity_as_hit, source_key
from app.services.rag.indexer import load_published_version
from app.services.rag.paths import organisation_path, overview_path
from app.services.rag.planner import Plan
from app.services.rag.retrieval import embed_query, own_chunks, retrieve
from app.services.rag.sources import publication_record
from app.utils.create_dict import create_dict
from app.utils.html import escape_markdown

ABSTENTION = (
    "Daar kan ik op basis van het Algoritmeregister en het Algoritmekader geen antwoord op geven."
)
OUT_OF_SCOPE_ANSWER = (
    f"{ABSTENTION} Ik beantwoord vragen over de algoritmes die overheden publiceren in het "
    "Algoritmeregister en over de normen in het Algoritmekader, bijvoorbeeld 'Welke algoritmes "
    "gebruikt gemeente Utrecht?' of 'Wat is een impactvol algoritme?'"
)
NO_FILTER_RESULTS = (
    "Ik vond in het register geen algoritmes die hieraan voldoen. Kijk zelf verder in het "
    "[overzicht met filters]({link})."
)
EVALUATIVE_PREAMBLE = (
    "Ik beoordeel niet of een algoritme rechtmatig of eerlijk is. "
    "Dit is wat {organisatie} hierover heeft gepubliceerd:"
)
AMBIGUOUS_INTRO = "Ik vond meer dan één algoritme dat hierop past. Bedoel je:"
AMBIGUOUS_ORGANISATION = "Ik vond meer dan één organisatie met die naam. Bedoel je:"
NOT_FOUND_FILTER = (
    "Ik kon {label} «{mention}» niet vinden in het register. Kijk in het "
    "[overzicht met filters](/nl/algoritme) welke er zijn."
)
NO_DASHBOARD_DATA = (
    "De cijfers per maand zijn nu niet beschikbaar. Kijk op het [dashboard](/nl/dashboard)."
)
NOT_FOUND_ORGANISATION = (
    "Ik kon de organisatie «{mention}» niet vinden in het register. Alle organisaties staan in het "
    "[overzicht van organisaties](/nl/organisatie)."
)
_NOT_FOUND = "Ik kon «{mention}» niet vinden in het register."
# Waar een organisatie zelf iets zegt over gevolgen en waarborgen. risks,
# human_intervention en impacttoetsen horen erbij sinds ze geïndexeerd worden:
# in standaard 1.0 staat daar wat impact en iama_description niet meer bevatten.
_EVALUATIVE_FIELDS = (
    "impact",
    "proportionality",
    "risks",
    "human_intervention",
    "impacttoetsen",
    "iama_description",
    "dpia_description",
)
_LOOKUP_CHUNKS = 4
# Een lookup zonder naam: een paar kaarten om het algoritme te noemen, de chunks
# eronder om de vraag te beantwoorden.
_TOPIC_CARDS = 3
_TOPIC_CHUNKS = 5
# Hoeveel publicaties een zoekantwoord er nog bij mag krijgen die de kaartenlijst
# niet vond. Klein gehouden: een zoekvraag wil een lijst, en die lijst hoort uit
# de kaarten te komen.
_SEARCH_EXTRA_CHUNKS = 3
_FILTER_LABELS = {
    "publicationcategory": "publicatiecategorie",
    "status": "status",
    "organisationtype": "soort organisatie",
    "impact_assessment": "uitgevoerde toets",
    "searchtext": "onderwerp",
    "category": "thema",
    "relatie_ministerie": "ministerie",
    "provider": "leverancier",
}
# Vrije tekst in het register; wordt voor de zoekfunctie op de opgeslagen waarde gelegd.
_RESOLVED_FILTERS = {"provider": "de leverancier", "relatie_ministerie": "het ministerie"}


@dataclass
class Routed:
    intent: str
    variant: str
    hits: list[ChunkHit] = field(default_factory=list)
    fixed_answer: str | None = None
    preamble: str | None = None
    overview: str | None = None
    total: int | None = None
    criteria: str | None = None


async def _organisation_scope(
    session, plan: Plan
) -> tuple[OrganisationNameMatch | None, Routed | None]:
    """Een genoemde organisatie die niet (eenduidig) te vinden is, stopt de vraag:
    zonder die organisatie zoeken geeft een antwoord over het hele register. De
    RAG-index kent een organisatie aan haar slug (code), het overzicht en de
    zoekfunctie aan org_id."""
    if not plan.organisation:
        return None, None
    found = await run_in_threadpool(resolve_organisation, session, plan.organisation)
    if found.match is not None:
        return found.match, None
    if found.candidates:
        choices = "\n".join(
            f"- [{escape_markdown(c.name)}]({organisation_path(c.code)})" for c in found.candidates
        )
        return None, Routed(
            plan.intent, "default", fixed_answer=f"{AMBIGUOUS_ORGANISATION}\n{choices}"
        )
    return None, Routed(
        plan.intent,
        "default",
        fixed_answer=NOT_FOUND_ORGANISATION.format(mention=plan.organisation),
    )


def record_hit(hit: EntityHit, record: str) -> ChunkHit:
    return ChunkHit(
        hit.entity_type,
        hit.entity_id,
        hit.title,
        hit.path,
        None,
        "record",
        0,
        record,
        organisation=hit.organisation_name,
    )


def ambiguity_answer(candidates: list[EntityHit]) -> str:
    lines = [
        f"- [{escape_markdown(c.title)}]({c.path}) "
        f"({escape_markdown(c.organisation_name or 'organisatie onbekend')})"
        for c in candidates
    ]
    return AMBIGUOUS_INTRO + "\n" + "\n".join(lines)


def _record(session, hit: EntityHit) -> ChunkHit:
    version = (
        load_published_version(session, hit.entity_id) if hit.entity_type == "publication" else None
    )
    return record_hit(hit, publication_record(version)) if version else entity_as_hit(hit)


async def _resolve_mentions(session, plan: Plan, vector: list[float], entity_type: str | None):
    organisation_code = None
    if plan.organisation and entity_type == "publication":
        named = await run_in_threadpool(resolve_organisation, session, plan.organisation)
        organisation_code = named.match.code if named.match is not None else None
    results: list[tuple[str, Resolution]] = []
    for mention in plan.entities:
        mention_vector = await embed_query(mention) if mention != plan.standalone_query else vector
        result = await run_in_threadpool(
            resolve,
            session,
            mention,
            mention_vector,
            entity_type=entity_type,
            organisation_code=organisation_code,
        )
        results.append((mention, result))
    return results


_OLDEST_RE = re.compile(r"\boudste\b|\blangst in gebruik\b", re.I)
_EMPTY_QUOTES_RE = re.compile("['\"«\u2018]\\s*['\"»\u2019]")
_SPACE_BEFORE_PUNCTUATION_RE = re.compile(r" (?=[?.,!])")


def _without_names(query: str, names: tuple[str, ...]) -> str:
    for name in names:
        query = query.replace(name, " ")
    query = " ".join(_EMPTY_QUOTES_RE.sub("", query).split())
    return _SPACE_BEFORE_PUNCTUATION_RE.sub("", query)


# Gemeten: een echte vermelding scoort 0.87, ruis 0.32.
_NAMING_MIN_CHARS = 15
_NAMING_MIN_SCORE = 0.8
_NAMING_LIMIT = 3


def _naming_the_algorithm(session, title: str) -> list[ChunkHit]:
    name = title.partition(" (")[0].strip()
    if len(name) < _NAMING_MIN_CHARS:
        return []
    rows = RagChunkRepository(session).naming(name, _NAMING_MIN_SCORE, _NAMING_LIMIT)
    return [ChunkHit(*row[:8]) for row in rows]


async def _named_publication(session, plan: Plan, vector: list[float]) -> EntityHit | None:
    organisation = plan.organisation
    mentions = []
    for mention in plan.entities:
        named = await run_in_threadpool(resolve_organisation, session, mention)
        if named.match is not None:
            organisation = organisation or mention
        elif not named.candidates:
            mentions.append(mention)
    if not mentions:
        return None
    scoped = replace(plan, entities=tuple(mentions), organisation=organisation)
    resolved = await _resolve_mentions(session, scoped, vector, "publication")
    return next((r.hit for _, r in resolved if r.hit is not None), None)


def _evaluative_preamble(hit: EntityHit) -> str:
    # De organisatienaam mag niet uit de Markdown-opmaak breken.
    organisatie = (
        escape_markdown(hit.organisation_name) if hit.organisation_name else "de organisatie"
    )
    return EVALUATIVE_PREAMBLE.format(organisatie=organisatie)


async def _named_in_register(plan: Plan) -> EntityHit | None:
    vector = await embed_query(plan.standalone_query)
    with SessionLocal() as session:
        return await _named_publication(session, plan, vector)


def _criterion(key: str, value: str) -> str:
    if key == "open_source":
        return "open source" if value == "true" else "geen open source"
    return f"{_FILTER_LABELS[key]} «{value}»"


async def _resolved_filters(session, plan: Plan) -> tuple[dict[str, str], Routed | None]:
    filters = dict(plan.filters)
    for key, label in _RESOLVED_FILTERS.items():
        if key not in filters:
            continue
        mention = filters[key]
        value = await run_in_threadpool(resolve_filter_value, session, key, mention)
        if value is None:
            answer = NOT_FOUND_FILTER.format(label=label, mention=mention)
            return filters, Routed(plan.intent, "default", fixed_answer=answer)
        filters[key] = value
    return filters, None


# Soorten waarvoor het dashboard een lijst van alle organisaties heeft (etl/figures/csv),
# zodat "welke nog niet" te beantwoorden is.
_LISTED_TYPES = (
    "gemeente",
    "provincie",
    "waterschap",
    "omgevingsdienst",
    "veiligheidsregio",
    "ggdregio",
)
_TABLE_ROWS = 15
_MISSING_NAMES = 30


def _table(header: tuple[str, ...], rows) -> str:
    lines = ["| " + " | ".join(header) + " |", "|" + "---|" * len(header)]
    return "\n".join(lines + ["| " + " | ".join(str(c) for c in row) + " |" for row in rows])


def _dashboard_hit(dataset: str, title: str, content: str) -> ChunkHit:
    return ChunkHit("dashboard", dataset, title, "/nl/dashboard", None, "table", 0, content)


# Een wet staat niet in de publicatie maar wel in het Algoritmekader.
_NAMES_A_LAW_RE = re.compile(r"\b(\w*wet|awb|avg|ai[- ]verordening|ai act)\b", re.I)
_FRAMEWORK_COUNT_RE = re.compile(r"\bhoeveel\b.*\b(vereisten|maatregelen|hulpmiddelen)\b", re.I)
_FRAMEWORK_KINDS = (
    ("VEREISTE", "Vereisten"),
    ("MAATREGEL", "Maatregelen"),
    ("HULPMIDDEL", "Hulpmiddelen"),
)
_LAW_RE = re.compile(r"/vereisten/([a-z]+)-")
_LAWS = {
    "aia": "AI-verordening",
    "avg": "AVG",
    "awb": "Algemene wet bestuursrecht",
    "grw": "Grondwet",
    "arc": "Archiefwet",
    "woo": "Wet open overheid",
    "bio": "Baseline Informatiebeveiliging Overheid",
    "aut": "Auteurswet",
    "dat": "Databankenwet",
    "bzk": "Algoritmeregister (BZK)",
}


def framework_counts(pages: list[tuple[str, str]]) -> str:
    kinds = Counter(str(getattr(kind, "value", kind)) for kind, _ in pages)
    laws = Counter(m.group(1) for _, path in pages if (m := _LAW_RE.search(path or "")))
    per_kind = _table(("Soort", "Aantal"), [(label, kinds[key]) for key, label in _FRAMEWORK_KINDS])
    per_law = _table(
        ("Wet of beleid", "Vereisten"),
        [(_LAWS.get(code, code), n) for code, n in laws.most_common()],
    )
    return f"Gepubliceerd in het Algoritmekader:\n\n{per_kind}\n\nVereisten per wet:\n\n{per_law}"


def _framework_counts_hit() -> ChunkHit:
    with SessionLocal() as session:
        pages = session.execute(
            select(models.AkPage.page_type, models.AkPage.path).where(
                models.AkPage.published_revision_id.isnot(None)
            )
        ).all()
    return ChunkHit(
        "dashboard",
        "algoritmekader",
        "Algoritmekader in cijfers",
        "/nl/algoritmekader/voldoen-aan-wetten-en-regels",
        None,
        "table",
        0,
        framework_counts([tuple(row) for row in pages]),
    )


def _per_ministry(session) -> ChunkHit:
    rows = sorted(
        OrganisationRepository(session).get_overview_published_by_pubcat_per_ministry(Language.NLD),
        key=lambda r: -r.total,
    )
    table = _table(
        ("Ministerie", "Totaal", "Hoog-risico AI-systeem", "Impactvolle algoritmes", "Overige"),
        [(r.display_name, r.total, r.high_risk, r.impactful, r.other) for r in rows],
    )
    return _dashboard_hit(
        "per_ministerie",
        "Dashboard: algoritmes per ministerie",
        "Gepubliceerde algoritmes per ministerie, inclusief de organisaties die eronder vallen.\n\n"
        + table,
    )


def _per_organisation(session, org_type: str | None) -> ChunkHit:
    counts = OrganisationRepository(session).published_counts_per_organisation(
        OrgType(org_type) if org_type else None
    )
    kind = org_type or "organisatie"
    summary = (
        f"Organisaties (soort: {kind}) met gepubliceerde algoritmes: {len(counts)}, samen "
        f"{sum(n for _, _, n in counts)} algoritmes."
    )
    parts = []
    if org_type in _LISTED_TYPES:
        everyone = governmental_organisations_from_csv(OrgType(org_type))
        publishing = {org_id for _, org_id, _ in counts}
        missing = [o.name for org_id, o in everyone.items() if org_id not in publishing]
        summary += (
            f" Er zijn {len(everyone)} organisaties van deze soort; {len(missing)} daarvan hebben nog "
            "geen algoritmes gepubliceerd."
        )
        if missing:
            shown = ", ".join(missing[:_MISSING_NAMES])
            rest = len(missing) - _MISSING_NAMES
            parts.append(
                f"Nog geen gepubliceerde algoritmes: {shown}"
                + (f" en {rest} andere." if rest > 0 else ".")
            )
    table = _table(
        ("Organisatie", "Algoritmes"), [(name, n) for name, _, n in counts[:_TABLE_ROWS]]
    )
    content = "\n\n".join([summary, f"Meeste gepubliceerde algoritmes:\n\n{table}", *parts])
    return _dashboard_hit("per_organisatie", f"Dashboard: {kind} en hun algoritmes", content)


def _per_month(session) -> ChunkHit | None:
    months = create_dict(AlgoritmeVersionRepository(session).get_all_published_first_version())
    if not months:
        return None
    rows = [(m["date"], m["count"]) if isinstance(m, dict) else (m.date, m.count) for m in months]
    table = _table(("Maand", "Gepubliceerd in totaal"), rows[-12:])
    return _dashboard_hit(
        "per_maand",
        "Dashboard: gepubliceerde algoritmes per maand",
        "Totaal aantal gepubliceerde algoritmebeschrijvingen aan het eind van elke maand.\n\n"
        + table,
    )


async def _statistic(plan: Plan) -> Routed:
    """Verdelingen en ranglijsten zoals op het dashboard: de cijfers komen uit het
    register en gaan als tabel naar het model, dat de rijen kiest die de vraag
    beantwoorden."""
    with SessionLocal() as session:
        if plan.dataset == "per_ministerie":
            hit = await run_in_threadpool(_per_ministry, session)
        elif plan.dataset == "per_organisatie":
            org_type = plan.filters.get("organisationtype")
            hit = await run_in_threadpool(_per_organisation, session, org_type)
        else:
            hit = await run_in_threadpool(_per_month, session)
    if hit is None:
        return Routed(plan.intent, "default", fixed_answer=NO_DASHBOARD_DATA)
    return Routed(plan.intent, "statistic", hits=[hit])


async def _filtered(plan: Plan) -> Routed:
    """Een vraag op een registerveld ("welke hoog-risico AI-systemen") is een
    filter, geen gelijkenis: de zoekfunctie van het overzicht levert precies de
    set die de bezoeker via de link ook ziet, nieuwste eerst, met het totaal."""
    with SessionLocal() as session:
        organisation, stop = await _organisation_scope(session, plan)
        if stop is not None:
            return stop
        filters, stop = await _resolved_filters(session, plan)
        if stop is not None:
            return stop
        org_id = organisation.org_id if organisation else None
        query = AlgoritmeQuery(limit=Rag().entity_top_k, organisation=org_id, **filters)
        response = await run_in_threadpool(perform_smart_search, query, session, Language.NLD)
        repository = RagEntityRepository(session)
        entities = [
            entity
            for result in response.results
            if (entity := repository.get("publication", result.lars)) is not None
        ]
    overview = overview_path(org_id, filters)
    criteria = [_criterion(key, value) for key, value in filters.items()]
    if organisation:
        criteria.append(f"organisatie «{organisation.name}»")
    if not entities:
        return Routed(plan.intent, "default", fixed_answer=NO_FILTER_RESULTS.format(link=overview))
    found = (
        f"De zoekfunctie van het register vindt {response.total_count} "
        f"{'algoritme' if response.total_count == 1 else 'algoritmes'}"
    )
    # Het totaal staat vast in de eerste zin; het model liet het getal soms weg.
    total_sentence = (
        f"{found} met {', '.join(criteria)}." if criteria else f"{found} in het register."
    )
    hits = [entity_as_hit(e) for e in entities]
    if plan.intent == "aggregate":
        # Een telvraag is met het totaal beantwoord. Een antwoordmodel erbij zag de zin
        # niet als antwoord en weigerde alsnog. Zonder bronnen: vijf losse algoritmes
        # onder een totaal lazen als de bron van dat getal.
        return Routed(
            plan.intent,
            "default",
            overview=overview,
            total=response.total_count,
            fixed_answer=f"{total_sentence} Je vindt ze in het [overzicht met filters]({overview}).",
        )
    return Routed(
        plan.intent,
        "filter",
        hits=hits,
        overview=overview,
        total=response.total_count,
        criteria=", ".join(criteria) or "alle gepubliceerde beschrijvingen",
        preamble=total_sentence,
    )


async def route(plan: Plan, message: str, history: list[dict]) -> Routed:
    if plan.intent == "chitchat":
        return Routed(plan.intent, "chitchat")

    if plan.intent == "out_of_scope":
        if not plan.entities or await _named_in_register(plan) is None:
            return Routed(plan.intent, "default", fixed_answer=OUT_OF_SCOPE_ANSWER)
        # "Mag Gemeente Den Haag camerabeelden gebruiken in het Registratiesysteem
        # Scheveningen Haven?" kreeg out_of_scope; dat algoritme staat in het register.
        plan = replace(plan, intent="general")

    if plan.intent == "statistic":
        return await _statistic(plan)

    if plan.intent in ("search", "recent", "aggregate") and any(
        key != "searchtext" for key in plan.filters
    ):
        return await _filtered(plan)

    if plan.intent == "aggregate":
        # "Hoeveel algoritmes heeft gemeente Tilburg?" beantwoordt de zoekfunctie van het
        # register: hetzelfde totaal als het overzicht met die organisatie, niet geteld
        # door het model.
        return await _filtered(plan)

    if plan.intent == "recent":
        return await _recent(plan, message)

    vector = await embed_query(plan.standalone_query)
    settings = Rag()

    with SessionLocal() as session:
        routed = await _routed_in_register(session, plan, message, vector, settings)
        if routed is not None:
            return routed

    chunks = await retrieve(plan.standalone_query, [], query_vector=vector)
    if _FRAMEWORK_COUNT_RE.search(message):
        chunks = [await run_in_threadpool(_framework_counts_hit), *chunks]
    return Routed(plan.intent, "default", hits=chunks)


async def _recent(plan: Plan, message: str) -> Routed:
    # Never semantic: "most recent" ranked by embedding is just the most
    # topically similar-sounding result, not the newest one. Skips the
    # general query vector entirely when no organisation scopes it.
    with SessionLocal() as session:
        organisation, stop = await _organisation_scope(session, plan)
        if stop is not None:
            return stop
        recent = await run_in_threadpool(
            most_recent_publications,
            session,
            organisation_code=organisation.code if organisation else None,
            oldest=bool(_OLDEST_RE.search(f"{message} {plan.standalone_query}")),
        )
    return Routed(
        plan.intent,
        "recent",
        hits=[entity_as_hit(e) for e in recent],
        overview=overview_path(organisation.org_id if organisation else None),
    )


async def _routed_in_register(
    session, plan: Plan, message: str, vector: list[float], settings: Rag
) -> Routed | None:
    """The answer from what the register itself knows, or ``None`` for plain retrieval."""
    routed = await _combined(session, plan, message, vector)
    if routed is not None:
        return routed

    if plan.intent in ("lookup", "similar", "compare", "evaluative") and plan.entities:
        routed = await _about_named_publications(session, plan, vector)
        if routed is not None:
            return routed
        # nothing resolved: a lookup becomes the topic search below, the rest general retrieval

    if plan.intent == "organisation" and (plan.entities or plan.organisation):
        routed = await _about_organisation(session, plan)
        if routed is not None:
            return routed

    if plan.intent in ("search", "lookup"):
        return await _searched(session, plan, vector, settings)
    return None


async def _combined(session, plan: Plan, message: str, vector: list[float]) -> Routed | None:
    against_a_law = plan.intent == "evaluative" and _NAMES_A_LAW_RE.search(message)
    if not plan.entities or not (plan.intent == "general" or against_a_law):
        return None
    hit = await _named_publication(session, plan, vector)
    if hit is None:
        return None
    record = await run_in_threadpool(_record, session, hit)
    own = await run_in_threadpool(own_chunks, session, "publication", hit.entity_id, vector)
    question = _without_names(plan.standalone_query, plan.entities)
    question_vector = vector if question == plan.standalone_query else await embed_query(question)
    chunks = await retrieve(question, [], query_vector=question_vector, session=session)
    named = await run_in_threadpool(_naming_the_algorithm, session, hit.title)
    chunks = [*named, *(c for c in chunks if c not in named)]
    framework = [c for c in chunks if source_key(c) != source_key(record)]
    return Routed(
        plan.intent,
        "combined",
        hits=[record, *own[:_LOOKUP_CHUNKS], *framework],
        preamble=_evaluative_preamble(hit) if against_a_law else None,
    )


async def _about_named_publications(session, plan: Plan, vector: list[float]) -> Routed | None:
    resolved = await _resolve_mentions(session, plan, vector, "publication")
    ambiguous = next((r for _, r in resolved if r.status == "ambiguous"), None)
    if ambiguous is not None:
        candidates = list(ambiguous.candidates)
        return Routed(
            plan.intent,
            "default",
            hits=[entity_as_hit(c) for c in candidates],
            fixed_answer=ambiguity_answer(candidates),
        )
    found = [(m, r.hit) for m, r in resolved if r.hit is not None]
    missing = [m for m, r in resolved if r.hit is None]

    if plan.intent == "compare" and len(found) >= 2:
        records = [await run_in_threadpool(_record, session, hit) for _, hit in found[:2]]
        return Routed(plan.intent, "compare", hits=records)

    if not found:
        return None
    _, hit = found[0]
    if plan.intent == "similar":
        all_similar = await run_in_threadpool(similar_publications, session, hit.entity_id)
        similar = [s for s in all_similar if s.entity_id != hit.entity_id]
        return Routed(
            plan.intent,
            "similar",
            hits=[entity_as_hit(hit), *[entity_as_hit(s) for s in similar]],
        )
    own = await run_in_threadpool(own_chunks, session, "publication", hit.entity_id, vector)
    if plan.intent == "evaluative":
        own = [c for c in own if c.field in _EVALUATIVE_FIELDS] or own
        return Routed(
            plan.intent,
            "evaluative",
            hits=[entity_as_hit(hit), *own[:_LOOKUP_CHUNKS]],
            preamble=_evaluative_preamble(hit),
        )
    record = await run_in_threadpool(_record, session, hit)
    preamble = (
        _NOT_FOUND.format(mention=missing[0]) if plan.intent == "compare" and missing else None
    )
    return Routed(plan.intent, "lookup", hits=[record, *own[:_LOOKUP_CHUNKS]], preamble=preamble)


async def _about_organisation(session, plan: Plan) -> Routed | None:
    mention = plan.organisation or plan.entities[0]
    named = await run_in_threadpool(resolve_organisation, session, mention)
    repository = RagEntityRepository(session)
    page = None
    if named.match is not None:
        page = await run_in_threadpool(repository.get, "organisation", named.match.code)
    elif not named.candidates:
        # Een naam die in geen naamkolom staat kan de pagina toch noemen.
        mention_vector = await embed_query(mention)
        found = await run_in_threadpool(
            resolve, session, mention, mention_vector, entity_type="organisation"
        )
        page = found.hit
    if page is not None:
        publications = await run_in_threadpool(
            repository.publications_of, page.organisation_code or page.entity_id
        )
        return Routed(
            plan.intent,
            "organisation",
            hits=[entity_as_hit(page), *[entity_as_hit(p) for p in publications]],
        )
    # Niet elke publicerende organisatie heeft een pagina in de index; de zoekfunctie
    # van het register kent haar algoritmes wel.
    if named.match is not None or named.candidates:
        scoped: Plan = replace(plan, organisation=mention)
        return await _filtered(scoped)
    return None


async def _searched(session, plan: Plan, vector: list[float], settings: Rag) -> Routed | None:
    organisation, stop = await _organisation_scope(session, plan)
    if stop is not None:
        return stop
    entities = await run_in_threadpool(
        RagEntityRepository(session).search,
        vector,
        plan.standalone_query,
        entity_type="publication",
        organisation_code=organisation.code if organisation else None,
        limit=settings.entity_top_k,
    )
    if not entities:
        return None
    overview = overview_path(organisation.org_id if organisation else None)
    if plan.intent == "search":
        cards = [entity_as_hit(entity) for entity in entities]
        # Een kaart draagt naam, doel en status -- niet de veldteksten.
        # Een vraag die een algoritme aanwijst op wat het dóét ("welk
        # algoritme stuurt meldingen onder 40% zekerheid naar een mens")
        # staat in zo'n veld, en die publicatie haalt de kaartenlijst dan
        # niet. Of de planner dit 'search' of 'lookup' noemt is voor de
        # bezoeker willekeurig; alleen lookup vulde aan, en daarmee hing
        # het antwoord af van die keuze.
        seen = {source_key(hit) for hit in cards}
        chunks = await retrieve(plan.standalone_query, [], query_vector=vector, session=session)
        extra = [
            chunk
            for chunk in chunks
            if chunk.source_type == "publication" and source_key(chunk) not in seen
        ]
        return Routed(
            plan.intent, "search", hits=[*cards, *extra[:_SEARCH_EXTRA_CHUNKS]], overview=overview
        )
    # Een lookup zonder gevonden naam vraagt naar inhoud ("welk algoritme
    # verdeelt het gebied in vakken", "hoe grijpt een mens in bij X"). Kaarten
    # noemen alleen doel en status; het antwoord staat in de veldteksten, dus
    # gaan beide mee.
    chunks = await retrieve(plan.standalone_query, [], query_vector=vector, session=session)
    own = [chunk for chunk in chunks if chunk.source_type == "publication"]
    return Routed(
        plan.intent,
        "default",
        hits=[entity_as_hit(e) for e in entities[:_TOPIC_CARDS]] + own[:_TOPIC_CHUNKS],
        overview=overview,
    )
