"""CMS editing of AK row data (story 1257): a page's taxonomy terms and
relations, and the glossary. ``rollback_db`` throughout -- the controllers
commit, and a developer's real terms must survive the run.
"""

import asyncio
import importlib.util
import subprocess
import sys
from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi import BackgroundTasks, HTTPException
from fastapi.testclient import TestClient
from pydantic import ValidationError
from sqlalchemy import select

from alembic.operations import Operations
from alembic.runtime.migration import MigrationContext
from app import models, schemas
from app.bootstrap.app import api as aanleverapi
from app.controllers import ak_page as ak_page_controller
from app.crud.ak_page import AkPageRepository
from app.domain.ak_content import (
    AkPageType,
    AkTaxonomyType,
    derive_child_page_type,
    wetgeving_from_urn,
)
from app.main import app
from app.middleware.middleware import get_db
from app.services import ak_glossary_markup


@pytest.fixture
def repo(rollback_db):
    return AkPageRepository(rollback_db)


def _page(
    repo: AkPageRepository, slug: str, page_type: AkPageType, *, urn: str | None = None
) -> schemas.AkPageDB:
    page, _ = repo.upsert_page(schemas.AkPageIn(slug=slug, page_type=page_type, urn=urn))
    revision, _ = repo.upsert_revision_if_changed(
        page.id,
        schemas.AkPageRevisionUpdatable(title=slug, body=f"# {slug}"),
        edited_by="test",
    )
    repo.publish_page(page.id, revision.id)
    return page


def _term(repo: AkPageRepository, slug: str, axis: AkTaxonomyType) -> schemas.AkTaxonomyTermDB:
    return repo.add_term(schemas.AkTaxonomyTermIn(slug=slug, label=slug, taxonomy_type=axis))


class TestWetgevingFromUrn:
    @pytest.mark.critical
    def test_vereiste_urn_prefix_names_the_law(self):
        assert wetgeving_from_urn(AkPageType.VEREISTE, "urn:nl:ak:ver:aia-03") == "AI-verordening"
        assert wetgeving_from_urn(AkPageType.VEREISTE, "urn:nl:ak:ver:avg-10") == (
            "Algemene Verordening Gegevensbescherming"
        )

    def test_maatregel_prefix_is_a_lifecycle_phase_not_a_law(self):
        assert wetgeving_from_urn(AkPageType.MAATREGEL, "urn:nl:ak:mtr:dat-01") is None

    def test_missing_or_unknown_code_has_no_law(self):
        assert wetgeving_from_urn(AkPageType.VEREISTE, None) is None
        assert wetgeving_from_urn(AkPageType.VEREISTE, "urn:nl:ak:ver:xyz-01") is None

    def test_related_pages_rows_carry_the_wetgeving(self, repo):
        _page(repo, "test-wet-row", AkPageType.VEREISTE, urn="urn:nl:ak:ver:grw-test-wet-row")

        rows = repo.get_related_pages(AkPageType.VEREISTE)

        row = next(r for r in rows if r.path == "/test-wet-row")
        assert row.wetgeving == "Grondwet"


