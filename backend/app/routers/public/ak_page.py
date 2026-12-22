import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from sqlalchemy.orm import Session

from app import schemas
from app.controllers import ak_page as ak_page_controller
from app.crud.ak_page import AkPageRepository
from app.domain.ak_content import AkPageType, AkTaxonomyType
from app.middleware.middleware import get_db
from app.public_rate_limiter import public_limiter
from app.services.ak_search import search_ak

router = APIRouter()


@router.get("/algoritmekader/navigation", response_model=list[schemas.AkPageTreeNode])
def get_ak_navigation(db: Annotated[Session, Depends(get_db)]):
    return AkPageRepository(db).get_navigation_tree()


@router.get("/algoritmekader/glossary", response_model=list[schemas.AkGlossaryTermOut])
def get_ak_glossary(db: Annotated[Session, Depends(get_db)]):
    return ak_page_controller.get_glossary(db)


@router.get("/algoritmekader/glossary/page", response_model=schemas.AkGlossaryPageOut)
def get_ak_glossary_page(db: Annotated[Session, Depends(get_db)]):
    return ak_page_controller.get_glossary_page(db)


@router.get("/algoritmekader/export", response_model=schemas.AkExport)
@public_limiter.limit("3/minute")
def get_ak_export(request: Request, db: Annotated[Session, Depends(get_db)]):
    """All published Algoritmekader content in one document, for seeding a
    local installation with ``scripts/import_ak_content.py``.
    """
    return AkPageRepository(db).get_export()


SearchText = Annotated[str, Query(min_length=2, max_length=200)]


@router.get("/algoritmekader/search", response_model=schemas.AkSearchResponse)
@public_limiter.limit("30/minute")
async def search_ak_pages(
    request: Request,
    db: Annotated[Session, Depends(get_db)],
    q: SearchText,
):
    results, semantic = await search_ak(db, q)
    return schemas.AkSearchResponse(
        results=[schemas.AkSearchResult.model_validate(result) for result in results],
        semantic=semantic,
    )


@router.get("/algoritmekader/search/suggestions", response_model=list[schemas.AkSearchSuggestion])
def get_ak_search_suggestions(db: Annotated[Session, Depends(get_db)], q: SearchText):
    return AkPageRepository(db).search_titles(q)


# "pages" (plural) — deliberately a different literal first segment than
# "page/{path:path}" below, not just a different route registered earlier:
# that route's `{path:path}` converter greedily matches everything after
# "page/", including slashes, so any new route nested under "page/" would
# depend on registration order to avoid being swallowed by it. A distinct
# prefix sidesteps that risk entirely (brok 3.4).
@router.get("/algoritmekader/pages", response_model=list[schemas.AkRelatedPageOut])
def get_ak_related_pages(
    db: Annotated[Session, Depends(get_db)],
    page_type: AkPageType,
    taxonomy_type: AkTaxonomyType | None = None,
    taxonomy_value: str | None = None,
    relation_target_path: str | None = None,
):
    return AkPageRepository(db).get_related_pages(
        page_type,
        taxonomy_type=taxonomy_type,
        taxonomy_value=taxonomy_value,
        relation_target_path=relation_target_path,
    )


@router.get(
    "/algoritmekader/pages/{page_id}/related", response_model=list[schemas.AkRelatedPageOut]
)
def get_ak_page_related(
    db: Annotated[Session, Depends(get_db)], page_id: int, relation_type: AkPageType
):
    return AkPageRepository(db).get_relations_from_resolved(page_id, relation_type)


@router.get("/algoritmekader/page/{path:path}", response_model=schemas.AkPageWithContent)
def get_ak_page(
    db: Annotated[Session, Depends(get_db)],
    path: str,
    response: Response,
    voorbeeld: str | None = None,
):
    """A published page by its current path, falling back to old URLs.

    The order is deliberate and must not be swapped: **the live page wins over
    a redirect.** A path can be reused -- page X moves away from ``/a/b`` and
    leaves a redirect behind, then page Y is later created at ``/a/b``. Looking
    the redirect up first would quietly shadow Y with X, making an existing page
    unreachable with no error anywhere to explain it.

    Redirects come from the migration (all 249 old MkDocs URLs) and from every
    CMS move or rename since (brok 4.5), which writes one per changed path --
    for a whole subtree, not just the page that was dragged.

    ``voorbeeld`` is a CMS preview token ("Voorbeeld op website"). With one,
    only the snapshot is served -- no redirect fallback, and an invalid or
    expired token is a 404 rather than the live page, so an editor never
    mistakes the published text for their own.
    """
    repo = AkPageRepository(db)
    requested = f"/{path}"

    if voorbeeld is not None:
        preview = repo.get_page_with_preview(
            voorbeeld, requested, datetime.datetime.now(datetime.UTC)
        )
        if preview is None:
            raise HTTPException(status_code=404, detail="Preview not found or expired")
        response.headers["Cache-Control"] = "no-store"
        response.headers["X-Robots-Tag"] = "noindex, nofollow"
        return preview

    page = repo.get_page_with_content(requested)
    if page is not None:
        return page

    redirected = repo.get_page_by_redirect(requested)
    if redirected is not None:
        return redirected

    raise HTTPException(status_code=404, detail="Page not found")
