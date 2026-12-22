from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app import controllers
from app.core.settings import StaticContentSettings
from app.middleware.middleware import get_db

router = APIRouter()

static_content_settings = StaticContentSettings()


def _has_nul(values: list[str] | None) -> bool:
    # A NUL byte (e.g. ``?groups=%00``) reaches psycopg2 as a bound parameter and
    # raises "A string literal cannot contain NUL (0x00) characters" -- an
    # unhandled 500. No real group key contains one, so reject it as a 422.
    return bool(values) and any("\x00" in value for value in values)


class StaticContentJson(BaseModel):
    """
    Content in dictionary format: lang { group { field { key, label } }}
    """

    nl: dict[str, dict[str, str]]


@router.get(static_content_settings.get_url, response_model=StaticContentJson)
def get_all_content(
    db: Annotated[Session, Depends(get_db)],
    groups: Annotated[list[str] | None, Query()] = None,
    exclude_groups: Annotated[list[str] | None, Query()] = None,
):
    """
    Fetch all content from the Algoritmeregister CMS (``ar_content_*``
    tables).

    The frontend renders this server-side on every page and embeds the result
    in that page's payload, so it asks for only the groups the page can reach:
    ``groups`` narrows to those group keys, ``exclude_groups`` drops them.
    Omit both for the whole tree.

    Deliberately not cached. It was, for an hour per parameter combination,
    which bought ~3 ms on the request the frontend makes and cost two things:
    prd runs two replicas with an in-process cache each, so a CMS publish
    could only invalidate the pod that served it -- the other kept serving the
    old text until its TTL ran out -- and the cache key included the free-form
    ``groups``/``exclude_groups``, so any caller varying them grew the cache
    without bound. One indexed three-table join over ~26 groups is cheap
    enough to just run.
    """
    if _has_nul(groups) or _has_nul(exclude_groups):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "INVALID_GROUP")
    return controllers.ar_content.get_published_content_tree(
        db, groups=groups, exclude_groups=exclude_groups
    )
