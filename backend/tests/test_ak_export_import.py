import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete

from app import models, schemas
from app.crud.ak_page import AkPageRepository
from app.crud.ar_content import ArContentRepository
from app.domain.ak_content import AkPageRedirectReason, AkPageType, AkTaxonomyType
from app.main import app
from app.middleware.middleware import get_db
from scripts import import_ak_content
from scripts.import_ak_content import AkContentPresentError, import_content, load_content
from tests.conftest import delete_ak_test_pages, delete_ar_test_groups
from tests.test_ak_asset_storage import FakeObjectStorage

USED_KEY = "test-export/used.png"
UNUSED_KEY = "test-export/unused.png"
AR_KEY = "test-export/handleiding.pdf"
AR_DRAFT_KEY = "test-export/concept.pdf"


def _asset(storage_key: str) -> schemas.AkAssetIn:
    return schemas.AkAssetIn(
        storage_key=storage_key,
        original_path=storage_key,
        filename=storage_key.rsplit("/", 1)[-1],
        mime_type="image/png",
        byte_size=3,
        uploaded_by="someone@example.org",
    )


def _cleanup(session) -> None:
    delete_ak_test_pages(session)
    delete_ar_test_groups(session)
    session.execute(
        delete(models.AkTaxonomyTerm).where(models.AkTaxonomyTerm.slug.startswith("test-"))
    )
    session.execute(delete(models.AkAsset).where(models.AkAsset.storage_key.startswith("test-")))


@pytest.mark.integration
class TestAkExport:
    @classmethod
    def setup_class(cls) -> None:
        cls.session = next(get_db())
        _cleanup(cls.session)
        repo = AkPageRepository(cls.session)

        root, _ = repo.upsert_page(
            schemas.AkPageIn(slug="test-export-root", page_type=AkPageType.SECTION)
        )
        published, _ = repo.upsert_page(
            schemas.AkPageIn(
                slug="test-export-published", page_type=AkPageType.PAGE, parent_id=root.id
            )
        )
        revision, _ = repo.upsert_revision_if_changed(
            published.id,
            schemas.AkPageRevisionUpdatable(
                title="Published",
                body=f"![x](/api/media/{USED_KEY})",
                body_html=f'<img src="/api/media/{USED_KEY}">',
                edit_comment="internal note",
            ),
            edited_by="editor@example.org",
        )
        repo.publish_page(published.id, revision.id)

        draft, _ = repo.upsert_page(
            schemas.AkPageIn(slug="test-export-draft", page_type=AkPageType.PAGE, parent_id=root.id)
        )
        repo.upsert_revision_if_changed(
            draft.id, schemas.AkPageRevisionUpdatable(title="Draft", body="secret")
        )

        ar_repo = ArContentRepository(cls.session)
        group = ar_repo.add(schemas.ArContentGroupIn(group_key="test-ar-export"))
        field = ar_repo.add_field(
            schemas.ArContentFieldIn(group_id=group.id, field_key="documents", language="nl")
        )
        live = ar_repo.add_revision(field.id, f'<a href="/api/media/{AR_KEY}">Handleiding</a>')
        ar_repo.publish_revision(field.id, live.id)
        ar_repo.add_revision(field.id, f'<a href="/api/media/{AR_DRAFT_KEY}">Concept</a>')

        repo.add_asset(_asset(USED_KEY))
        repo.add_asset(_asset(UNUSED_KEY))
        repo.add_asset(_asset(AR_KEY))
        repo.add_asset(_asset(AR_DRAFT_KEY))
        cls.session.commit()

        cls.export = repo.get_export()
        cls.pages = {page.path: page for page in cls.export.pages}

    @classmethod
    def teardown_class(cls) -> None:
        _cleanup(cls.session)
        cls.session.commit()
        cls.session.close()

    def test_published_page_is_exported_with_its_content(self):
        page = self.pages["/test-export-root/test-export-published"]
        assert page.parent_path == "/test-export-root"
        assert page.revision is not None
        assert page.revision.title == "Published"

    def test_unpublished_ancestor_is_exported_without_content(self):
        assert self.pages["/test-export-root"].revision is None

    def test_draft_page_is_not_exported(self):
        assert "/test-export-root/test-export-draft" not in self.pages

    def test_only_assets_used_by_published_pages_are_exported(self):
        keys = {asset.storage_key for asset in self.export.assets}
        assert USED_KEY in keys
        assert UNUSED_KEY not in keys

    def test_assets_used_by_published_ar_texts_are_exported(self):
        keys = {asset.storage_key for asset in self.export.assets}
        assert AR_KEY in keys
        assert AR_DRAFT_KEY not in keys

    def test_no_editor_identities_or_comments_leak(self):
        document = self.export.model_dump_json()
        assert "editor@example.org" not in document
        assert "someone@example.org" not in document
        assert "internal note" not in document

    def test_endpoint_serves_the_export(self):
        response = TestClient(app).get("/api/algoritmekader/export")
        assert response.status_code == 200
        paths = {page["path"] for page in response.json()["pages"]}
        assert "/test-export-root/test-export-published" in paths


