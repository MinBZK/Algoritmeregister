import asyncio

import pytest
from fastapi.testclient import TestClient
from fastapi_cache import FastAPICache

from app.main import app, startup

client = TestClient(app)

RELEASE_NOTES = "Footer: Release-notes"
VRAGEN = "Footer: Vragen"


@pytest.fixture(autouse=True)
def cache_backend():
    """``get_all_content`` is ``@cache``-decorated, which asserts the backend
    is initialised. Reuse the app's own ``startup()`` so the test runs against
    the production key builder rather than a stand-in.
    """
    FastAPICache.reset()
    asyncio.run(startup())
    yield
    FastAPICache.reset()


def content(**params) -> dict[str, dict[str, str]]:
    response = client.get("api/static-content", params=params)
    assert response.status_code == 200
    return response.json()["nl"]


def test_get_all_content():
    response = client.get("api/static-content")
    assert response.status_code == 200


def test_groups_narrows_to_the_requested_group():
    everything = content()
    if RELEASE_NOTES not in everything:
        pytest.skip(f"{RELEASE_NOTES!r} is not published in this database")

    only = content(groups=[RELEASE_NOTES])
    assert list(only) == [RELEASE_NOTES]
    # Narrowing must not alter the bodies, only which groups come back.
    assert only[RELEASE_NOTES] == everything[RELEASE_NOTES]


def test_exclude_groups_drops_exactly_those_groups():
    """The frontend excludes the page-only groups from the tree it embeds in
    every server-rendered page, so the remainder has to be untouched.
    """
    everything = content()
    lean = content(exclude_groups=[RELEASE_NOTES, VRAGEN])

    assert set(everything) - set(lean) <= {RELEASE_NOTES, VRAGEN}
    assert not set(lean) & {RELEASE_NOTES, VRAGEN}
    assert lean == {
        group: fields
        for group, fields in everything.items()
        if group not in (RELEASE_NOTES, VRAGEN)
    }


def test_unknown_group_names_are_not_an_error():
    assert content(groups=["Does Not Exist"]) == {}
    assert content(exclude_groups=["Does Not Exist"]) == content()


@pytest.mark.critical
def test_a_published_change_is_visible_on_the_next_request():
    """This endpoint is deliberately not cached.

    It used to be, for 1 hour. The measured saving was ~3 ms on the request
    the frontend actually makes, and the price was that prd runs two backend
    replicas with a cache each: ``clear_static_content_cache()`` could only
    clear the pod that handled the CMS publish, so an editor's text went live
    on roughly half of all requests until the TTL ran out on the other.
    """
    from sqlalchemy import select

    from app import models
    from app.middleware.middleware import get_db

    db = next(get_db())
    revision = db.execute(
        select(models.ArContentRevision)
        .join(
            models.ArContentField,
            models.ArContentField.published_revision_id == models.ArContentRevision.id,
        )
        .limit(1)
    ).scalar_one_or_none()
    if revision is None:
        pytest.skip("no published AR content in this database")

    original = revision.body
    try:
        client.get("api/static-content")  # warm anything that might cache

        revision.body = f"{original}<!-- edited -->"
        db.commit()

        bodies = [body for groups in content().values() for body in groups.values()]
        assert any(b.endswith("<!-- edited -->") for b in bodies)
    finally:
        revision.body = original
        db.commit()
        db.close()


@pytest.mark.critical
def test_static_content_does_not_populate_the_response_cache():
    """The guard for the regression this endpoint caused: cache keys include
    query parameters, and ``groups``/``exclude_groups`` are free-form, so every
    distinct value minted a fresh 112 kB entry that nothing ever reclaimed.
    """
    backend = FastAPICache.get_backend()
    backend._store.clear()  # ty:ignore[unresolved-attribute]

    for i in range(25):
        assert (
            client.get("api/static-content", params={"exclude_groups": f"junk-{i}"}).status_code
            == 200
        )

    assert backend._store == {}  # ty:ignore[unresolved-attribute]