class TestClassification:
    def test_reports_axes_and_relation_types_for_the_page_type(self, repo, rollback_db):
        page = _page(repo, "test-cls-hulpmiddel", AkPageType.HULPMIDDEL)

        result = ak_page_controller.get_classification(rollback_db, page.id)

        assert AkTaxonomyType.CATEGORIE in result.axes
        assert AkTaxonomyType.RISICOGROEP not in result.axes
        assert result.relation_types == [AkPageType.MAATREGEL, AkPageType.VEREISTE]

    @pytest.mark.critical
    def test_replacing_terms_adds_and_removes(self, repo, rollback_db):
        page = _page(repo, "test-cls-replace", AkPageType.VEREISTE)
        keep = _term(repo, "test-cls-keep", AkTaxonomyType.ROL)
        drop = _term(repo, "test-cls-drop", AkTaxonomyType.ROL)
        add = _term(repo, "test-cls-add", AkTaxonomyType.LEVENSCYCLUS)
        repo.assign_term(page.id, keep.id)
        repo.assign_term(page.id, drop.id)

        result = ak_page_controller.update_terms(
            rollback_db, page.id, schemas.AkPageTermsIn(term_ids=[keep.id, add.id])
        )

        assert set(result.term_ids) == {keep.id, add.id}
        row = next(r for r in repo.get_related_pages(AkPageType.VEREISTE) if r.id == page.id)
        assert row.rol == ["test-cls-keep"]
        assert row.levenscyclus == ["test-cls-add"]
        assert page.id in repo.get_cms_owned_page_ids()

    def test_a_term_from_an_axis_the_page_type_lacks_is_refused(self, repo, rollback_db):
        page = _page(repo, "test-cls-axis", AkPageType.MAATREGEL)
        ai_act = _term(repo, "test-cls-ai", AkTaxonomyType.RISICOGROEP)

        with pytest.raises(HTTPException) as exc:
            ak_page_controller.update_terms(
                rollback_db, page.id, schemas.AkPageTermsIn(term_ids=[ai_act.id])
            )

        assert exc.value.status_code == 422
        assert exc.value.detail == "AK_TERM_AXIS_NOT_ALLOWED"

    def test_an_unknown_term_is_refused(self, repo, rollback_db):
        page = _page(repo, "test-cls-unknown", AkPageType.VEREISTE)

        with pytest.raises(HTTPException) as exc:
            ak_page_controller.update_terms(
                rollback_db, page.id, schemas.AkPageTermsIn(term_ids=[999999999])
            )

        assert exc.value.status_code == 422

    def test_an_ordinary_page_cannot_be_classified(self, repo, rollback_db):
        page = _page(repo, "test-cls-plain", AkPageType.PAGE)

        with pytest.raises(HTTPException) as exc:
            ak_page_controller.update_terms(
                rollback_db, page.id, schemas.AkPageTermsIn(term_ids=[])
            )

        assert exc.value.status_code == 422

    def test_replacing_relations(self, repo, rollback_db):
        maatregel = _page(repo, "test-cls-mtr", AkPageType.MAATREGEL)
        old = _page(repo, "test-cls-ver-old", AkPageType.VEREISTE)
        new = _page(repo, "test-cls-ver-new", AkPageType.VEREISTE)
        repo.add_relation(maatregel.id, old.id, AkPageType.VEREISTE)

        result = ak_page_controller.update_relations(
            rollback_db,
            maatregel.id,
            schemas.AkPageRelationsIn(relation_type=AkPageType.VEREISTE, to_page_ids=[new.id]),
        )

        assert result.relations == {AkPageType.VEREISTE: [new.id]}
        scoped = repo.get_related_pages(AkPageType.MAATREGEL, relation_target_path=new.path)
        assert [r.id for r in scoped] == [maatregel.id]

    def test_a_relation_to_the_wrong_page_type_is_refused(self, repo, rollback_db):
        maatregel = _page(repo, "test-cls-mtr-bad", AkPageType.MAATREGEL)
        other = _page(repo, "test-cls-other-mtr", AkPageType.MAATREGEL)

        with pytest.raises(HTTPException) as exc:
            ak_page_controller.update_relations(
                rollback_db,
                maatregel.id,
                schemas.AkPageRelationsIn(
                    relation_type=AkPageType.VEREISTE, to_page_ids=[other.id]
                ),
            )

        assert exc.value.detail == "AK_RELATION_TARGET_INVALID"

    def test_a_relation_type_the_page_type_lacks_is_refused(self, repo, rollback_db):
        vereiste = _page(repo, "test-cls-ver-rel", AkPageType.VEREISTE)

        with pytest.raises(HTTPException) as exc:
            ak_page_controller.update_relations(
                rollback_db,
                vereiste.id,
                schemas.AkPageRelationsIn(relation_type=AkPageType.MAATREGEL, to_page_ids=[]),
            )

        assert exc.value.detail == "AK_RELATION_TYPE_NOT_ALLOWED"


class TestNewPageType:
    def test_a_new_child_of_the_vereisten_overview_is_a_vereiste(self, repo, rollback_db):
        overview, _ = repo.upsert_page(
            schemas.AkPageIn(slug="test-cls-overview", page_type=AkPageType.SECTION)
        )
        repo.upsert_page(
            schemas.AkPageIn(
                slug="test-cls-existing", page_type=AkPageType.VEREISTE, parent_id=overview.id
            )
        )

        created = ak_page_controller.create_page(
            rollback_db, schemas.AkPageCreateIn(parent_id=overview.id, title="Nieuwe vereiste")
        )

        assert created.page_type == AkPageType.VEREISTE
        assert created.in_navigation is False

    def test_a_child_of_a_mixed_or_empty_section_stays_a_page(self, repo, rollback_db):
        empty, _ = repo.upsert_page(
            schemas.AkPageIn(slug="test-cls-empty-section", page_type=AkPageType.SECTION)
        )

        created = ak_page_controller.create_page(
            rollback_db, schemas.AkPageCreateIn(parent_id=empty.id, title="Gewone pagina")
        )

        assert created.page_type == AkPageType.PAGE
        assert created.in_navigation is True

    def test_cms_tree_says_what_a_new_child_becomes(self, repo):
        overview, _ = repo.upsert_page(
            schemas.AkPageIn(slug="test-cls-tree-overview", page_type=AkPageType.SECTION)
        )
        item, _ = repo.upsert_page(
            schemas.AkPageIn(
                slug="test-cls-tree-item", page_type=AkPageType.MAATREGEL, parent_id=overview.id
            )
        )
        empty, _ = repo.upsert_page(
            schemas.AkPageIn(slug="test-cls-tree-empty", page_type=AkPageType.SECTION)
        )

        child_types = {node.id: node.child_type for node in repo.get_cms_tree()}

        assert child_types[overview.id] == AkPageType.MAATREGEL
        assert child_types[item.id] == AkPageType.MAATREGEL
        assert child_types[empty.id] == AkPageType.PAGE