def _export() -> schemas.AkExport:
    return schemas.AkExport(
        pages=[
            schemas.AkExportPage(
                path="/test-import-root", page_type=AkPageType.SECTION, slug="test-import-root"
            ),
            schemas.AkExportPage(
                path="/test-import-root/test-import-a",
                parent_path="/test-import-root",
                page_type=AkPageType.VEREISTE,
                slug="test-import-a",
                revision=schemas.AkExportRevision(title="A", body="a", body_html="<p>a</p>"),
                terms=[
                    schemas.AkExportTermRef(
                        taxonomy_type=AkTaxonomyType.ROL, slug="test-import-rol"
                    )
                ],
                sources=[schemas.AkPageSourceUpdatable(source_key="wet", source_value="AVG")],
                exceptions=[schemas.AkPageExceptionUpdatable(position=0, expression="x and y")],
            ),
            schemas.AkExportPage(
                path="/test-import-root/test-import-b",
                parent_path="/test-import-root",
                page_type=AkPageType.MAATREGEL,
                slug="test-import-b",
                revision=schemas.AkExportRevision(
                    title="B",
                    body="b",
                    body_html='<p>b</p><script>alert(document.domain)</script><img src="x" onerror="alert(1)">',
                ),
            ),
            schemas.AkExportPage(
                path="/test-import-orphan/test-import-c",
                parent_path="/test-import-orphan",
                page_type=AkPageType.PAGE,
                slug="test-import-c",
            ),
        ],
        taxonomy_terms=[
            schemas.AkExportTerm(
                taxonomy_type=AkTaxonomyType.ROL,
                slug="test-import-rol",
                label="Rol",
                page_path="/test-import-root/test-import-b",
            )
        ],
        relations=[
            schemas.AkExportRelation(
                from_path="/test-import-root/test-import-a",
                to_path="/test-import-root/test-import-b",
                relation_type=AkPageType.MAATREGEL,
            )
        ],
        redirects=[
            schemas.AkExportRedirect(
                old_path="/test-import-old",
                page_path="/test-import-root/test-import-a",
                reason=AkPageRedirectReason.MOVE,
            )
        ],
        glossary=[],
        assets=[
            schemas.AkExportAsset(
                storage_key="test-import/present.png",
                original_path="present.png",
                filename="present.png",
                mime_type="image/png",
                byte_size=3,
            ),
            schemas.AkExportAsset(
                storage_key="test-import/missing.png",
                original_path="missing.png",
                filename="missing.png",
                mime_type="image/png",
                byte_size=3,
            ),
        ],
    )


@pytest.mark.integration
class TestAkImportLoad:
    @classmethod
    def setup_class(cls) -> None:
        cls.session = next(get_db())
        _cleanup(cls.session)
        cls.session.commit()

    @classmethod
    def teardown_class(cls) -> None:
        _cleanup(cls.session)
        cls.session.commit()
        cls.session.close()

    def test_loads_pages_links_taxonomy_and_assets(self, tmp_path):
        (tmp_path / "test-import").mkdir()
        (tmp_path / "test-import" / "present.png").write_bytes(b"png")
        storage = FakeObjectStorage()

        stats = load_content(self.session, _export(), str(tmp_path), storage)
        self.session.commit()
        repo = AkPageRepository(self.session)

        assert stats["pages"] == 3
        assert stats["published"] == 2
        assert stats["assets"] == 1
        assert stats["assets_missing"] == 1

        page_a = repo.get_page_with_content("/test-import-root/test-import-a")
        assert page_a is not None
        assert page_a.body_html == "<p>a</p>"
        assert [term.slug for term in repo.get_terms_for_page(page_a.id)] == ["test-import-rol"]
        assert [(s.source_key, s.source_value) for s in repo.get_sources_for_page(page_a.id)] == [
            ("wet", "AVG")
        ]
        assert [e.expression for e in repo.get_exceptions_for_page(page_a.id)] == ["x and y"]

        page_b = repo.get_by_path("/test-import-root/test-import-b")
        assert page_b is not None
        page_b_content = repo.get_page_with_content("/test-import-root/test-import-b")
        assert page_b_content is not None
        assert page_b_content.body_html == '<p>b</p><img src="x">'
        assert [r.to_page_id for r in repo.get_relations_from(page_a.id)] == [page_b.id]
        assert repo.get_page_by_redirect("/test-import-old") is not None
        assert repo.get_by_path("/test-import-root") is not None
        assert repo.get_page_with_content("/test-import-root") is None
        assert repo.get_by_path("/test-import-orphan/test-import-c") is None

        assert storage.exists("test-import/present.png")
        assert repo.get_asset_by_storage_key("test-import/present.png") is not None
        assert repo.get_asset_by_storage_key("test-import/missing.png") is None


class TestAkImportGuard:
    def test_refuses_when_ak_content_is_present(self, tmp_path, monkeypatch):
        source = tmp_path / "export.json"
        source.write_text(_export().model_dump_json(), encoding="utf-8")
        monkeypatch.setattr(import_ak_content, "ak_content_present", lambda session: True)

        def must_not_load(*args, **kwargs):
            raise AssertionError("load_content must not run on a database with AK content")

        monkeypatch.setattr(import_ak_content, "load_content", must_not_load)

        with pytest.raises(AkContentPresentError):
            import_content(object(), str(source), str(tmp_path))

    def test_asset_key_cannot_escape_the_assets_directory(self, tmp_path):
        assert import_ak_content._asset_file(tmp_path, "../outside.png") is None
        assert (
            import_ak_content._asset_file(tmp_path, "inside/ok.png")
            == (tmp_path / "inside" / "ok.png").resolve()
        )
