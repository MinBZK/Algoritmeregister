# Define any fixtures or OS variables here
import json
import os

import pytest
from sqlalchemy.orm import Session

from app.db import engine

MOCK_LARS_CODE = "00000000"

# Force-disable Keycloak auth for the test session regardless of the developer's
# local .env. Mirrors the pipeline's ENABLE_AUTH=False (gitlab-templates/test.gitlab-ci.yml)
# so `make test` succeeds whether .env has enable_auth=True or False. Must run
# before any `from app...` import so pydantic-settings picks up the override
# (os.environ has higher priority than .env in BaseSettings).
os.environ["ENABLE_AUTH"] = "False"

os.environ["RETRACT_PREVIEW_TIME"] = "1"

# As in the pipeline: a local credential would make publishing call the live gateway.
os.environ["BIGO_CLIENT_ID"] = ""


@pytest.fixture
def mock_json_dump(monkeypatch):
    def mock_dump(obj, file, *args, **kwargs):
        return "hello"

    monkeypatch.setattr(json, "dump", mock_dump)


# Every slug the AK tests create starts with one of these. No page in the real
# corpus does -- checked against the imported 250.
AK_TEST_SLUG_PREFIXES = ("test-", "sitemap-", "cms-", "prune-", "resolve-")


def delete_ak_test_pages(session) -> None:
    """Remove only the AK pages and glossary terms a test created.

    The teardowns used to run a bare ``DELETE FROM ak_page``, which also wiped
    the 250 real pages in a developer's database. Nothing warned about it: the
    CMS simply showed an empty tree afterwards, which reads as a bug in the CMS
    rather than as a side effect of running the tests. There is no importer to
    put them back, so this matters more than it used to.

    Deleting by slug prefix keeps the cascade behaviour that matters (revisions,
    term assignments, relations, sources, exceptions and redirects all go with
    the page) while leaving real content alone.
    """
    from sqlalchemy import delete, or_

    from app import models

    session.execute(
        delete(models.AkPage).where(
            or_(*(models.AkPage.slug.startswith(prefix) for prefix in AK_TEST_SLUG_PREFIXES))
        )
    )

    # Glossary terms are not pages, so the cascade above never reaches them. A
    # teardown that dies mid-way used to leave one behind, and the public
    # /algoritmekader/glossary endpoint serves the whole table -- so the stray
    # term shows up in a developer's woordenlijst. No real term starts with
    # "Test " (checked against the imported 95).
    session.execute(
        delete(models.AkGlossaryTerm).where(models.AkGlossaryTerm.term.startswith("Test "))
    )


# Every group_key the AR content tests create starts with this. No group in
# the real, migrated corpus does.
AR_TEST_GROUP_PREFIXES = ("test-ar-",)


def delete_ar_test_groups(session) -> None:
    """Remove only the ar_content_group rows a test created.

    Same reasoning as ``delete_ak_test_pages``: a bare ``DELETE FROM
    ar_content_group`` would also wipe whatever ``import_ar_content.py``
    loaded for local dev. Deleting by ``group_key`` prefix keeps the cascade
    behaviour that matters (fields and their revisions go with the group)
    while leaving real content alone.

    Publishing an AR field also indexes it into rag_chunk (see
    ``ar_content.publish_revision``), so the matching group_keys are cleared
    from there too -- otherwise a stray row survives every test run.
    """
    from sqlalchemy import delete, or_, select

    from app import models
    from app.services.rag.indexer import remove_source

    group_key_filter = or_(
        *(models.ArContentGroup.group_key.startswith(prefix) for prefix in AR_TEST_GROUP_PREFIXES)
    )
    group_keys = (
        session.execute(select(models.ArContentGroup.group_key).where(group_key_filter))
        .scalars()
        .all()
    )

    session.execute(delete(models.ArContentGroup).where(group_key_filter))

    for group_key in group_keys:
        remove_source("ar_content", group_key)


@pytest.fixture
def rollback_db():
    """A Session whose writes never reach the database.

    Tests that need a known-empty table must NOT delete rows through ``get_db()``: it
    resolves to whatever ``POSTGRES_*`` points at, which for a developer is their own
    dev database, so a committing test silently destroys real data. Binding the Session
    to an outer transaction that is always rolled back keeps ``commit()`` usable inside
    the test (it releases a savepoint) while leaving the database untouched.
    """
    connection = engine.connect()
    transaction = connection.begin()
    session = Session(bind=connection, join_transaction_mode="create_savepoint")
    try:
        yield session
    finally:
        session.close()
        transaction.rollback()
        connection.close()