class TestDeriveChildPageType:
    @pytest.mark.critical
    @pytest.mark.parametrize(
        ("parent_type", "sibling_types", "expected"),
        [
            (AkPageType.SECTION, {AkPageType.VEREISTE}, AkPageType.VEREISTE),
            (AkPageType.SECTION, {AkPageType.HULPMIDDEL}, AkPageType.HULPMIDDEL),
            (AkPageType.SECTION, {AkPageType.MAATREGEL, AkPageType.PAGE}, AkPageType.PAGE),
            (AkPageType.SECTION, {AkPageType.PAGE}, AkPageType.PAGE),
            (AkPageType.SECTION, set(), AkPageType.PAGE),
            (None, {AkPageType.SECTION}, AkPageType.PAGE),
            (AkPageType.PAGE, {AkPageType.VEREISTE}, AkPageType.PAGE),
            (AkPageType.MAATREGEL, set(), AkPageType.MAATREGEL),
        ],
    )
    def test_rule(self, parent_type, sibling_types, expected):
        assert derive_child_page_type(parent_type, sibling_types) == expected


def _host(repo: AkPageRepository, slug: str, body: str, *, publish: bool = True) -> int:
    page, _ = repo.upsert_page(schemas.AkPageIn(slug=slug, page_type=AkPageType.PAGE))
    revision, _ = repo.upsert_revision_if_changed(
        page.id, schemas.AkPageRevisionUpdatable(title=slug, body=body), edited_by="test"
    )
    if publish:
        repo.publish_page(page.id, revision.id)
    return page.id


def _block(config: str) -> str:
    return f"<div class=\"ak-list-block\" data-config='{config}'></div>"


class TestTables:
    def test_lists_every_list_table_on_published_pages_with_its_scope(self, repo, rollback_db):
        host = _host(
            repo,
            "test-cls-tables-host",
            "\n\n".join(
                [
                    _block('{"pageType": "VEREISTE", "hiddenColumns": []}'),
                    _block(
                        '{"pageType": "MAATREGEL", "hiddenColumns": [], "scope": {"kind": '
                        '"taxonomy", "taxonomyType": "ONDERWERP", "value": "test-cls-data"}}'
                    ),
                    _block(
                        '{"pageType": "HULPMIDDEL", "hiddenColumns": [], "scope": {"kind": '
                        '"relation", "targetPath": "/test-cls-target"}}'
                    ),
                    _block("{not json"),
                    _block('{"pageType": "SECTION", "hiddenColumns": []}'),
                ]
            ),
        )
        _host(repo, "test-cls-tables-draft", _block('{"pageType": "VEREISTE"}'), publish=False)

        tables = [
            t
            for t in ak_page_controller.get_tables(rollback_db)
            if t.page_path.startswith("/test-")
        ]

        assert [(t.page_id, t.page_type, t.scope_kind) for t in tables] == [
            (host, AkPageType.VEREISTE, "none"),
            (host, AkPageType.MAATREGEL, "taxonomy"),
            (host, AkPageType.HULPMIDDEL, "relation"),
        ]
        assert tables[1].taxonomy_type == AkTaxonomyType.ONDERWERP
        assert tables[1].taxonomy_value == "test-cls-data"
        assert tables[2].relation_target_path == "/test-cls-target"


class TestPageTypeChange:
    def test_preview_lists_what_the_new_type_cannot_keep(self, repo, rollback_db):
        vereiste = _page(repo, "test-cls-type-ver", AkPageType.VEREISTE, urn="urn:nl:ak:ver:aia-t1")
        maatregel = _page(repo, "test-cls-type-mtr", AkPageType.MAATREGEL)
        hulpmiddel = _page(repo, "test-cls-type-hlp", AkPageType.HULPMIDDEL)
        rol = _term(repo, "test-cls-type-rol", AkTaxonomyType.ROL)
        risico = _term(repo, "test-cls-type-risico", AkTaxonomyType.RISICOGROEP)
        repo.replace_terms(vereiste.id, {rol.id, risico.id})
        repo.add_relation(maatregel.id, vereiste.id, AkPageType.VEREISTE)
        repo.add_relation(hulpmiddel.id, vereiste.id, AkPageType.VEREISTE)

        preview = ak_page_controller.preview_type_change(
            rollback_db, vereiste.id, AkPageType.MAATREGEL
        )

        assert preview.is_published is True
        assert [t.id for t in preview.removed_terms] == [risico.id]
        assert [p.page_id for p in preview.removed_incoming] == [maatregel.id]
        assert [p.page_id for p in preview.kept_incoming] == [hulpmiddel.id]
        assert preview.urn_cleared == "urn:nl:ak:ver:aia-t1"
        assert preview.in_navigation_after is False

    @pytest.mark.critical
    def test_change_applies_the_preview(self, repo, rollback_db, monkeypatch):
        monkeypatch.setattr(ak_page_controller, "schedule_rag_index", lambda *args, **kw: None)
        vereiste = _page(
            repo, "test-cls-apply-ver", AkPageType.VEREISTE, urn="urn:nl:ak:ver:aia-t2"
        )
        maatregel = _page(repo, "test-cls-apply-mtr", AkPageType.MAATREGEL)
        hulpmiddel = _page(repo, "test-cls-apply-hlp", AkPageType.HULPMIDDEL)
        rol = _term(repo, "test-cls-apply-rol", AkTaxonomyType.ROL)
        risico = _term(repo, "test-cls-apply-risico", AkTaxonomyType.RISICOGROEP)
        repo.replace_terms(vereiste.id, {rol.id, risico.id})
        repo.add_relation(maatregel.id, vereiste.id, AkPageType.VEREISTE)
        repo.add_relation(hulpmiddel.id, vereiste.id, AkPageType.VEREISTE)

        ak_page_controller.change_page_type(
            rollback_db,
            vereiste.id,
            schemas.AkPageTypeIn(page_type=AkPageType.MAATREGEL),
            BackgroundTasks(),
        )

        page = repo.get_page_for_editing(vereiste.id)
        assert page is not None
        assert page.page_type == AkPageType.MAATREGEL
        assert page.urn is None
        assert page.cms_owned is True
        assert {t.id for t in repo.get_terms_for_page(vereiste.id)} == {rol.id}
        assert repo.get_relations_from(maatregel.id) == []
        assert [r.relation_type for r in repo.get_relations_from(hulpmiddel.id)] == [
            AkPageType.MAATREGEL
        ]

    def test_an_item_becoming_a_page_returns_to_the_navigation(self, repo, rollback_db):
        maatregel = _page(repo, "test-cls-to-page", AkPageType.MAATREGEL)

        ak_page_controller.change_page_type(
            rollback_db,
            maatregel.id,
            schemas.AkPageTypeIn(page_type=AkPageType.PAGE),
            BackgroundTasks(),
        )

        page = repo.get_page_for_editing(maatregel.id)
        assert page is not None
        assert page.page_type == AkPageType.PAGE
        assert page.in_navigation is True

    @pytest.mark.critical
    def test_metadata_save_changes_the_type_with_the_rest(self, repo, rollback_db):
        vereiste = _page(repo, "test-cls-meta-ver", AkPageType.VEREISTE, urn="urn:nl:ak:ver:aia-t3")

        ak_page_controller.update_page_metadata(
            rollback_db,
            vereiste.id,
            schemas.AkPageMetadataIn(
                slug=vereiste.slug,
                urn="urn:nl:ak:ver:aia-t3",
                in_navigation=False,
                hide_toc=True,
                page_type=AkPageType.MAATREGEL,
            ),
        )

        page = repo.get_page_for_editing(vereiste.id)
        assert page is not None
        assert page.page_type == AkPageType.MAATREGEL
        assert page.hide_toc is True
        assert page.urn is None

    @pytest.mark.critical
    def test_a_refused_metadata_save_leaves_the_type_alone(self, repo, rollback_db):
        _page(repo, "test-cls-meta-owner", AkPageType.MAATREGEL, urn="urn:nl:ak:mtr:org-t4")
        vereiste = _page(repo, "test-cls-meta-refused", AkPageType.VEREISTE)
        item = schemas.AkPageMetadataIn(
            slug=vereiste.slug, urn="urn:nl:ak:mtr:org-t4", page_type=AkPageType.MAATREGEL
        )

        with pytest.raises(HTTPException) as exc:
            ak_page_controller.update_page_metadata(rollback_db, vereiste.id, item)

        assert exc.value.status_code == 409
        page = repo.get_page_for_editing(vereiste.id)
        assert page is not None
        assert page.page_type == AkPageType.VEREISTE

        item.urn = None
        ak_page_controller.update_page_metadata(rollback_db, vereiste.id, item)
        page = repo.get_page_for_editing(vereiste.id)
        assert page is not None
        assert page.page_type == AkPageType.MAATREGEL

    @pytest.mark.parametrize(
        ("stored", "typed", "kept"),
        [
            (None, "urn:nl:ak:ver:aia-t5", None),
            ("urn:nl:ak:ver:aia-t6", "urn:nl:ak:mtr:org-t6", "urn:nl:ak:mtr:org-t6"),
        ],
    )
    def test_the_typed_code_decides_what_survives(self, repo, rollback_db, stored, typed, kept):
        vereiste = _page(repo, "test-cls-meta-typed", AkPageType.VEREISTE, urn=stored)

        preview = ak_page_controller.preview_type_change(
            rollback_db, vereiste.id, AkPageType.MAATREGEL, form_urn=typed
        )
        ak_page_controller.update_page_metadata(
            rollback_db,
            vereiste.id,
            schemas.AkPageMetadataIn(slug=vereiste.slug, urn=typed, page_type=AkPageType.MAATREGEL),
        )

        assert preview.urn_cleared == (None if kept else typed)
        page = repo.get_page_for_editing(vereiste.id)
        assert page is not None
        assert page.urn == kept

    def test_preview_warns_when_the_overview_would_become_mixed(self, repo, rollback_db):
        overview, _ = repo.upsert_page(
            schemas.AkPageIn(slug="test-cls-mixed-overview", page_type=AkPageType.SECTION)
        )
        page, _ = repo.upsert_page(
            schemas.AkPageIn(
                slug="test-cls-mixed-a", page_type=AkPageType.MAATREGEL, parent_id=overview.id
            )
        )
        repo.upsert_page(
            schemas.AkPageIn(
                slug="test-cls-mixed-b", page_type=AkPageType.MAATREGEL, parent_id=overview.id
            )
        )

        mixed = ak_page_controller.preview_type_change(rollback_db, page.id, AkPageType.PAGE)

        assert mixed.parent_child_type_before == AkPageType.MAATREGEL
        assert mixed.parent_child_type_after == AkPageType.PAGE
        assert mixed.parent_title == "test-cls-mixed-overview"

    def test_a_section_and_an_unchanged_type_are_refused(self, repo, rollback_db):
        section, _ = repo.upsert_page(
            schemas.AkPageIn(slug="test-cls-type-section", page_type=AkPageType.SECTION)
        )
        page = _page(repo, "test-cls-type-same", AkPageType.PAGE)

        for page_id, to_type in ((section.id, AkPageType.PAGE), (page.id, AkPageType.PAGE)):
            with pytest.raises(HTTPException) as error:
                ak_page_controller.preview_type_change(rollback_db, page_id, to_type)
            assert error.value.status_code == 422


class TestGlossaryEditing:
    def _save(self, term: str, definition: str = "Uitleg") -> schemas.AkGlossaryTermSaveIn:
        return schemas.AkGlossaryTermSaveIn(term=term, definition=definition)

    @pytest.mark.critical
    def test_create_update_delete(self, rollback_db):
        tasks = BackgroundTasks()
        created = ak_page_controller.create_glossary_term(
            rollback_db, self._save("Test begrip"), tasks
        )

        updated = ak_page_controller.update_glossary_term(
            rollback_db, created.id, self._save("Test begrip", "Nieuwe uitleg"), tasks
        )
        assert updated.definition == "Nieuwe uitleg"

        ak_page_controller.delete_glossary_term(rollback_db, created.id, tasks)
        terms = [t.term for t in ak_page_controller.list_glossary_terms(rollback_db)]
        assert "Test begrip" not in terms

    def test_duplicate_term_is_a_conflict(self, rollback_db):
        tasks = BackgroundTasks()
        ak_page_controller.create_glossary_term(rollback_db, self._save("Test dubbel"), tasks)

        with pytest.raises(HTTPException) as exc:
            ak_page_controller.create_glossary_term(rollback_db, self._save("Test dubbel"), tasks)

        assert exc.value.status_code == 409

    def test_renaming_onto_another_term_is_a_conflict(self, rollback_db):
        tasks = BackgroundTasks()
        ak_page_controller.create_glossary_term(rollback_db, self._save("Test een"), tasks)
        second = ak_page_controller.create_glossary_term(
            rollback_db, self._save("Test twee"), tasks
        )

        with pytest.raises(HTTPException) as exc:
            ak_page_controller.update_glossary_term(
                rollback_db, second.id, self._save("Test een"), tasks
            )

        assert exc.value.status_code == 409

    def test_unknown_term_is_404(self, rollback_db):
        with pytest.raises(HTTPException) as exc:
            ak_page_controller.delete_glossary_term(rollback_db, 999999999, BackgroundTasks())

        assert exc.value.status_code == 404

    def test_line_breaks_are_collapsed_and_brackets_refused(self):
        assert self._save("Test  regel", "een\ntwee").definition == "een twee"
        with pytest.raises(ValidationError):
            self._save("Test [x]")
        with pytest.raises(ValidationError):
            self._save("   ")


class TestClassificationEndpoints:
    """Router wiring. Auth is off in the test session (see test_ak_page_cms.py)."""

    @pytest.fixture
    def client(self, rollback_db, monkeypatch) -> Iterator[TestClient]:
        # TestClient runs background tasks, and this one re-renders every real
        # published page in its own session (~97 s, outside the rollback).
        monkeypatch.setattr(ak_page_controller, "run_glossary_refresh", lambda terms: None)
        for api in (app, aanleverapi):
            api.dependency_overrides[get_db] = lambda: rollback_db
        limiter_was = aanleverapi.state.limiter.enabled
        aanleverapi.state.limiter.enabled = False
        try:
            yield TestClient(app)
        finally:
            aanleverapi.state.limiter.enabled = limiter_was
            for api in (app, aanleverapi):
                api.dependency_overrides.pop(get_db, None)

    @pytest.mark.critical
    def test_classification_round_trip(self, client, repo):
        page = _page(
            repo, "test-cls-http", AkPageType.VEREISTE, urn="urn:nl:ak:ver:avg-test-cls-http"
        )
        term = _term(repo, "test-cls-http-rol", AkTaxonomyType.ROL)

        taxonomy = client.get("/aanleverapi/cms/ak/taxonomy")
        assert taxonomy.status_code == 200
        assert term.id in [t["id"] for t in taxonomy.json()]

        put = client.put(f"/aanleverapi/cms/ak/pages/{page.id}/terms", json={"term_ids": [term.id]})
        assert put.status_code == 200

        got = client.get(f"/aanleverapi/cms/ak/pages/{page.id}/classification").json()
        assert got["term_ids"] == [term.id]
        assert got["wetgeving"] == "Algemene Verordening Gegevensbescherming"

    def test_type_change_endpoints(self, client, repo, monkeypatch):
        monkeypatch.setattr(ak_page_controller, "schedule_rag_index", lambda *args, **kw: None)
        page = _page(repo, "test-cls-http-type", AkPageType.PAGE)
        url = f"/aanleverapi/cms/ak/pages/{page.id}"

        preview = client.get(f"{url}/type-change-preview", params={"page_type": "HULPMIDDEL"})
        assert preview.status_code == 200
        assert preview.json()["to_type"] == "HULPMIDDEL"

        assert client.put(f"{url}/type", json={"page_type": "SECTION"}).status_code == 422
        assert client.put(f"{url}/type", json={"page_type": "HULPMIDDEL"}).status_code == 200
        assert client.get(url).json()["page_type"] == "HULPMIDDEL"
        assert client.get("/aanleverapi/cms/ak/tables").status_code == 200

    def test_table_rows_endpoint_lists_what_the_block_shows(self, client, repo):
        page = _page(repo, "test-cls-rows", AkPageType.HULPMIDDEL)
        term = _term(repo, "test-cls-rows-cat", AkTaxonomyType.CATEGORIE)
        repo.assign_term(page.id, term.id)

        response = client.get(
            "/aanleverapi/cms/ak/table-rows",
            params={
                "page_type": "HULPMIDDEL",
                "taxonomy_type": "CATEGORIE",
                "taxonomy_value": "test-cls-rows-cat",
            },
        )

        assert response.status_code == 200
        assert [row["id"] for row in response.json()] == [page.id]

    def test_relations_endpoint(self, client, repo):
        maatregel = _page(repo, "test-cls-http-mtr", AkPageType.MAATREGEL)
        vereiste = _page(repo, "test-cls-http-ver", AkPageType.VEREISTE)

        response = client.put(
            f"/aanleverapi/cms/ak/pages/{maatregel.id}/relations",
            json={"relation_type": "VEREISTE", "to_page_ids": [vereiste.id]},
        )

        assert response.status_code == 200
        assert response.json()["relations"] == {"VEREISTE": [vereiste.id]}

    def test_glossary_endpoints(self, client):
        created = client.post(
            "/aanleverapi/cms/ak/glossary", json={"term": "Test http", "definition": "Uitleg"}
        )
        assert created.status_code == 201
        term_id = created.json()["id"]

        duplicate = client.post(
            "/aanleverapi/cms/ak/glossary", json={"term": "Test http", "definition": "Nog eens"}
        )
        assert duplicate.status_code == 409

        updated = client.put(
            f"/aanleverapi/cms/ak/glossary/{term_id}",
            json={"term": "Test http", "definition": "Anders"},
        )
        assert updated.json()["definition"] == "Anders"

        assert client.delete(f"/aanleverapi/cms/ak/glossary/{term_id}").status_code == 204
        assert client.delete(f"/aanleverapi/cms/ak/glossary/{term_id}").status_code == 404

    def test_public_page_exposes_the_export_flag(self, client, repo):
        page = _page(repo, "test-cls-export-flag", AkPageType.PAGE)
        repo.update_page_metadata(
            page.id, schemas.AkPageUpdatable(slug=page.slug, allow_excel_export=True)
        )

        response = client.get("/api/algoritmekader/page/test-cls-export-flag")

        assert response.status_code == 200
        assert response.json()["allow_excel_export"] is True

    def test_the_woordenlijst_address_follows_the_block(self, client, repo):
        page, _ = repo.upsert_page(
            schemas.AkPageIn(slug="test-cls-glossary-home", page_type=AkPageType.PAGE)
        )
        revision, _ = repo.upsert_revision_if_changed(
            page.id,
            schemas.AkPageRevisionUpdatable(
                title="Begrippen", body='<div class="ak-glossary-block"></div>'
            ),
        )
        repo.publish_page(page.id, revision.id)

        response = client.get("/api/algoritmekader/glossary/page")

        assert response.status_code == 200
        assert response.json() == {"path": page.path}

    def test_a_urn_already_in_use_is_a_conflict(self, client, repo):
        _page(repo, "test-cls-urn-a", AkPageType.VEREISTE, urn="urn:nl:ak:ver:aia-test-urn-a")
        second = _page(repo, "test-cls-urn-b", AkPageType.VEREISTE)

        response = client.put(
            f"/aanleverapi/cms/ak/pages/{second.id}",
            json={"slug": second.slug, "urn": "urn:nl:ak:ver:aia-test-urn-a"},
        )

        assert response.status_code == 409
        assert response.json()["detail"].startswith("AK_URN_EXISTS:")

    def test_a_urn_taken_during_the_save_is_a_conflict_too(self, client, repo, monkeypatch):
        _page(repo, "test-cls-urn-c", AkPageType.VEREISTE, urn="urn:nl:ak:ver:aia-test-urn-c")
        second = _page(repo, "test-cls-urn-d", AkPageType.VEREISTE)
        monkeypatch.setattr(AkPageRepository, "get_page_id_by_urn", lambda _self, _urn: None)

        response = client.put(
            f"/aanleverapi/cms/ak/pages/{second.id}",
            json={"slug": second.slug, "urn": "urn:nl:ak:ver:aia-test-urn-c"},
        )

        assert response.status_code == 409
        assert response.json()["detail"] == (
            "AK_URN_EXISTS: 'urn:nl:ak:ver:aia-test-urn-c' hoort al bij een andere pagina"
        )


class TestGlossaryMarkupRefresh:
    """The tooltips on terms in page text follow a glossary edit. Limited to
    the test's own pages: a full run re-renders every published page (~2 min).
    """

    @pytest.fixture
    def only(self, monkeypatch):
        def limit(page_ids: set[int]):
            original = AkPageRepository.get_published_revision_bodies

            def filtered(self):
                wanted = {
                    revision_id
                    for revision_id, page_id in self.session.execute(
                        select(models.AkPage.published_revision_id, models.AkPage.id)
                    )
                    if page_id in page_ids
                }
                return [row for row in original(self) if row[0] in wanted]

            monkeypatch.setattr(AkPageRepository, "get_published_revision_bodies", filtered)

        return limit

    @pytest.mark.critical
    def test_an_edited_definition_reaches_published_pages(self, repo, rollback_db, only):
        term = repo.add_glossary_term("Testwoordmarkering", "Oude uitleg")
        page = _page(repo, "test-cls-markup", AkPageType.PAGE)
        repo.create_revision(
            page.id,
            schemas.AkRevisionSaveIn(
                title="Markering", body="Hier staat Testwoordmarkering.", base_revision_number=1
            ),
        )
        latest = repo.get_page_for_editing(page.id).latest_revision
        repo.publish_page(page.id, latest.id)
        only({page.id})

        assert ak_glossary_markup.refresh_glossary_markup(rollback_db) == 1
        repo.update_glossary_term(term.id, term.term, "Nieuwe uitleg")
        assert ak_glossary_markup.refresh_glossary_markup(rollback_db) == 1

        html = repo.get_page_with_content(page.path).body_html
        assert 'title="Nieuwe uitleg"' in html
        assert ak_glossary_markup.refresh_glossary_markup(rollback_db) == 0

    def test_only_pages_mentioning_the_terms_are_rendered(
        self, repo, rollback_db, only, monkeypatch
    ):
        mentioning = _page(repo, "test-cls-mentions", AkPageType.PAGE)
        other = _page(repo, "test-cls-silent", AkPageType.PAGE)
        for page, body in ((mentioning, "Over Testgerichtwoord."), (other, "Iets anders.")):
            repo.create_revision(
                page.id,
                schemas.AkRevisionSaveIn(title="x", body=body, base_revision_number=1),
            )
            repo.publish_page(page.id, repo.get_page_for_editing(page.id).latest_revision.id)
        only({mentioning.id, other.id})
        rendered: list[str] = []
        real_render = ak_glossary_markup.render_ak_markdown

        def counting(body, **kwargs):
            rendered.append(body)
            return real_render(body, **kwargs)

        monkeypatch.setattr(ak_glossary_markup, "render_ak_markdown", counting)

        ak_glossary_markup.refresh_glossary_markup(rollback_db, only_terms=["Testgerichtwoord"])

        assert rendered == ["Over Testgerichtwoord."]

    def test_the_term_pattern_follows_the_abbr_rule(self):
        pattern = ak_glossary_markup.term_pattern(["algoritme", "AI-verordening"])

        assert pattern.search("een algoritme.")
        assert pattern.search("het algoritme-register")
        assert pattern.search("de AI-verordening")
        assert not pattern.search("Algoritme aan het begin")
        assert not pattern.search("twee algoritmes")

    def test_every_glossary_change_starts_a_targeted_refresh(self, rollback_db):
        tasks = BackgroundTasks()
        created = ak_page_controller.create_glossary_term(
            rollback_db, schemas.AkGlossaryTermSaveIn(term="Test oud", definition="x"), tasks
        )
        ak_page_controller.update_glossary_term(
            rollback_db,
            created.id,
            schemas.AkGlossaryTermSaveIn(term="Test nieuw", definition="y"),
            tasks,
        )
        ak_page_controller.delete_glossary_term(rollback_db, created.id, tasks)

        refreshes = [
            task.args[0]
            for task in tasks.tasks
            if task.func is ak_page_controller.run_glossary_refresh
        ]
        assert refreshes == [["Test oud"], ["Test oud", "Test nieuw"], ["Test nieuw"]]

    def test_a_failing_assistant_index_cannot_skip_the_refresh(self, rollback_db, monkeypatch):
        async def failing_index(term_id):
            raise RuntimeError("AI gateway down")

        monkeypatch.setattr(ak_page_controller, "index_glossary", failing_index)
        monkeypatch.setattr(
            ak_page_controller, "schedule", lambda tasks, job, *args: tasks.add_task(job, *args)
        )
        refreshed: list[list[str]] = []
        monkeypatch.setattr(ak_page_controller, "run_glossary_refresh", refreshed.append)
        tasks = BackgroundTasks()
        ak_page_controller.create_glossary_term(
            rollback_db, schemas.AkGlossaryTermSaveIn(term="Test gateway", definition="x"), tasks
        )

        with pytest.raises(RuntimeError):
            asyncio.run(tasks())

        assert refreshed == [["Test gateway"]]

    @pytest.fixture
    def queue(self, monkeypatch):
        monkeypatch.setattr(ak_glossary_markup, "_queue", ak_glossary_markup._RefreshQueue())

    @pytest.mark.usefixtures("queue")
    def test_the_refresh_runs_in_its_own_process(self, monkeypatch):
        calls = []

        def fake_run(command, **kwargs):
            calls.append((command, kwargs["cwd"]))
            return subprocess.CompletedProcess(command, 0, "", "")

        monkeypatch.setattr(ak_glossary_markup.subprocess, "run", fake_run)

        ak_glossary_markup.run_glossary_refresh(["algoritme", "-raar"])

        command, cwd = calls[0]
        assert command[1:] == [
            "-m",
            "etl.jobs.refresh_glossary_markup",
            "--term=algoritme",
            "--term=-raar",
        ]
        assert (Path(cwd) / "etl" / "jobs" / "refresh_glossary_markup.py").exists()

    @pytest.mark.usefixtures("queue")
    def test_saves_during_a_refresh_share_the_next_run(self, monkeypatch):
        batches: list[list[str]] = []

        def fake_process(terms):
            batches.append(terms)
            if len(batches) == 1:
                ak_glossary_markup.run_glossary_refresh(["b"])
                ak_glossary_markup.run_glossary_refresh(["c", "b"])

        monkeypatch.setattr(ak_glossary_markup, "_run_refresh_process", fake_process)

        ak_glossary_markup.run_glossary_refresh(["a"])

        assert batches == [["a"], ["b", "c"]]
        ak_glossary_markup.run_glossary_refresh(["d"])
        assert batches[-1] == ["d"]

    def test_the_job_does_not_load_every_controller(self):
        result = subprocess.run(
            [
                sys.executable,
                "-c",
                "import sys, etl.jobs.refresh_glossary_markup; "
                "print('app.controllers' in sys.modules)",
            ],
            cwd=Path(__file__).parents[1],
            capture_output=True,
            text=True,
            check=True,
        )
        assert result.stdout.strip() == "False"


class TestWoordenlijstMigration:
    FROZEN = "\n\n| Begrip | Definitie |\n| ---- | ---- |\n| aanbieder | Iemand |\n"

    @pytest.fixture
    def migration(self, monkeypatch):
        path = Path(__file__).parents[1] / "alembic/versions/c7e2a9d41b58_ak_woordenlijst_live.py"
        spec = importlib.util.spec_from_file_location("woordenlijst_migration", path)
        assert spec is not None and spec.loader is not None
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        monkeypatch.setattr(module, "PAGE_PATH", "/test-cls-woordenlijst")
        return module

    def _run(self, rollback_db, step):
        context = MigrationContext.configure(rollback_db.connection())
        with Operations.context(context):
            step()
        rollback_db.expire_all()

    def _frozen_page(self, repo, body):
        page, _ = repo.upsert_page(
            schemas.AkPageIn(slug="test-cls-woordenlijst", page_type=AkPageType.PAGE)
        )
        revision, _ = repo.upsert_revision_if_changed(
            page.id, schemas.AkPageRevisionUpdatable(title="Woordenlijst", body=body)
        )
        repo.publish_page(page.id, revision.id)
        return page, revision

    def test_upgrade_publishes_the_marker_and_downgrade_restores(
        self, repo, rollback_db, migration
    ):
        page, frozen = self._frozen_page(repo, self.FROZEN)

        self._run(rollback_db, migration.upgrade)
        live = repo.get_page_with_content(page.path)
        assert live.body == '<div class="ak-glossary-block"></div>'
        assert [r.revision_number for r in repo.list_revisions(page.id)] == [2, 1]

        self._run(rollback_db, migration.downgrade)
        assert repo.get_page_with_content(page.path).body == self.FROZEN
        assert [r.id for r in repo.list_revisions(page.id)] == [frozen.id]

    def test_an_edited_page_is_left_alone(self, repo, rollback_db, migration):
        page, _ = self._frozen_page(repo, "Onze eigen tekst")

        self._run(rollback_db, migration.upgrade)

        assert repo.get_page_with_content(page.path).body == "Onze eigen tekst"
