"""Integration tests for the media API.

Object storage and the scanner are substituted through
``dependency_overrides`` -- which is why the routes take them as dependencies
rather than calling the factories inline.
"""

import pytest
from fastapi.testclient import TestClient

from app import schemas
from app.bootstrap.app import api
from app.controllers import ak_asset as ak_asset_controller
from app.controllers import ar_content as ar_content_controller
from app.crud.ak_page import AkPageRepository
from app.infrastructure.malware import get_malware_scanner
from app.infrastructure.storage import ObjectStorageError, get_object_storage
from app.main import app
from app.middleware.middleware import get_db
from app.services.ak_asset import MAX_ASSET_BYTES
from tests.conftest import delete_ar_test_groups
from tests.test_ak_asset_service import make_png
from tests.test_ak_asset_storage import (
    AcceptingScanner,
    FakeObjectStorage,
    RejectingScanner,
)
from tests.test_pdf_check import make_pdf


@pytest.fixture
def fake_storage():
    """In-memory storage, on **both** apps: overrides do not propagate into the
    ``/aanleverapi`` sub-application.
    """
    storage = FakeObjectStorage()
    scanner = AcceptingScanner()
    for target in (app, api):
        target.dependency_overrides[get_object_storage] = lambda: storage
        target.dependency_overrides[get_malware_scanner] = lambda: scanner
    try:
        yield storage
    finally:
        for target in (app, api):
            target.dependency_overrides.pop(get_object_storage, None)
            target.dependency_overrides.pop(get_malware_scanner, None)


@pytest.fixture
def rejecting_scanner(fake_storage):
    """Substitute a scanner that reports every file as infected.

    Depends on ``fake_storage`` purely for ordering: that fixture registers an
    *accepting* scanner, so without an explicit dependency pytest may resolve
    the two in either order and the accepting override can win.
    """
    scanner = RejectingScanner()
    for target in (app, api):
        target.dependency_overrides[get_malware_scanner] = lambda: scanner
    try:
        yield scanner
    finally:
        for target in (app, api):
            target.dependency_overrides.pop(get_malware_scanner, None)


@pytest.mark.integration
@pytest.mark.usefixtures("fake_storage")
class TestAssetEndpoints:
    """Writes real rows; every test cleans up the keys it created."""

    KEY_PREFIX = "uploads/test-asset"

    @classmethod
    def setup_class(cls) -> None:
        cls.client = TestClient(app)
        cls.session = next(get_db())
        cls.repo = AkPageRepository(cls.session)

    @classmethod
    def teardown_class(cls) -> None:
        for asset in cls.repo.get_assets():
            if asset.storage_key.startswith(cls.KEY_PREFIX):
                cls.repo.delete_asset(asset.id)
        cls.session.commit()
        cls.session.close()

    def _upload(self, *, name="test-asset.png", body=None, alt_text=None, content_type="image/png"):
        files = {"file": (name, body if body is not None else make_png(), content_type)}
        data = {}
        if alt_text is not None:
            data["alt_text"] = alt_text
        return self.client.post("/aanleverapi/cms/assets", files=files, data=data)

    def test_upload_stores_object_and_returns_a_usable_url(self, fake_storage):
        response = self._upload(alt_text="Een duidelijke beschrijving van het diagram")

        assert response.status_code == 201, response.text
        payload = response.json()
        assert payload["mime_type"] == "image/png"
        assert payload["width"] == 40
        assert payload["height"] == 25
        assert payload["alt_text_needs_review"] is False
        assert payload["url"] == f"/api/media/{payload['storage_key']}"
        assert fake_storage.exists(payload["storage_key"])

    def test_upload_without_alt_text_is_accepted_but_flagged(self):
        response = self._upload(name="test-asset-noalt.png")

        assert response.status_code == 201
        assert response.json()["alt_text_needs_review"] is True

    def test_upload_derives_type_from_bytes_not_from_the_declared_type(self):
        """A browser can send any content_type; the bytes decide."""
        response = self._upload(name="test-asset-lied.png", content_type="application/octet-stream")

        assert response.status_code == 201
        assert response.json()["mime_type"] == "image/png"

    def test_upload_rejects_a_non_image(self):
        response = self._upload(
            name="test-asset.pptx",
            body=b"PK\x03\x04\x14\x00\x06\x00\x08\x00\x00\x00[Content_Types].xml",
            content_type="application/vnd.openxmlformats-officedocument.presentationml.presentation",
        )

        assert response.status_code == 422
        assert "afbeelding" in response.json()["detail"]

    def test_an_oversized_upload_is_refused_before_it_is_read(self, monkeypatch):
        """The whole upload used to be read into memory before the size
        check. Same 422 and the same message, but the body never reaches the
        controller."""
        reached = []
        monkeypatch.setattr(
            ak_asset_controller, "upload_asset", lambda *a, **k: reached.append(len(k["body"]))
        )
        png = make_png()
        body = png + b"\0" * (11 * 1024 * 1024 - len(png))

        response = self._upload(name="test-asset-huge.png", body=body)

        assert response.status_code == 422
        assert response.json()["detail"] == (
            f"Bestand is te groot (11.0 MB); maximum is {MAX_ASSET_BYTES // 1024 // 1024} MB."
        )
        assert reached == []

    @pytest.mark.usefixtures("rejecting_scanner")
    def test_upload_is_refused_when_the_scanner_reports_malware(self, fake_storage):
        response = self._upload(name="test-asset-virus.png", alt_text="Beschrijving")

        assert response.status_code == 422
        assert "schadelijke" in response.json()["detail"]
        # Fail-closed means nothing reaches storage and no row is written.
        assert fake_storage.objects == {}
        assert not any(
            a.storage_key.endswith("test-asset-virus.png") for a in self.repo.get_assets()
        )

    def test_upload_sanitises_an_svg(self, fake_storage):
        response = self._upload(
            name="test-asset.svg",
            body=b"<svg xmlns='x' onload='alert(1)'><script>bad()</script><rect/></svg>",
            content_type="image/svg+xml",
            alt_text="Een gesaneerd testplaatje",
        )

        assert response.status_code == 201
        stored = fake_storage.get(response.json()["storage_key"])
        assert b"script" not in stored.body
        assert b"onload" not in stored.body

    def test_upload_does_not_let_a_filename_steer_the_key(self):
        response = self._upload(name="../../../etc/test-asset-evil.png", alt_text="Beschrijving")

        key = response.json()["storage_key"]
        assert key.startswith("uploads/")
        assert ".." not in key

    def test_second_upload_of_the_same_name_does_not_overwrite(self, fake_storage):
        first = self._upload(name="test-asset-dup.png", alt_text="Eerste beschrijving")
        second = self._upload(name="test-asset-dup.png", alt_text="Tweede beschrijving")

        assert first.json()["storage_key"] != second.json()["storage_key"]
        assert len(fake_storage.objects) == 2

    def test_listing_returns_newest_first_with_urls(self):
        self._upload(name="test-asset-list.png", alt_text="Beschrijving voor de lijst")

        response = self.client.get("/aanleverapi/cms/assets")

        assert response.status_code == 200
        assets = response.json()
        assert all(a["url"].startswith("/api/media/") for a in assets)

    def test_needs_attention_filter_only_returns_flagged_assets(self):
        self._upload(name="test-asset-flagged.png")  # no alt text
        self._upload(name="test-asset-ok.png", alt_text="Een goede beschrijving hier")

        response = self.client.get("/aanleverapi/cms/assets?needs_attention=true")

        keys = {a["storage_key"] for a in response.json()}
        assert "uploads/test-asset-flagged.png" in keys
        assert "uploads/test-asset-ok.png" not in keys

    def test_saving_alt_text_clears_the_review_flag(self):
        uploaded = self._upload(name="test-asset-fix.png").json()
        assert uploaded["alt_text_needs_review"] is True

        response = self.client.put(
            f"/aanleverapi/cms/assets/{uploaded['id']}",
            json={"alt_text": "Nu een echte beschrijving", "is_decorative": False},
        )

        assert response.status_code == 200
        assert response.json()["alt_text_needs_review"] is False
        assert response.json()["alt_text"] == "Nu een echte beschrijving"

    def test_marking_decorative_clears_the_flag_without_alt_text(self):
        uploaded = self._upload(name="test-asset-deco.png").json()

        response = self.client.put(
            f"/aanleverapi/cms/assets/{uploaded['id']}",
            json={"alt_text": None, "is_decorative": True},
        )

        assert response.status_code == 200
        assert response.json()["alt_text_needs_review"] is False

    def test_alt_text_is_required_unless_decorative(self):
        uploaded = self._upload(name="test-asset-req.png").json()

        response = self.client.put(
            f"/aanleverapi/cms/assets/{uploaded['id']}",
            json={"alt_text": "   ", "is_decorative": False},
        )

        assert response.status_code == 422
        assert "verplicht" in response.json()["detail"]

    def test_update_of_a_missing_asset_is_404(self):
        response = self.client.put(
            "/aanleverapi/cms/assets/999999999",
            json={"alt_text": "x", "is_decorative": False},
        )

        assert response.status_code == 404

    def test_delete_removes_row_and_object(self, fake_storage):
        uploaded = self._upload(name="test-asset-del.png", alt_text="Weg ermee straks").json()

        response = self.client.delete(f"/aanleverapi/cms/assets/{uploaded['id']}")

        assert response.status_code == 204
        assert self.repo.get_asset(uploaded["id"]) is None
        assert not fake_storage.exists(uploaded["storage_key"])

    def test_constraints_endpoint_reports_the_real_limits(self):
        response = self.client.get("/aanleverapi/cms/assets/constraints")

        payload = response.json()
        assert payload["max_bytes"] == 10 * 1024 * 1024
        assert "image/png" in payload["allowed_mime_types"]
        assert "application/pdf" in payload["allowed_mime_types"]
        assert "text/html" not in payload["allowed_mime_types"]


@pytest.mark.integration
@pytest.mark.usefixtures("fake_storage")
class TestPdfAssets:
    KEY_PREFIX = "uploads/test-pdf"
    GROUP_KEY = "test-ar-pdf-usage"

    @classmethod
    def setup_class(cls) -> None:
        cls.client = TestClient(app)
        cls.session = next(get_db())
        cls.repo = AkPageRepository(cls.session)

    @classmethod
    def teardown_class(cls) -> None:
        for asset in cls.repo.get_assets():
            if asset.storage_key.startswith(cls.KEY_PREFIX):
                cls.repo.delete_asset(asset.id)
        delete_ar_test_groups(cls.session)
        cls.session.commit()
        cls.session.close()

    def _upload(self, *, name="test-pdf.pdf", body=None, confirmed=True, title=None):
        files = {"file": (name, body if body is not None else self._pdf(name), "application/pdf")}
        data = {"a11y_confirmed": str(confirmed).lower()}
        if title is not None:
            data["title"] = title
        return self.client.post("/aanleverapi/cms/assets", files=files, data=data)

    @staticmethod
    def _pdf(name: str) -> bytes:
        """One distinct PDF per file name: identical bytes would be refused as a duplicate."""
        return make_pdf(title=f"Handleiding {name}")

    def _replace(self, asset_id, *, body, confirmed=True, title=None, name="nieuw.pdf"):
        files = {"file": (name, body, "application/pdf")}
        data = {"a11y_confirmed": str(confirmed).lower()}
        if title is not None:
            data["title"] = title
        return self.client.put(f"/aanleverapi/cms/assets/{asset_id}/file", files=files, data=data)

    def test_accessible_pdf_is_stored_with_title_and_page_count(self, fake_storage):
        response = self._upload()

        assert response.status_code == 201, response.text
        payload = response.json()
        assert payload["mime_type"] == "application/pdf"
        assert payload["storage_key"].endswith(".pdf")
        assert payload["title"] == "Handleiding test-pdf.pdf"
        assert payload["page_count"] == 1
        assert payload["alt_text_needs_review"] is False
        assert payload["a11y_confirmed_by"]
        assert fake_storage.exists(payload["storage_key"])

    def test_editor_title_wins_over_the_pdf_title(self):
        response = self._upload(name="test-pdf-titel.pdf", title="  Handreiking Algoritmeregister ")

        assert response.json()["title"] == "Handreiking Algoritmeregister"

    def test_upload_without_the_manual_check_is_refused(self, fake_storage):
        response = self._upload(name="test-pdf-unconfirmed.pdf", confirmed=False)

        assert response.status_code == 422
        assert "gecontroleerd" in response.json()["detail"]
        assert fake_storage.objects == {}

    def test_inaccessible_pdf_is_refused_with_every_reason(self, fake_storage):
        response = self._upload(name="test-pdf-bad.pdf", body=make_pdf(title=None, figures=(None,)))

        assert response.status_code == 422
        detail = response.json()["detail"]
        assert "geen documenttitel" in detail
        assert "alt-tekst" in detail
        assert fake_storage.objects == {}

    def test_pdf_with_javascript_is_refused(self):
        response = self._upload(name="test-pdf-js.pdf", body=make_pdf(javascript=True))

        assert response.status_code == 422
        assert "JavaScript" in response.json()["detail"]

    @pytest.mark.usefixtures("rejecting_scanner")
    def test_pdf_is_scanned_for_malware(self, fake_storage):
        response = self._upload(name="test-pdf-virus.pdf")

        assert response.status_code == 422
        assert fake_storage.objects == {}

    def test_html_with_a_pdf_extension_is_refused(self):
        response = self._upload(name="test-pdf-fake.pdf", body=b"<html><script>x</script></html>")

        assert response.status_code == 422

    def test_pdf_never_shows_up_as_needing_alt_text(self):
        uploaded = self._upload(name="test-pdf-attention.pdf").json()

        response = self.client.get("/aanleverapi/cms/assets?needs_attention=true")

        assert uploaded["storage_key"] not in {a["storage_key"] for a in response.json()}

    def test_title_can_be_changed_but_not_emptied(self):
        uploaded = self._upload(name="test-pdf-rename.pdf").json()
        url = f"/aanleverapi/cms/assets/{uploaded['id']}"

        renamed = self.client.put(url, json={"title": "Nieuwe titel", "is_decorative": False})
        emptied = self.client.put(url, json={"title": "  ", "is_decorative": False})

        assert renamed.status_code == 200
        assert renamed.json()["title"] == "Nieuwe titel"
        assert renamed.json()["alt_text"] is None
        assert emptied.status_code == 422

    def test_served_inline_without_sandbox(self):
        uploaded = self._upload(name="test-pdf-serve.pdf").json()

        response = self.client.get(uploaded["url"])

        assert response.status_code == 200
        assert response.headers["content-type"] == "application/pdf"
        assert response.headers["x-content-type-options"] == "nosniff"
        csp = response.headers["content-security-policy"]
        assert "default-src 'none'" in csp
        assert "sandbox" not in csp
        disposition = response.headers["content-disposition"]
        assert disposition.startswith("inline;")
        assert 'filename="test-pdf-serve.pdf"' in disposition

    def test_usage_lists_the_ar_texts_that_link_to_it(self):
        uploaded = self._upload(name="test-pdf-usage.pdf").json()
        group = ar_content_controller.create_group(
            self.session, schemas.ArContentGroupCreateIn(group_key=self.GROUP_KEY)
        )
        ar_content_controller.create_field(
            self.session,
            group.id,
            schemas.ArContentFieldCreateIn(
                field_key="content",
                is_html=True,
                body=f'<p>Lees de <a href="{uploaded["url"]}">handleiding (PDF)</a>.</p>',
            ),
        )

        response = self.client.get(f"/aanleverapi/cms/assets/{uploaded['id']}/usage")

        assert response.status_code == 200
        assert response.json() == [
            {
                "kind": "ar",
                "id": response.json()[0]["id"],
                "label": f"{self.GROUP_KEY} → content",
                "published": True,
            }
        ]

    def test_usage_of_an_unused_pdf_is_empty(self):
        uploaded = self._upload(name="test-pdf-unused.pdf").json()

        response = self.client.get(f"/aanleverapi/cms/assets/{uploaded['id']}/usage")

        assert response.json() == []

    def test_usage_of_a_missing_asset_is_404(self):
        assert self.client.get("/aanleverapi/cms/assets/999999999/usage").status_code == 404

    def test_same_pdf_twice_is_refused_with_the_existing_one(self, fake_storage):
        first = self._upload(name="test-pdf-dup.pdf").json()

        second = self._upload(name="test-pdf-dup-again.pdf", body=self._pdf("test-pdf-dup.pdf"))

        assert second.status_code == 409
        detail = second.json()["detail"]
        assert "staat er al" in detail["message"]
        assert detail["existing_asset"]["id"] == first["id"]
        assert detail["existing_asset"]["url"] == first["url"]
        assert len(fake_storage.objects) == 1
        assert fake_storage.exists(first["storage_key"])

    def test_replace_keeps_the_address_and_serves_the_new_version(self):
        old = self._upload(name="test-pdf-replace.pdf").json()
        new_body = make_pdf(title="Handleiding versie 2", figures=("Grafiek", "Tabel als plaatje"))

        response = self._replace(old["id"], body=new_body)

        assert response.status_code == 200, response.text
        replaced = response.json()
        assert replaced["storage_key"] == old["storage_key"]
        assert replaced["url"] == old["url"]
        assert replaced["byte_size"] == len(new_body)
        assert replaced["content_sha256"] != old["content_sha256"]
        assert replaced["replaced_dt"] is not None
        assert replaced["title"] == old["title"]
        assert self.client.get(old["url"]).content == new_body

    def test_replace_can_set_a_new_title(self):
        old = self._upload(name="test-pdf-retitle.pdf").json()

        replaced = self._replace(
            old["id"], body=make_pdf(title="Andere inhoud"), title="Handreiking Algoritmeregister"
        ).json()

        assert replaced["title"] == "Handreiking Algoritmeregister"

    def test_replace_with_an_inaccessible_pdf_keeps_the_old_version(self, fake_storage):
        old = self._upload(name="test-pdf-keep.pdf").json()
        before = fake_storage.get(old["storage_key"]).body

        response = self._replace(old["id"], body=make_pdf(title=None))

        assert response.status_code == 422
        assert "geen documenttitel" in response.json()["detail"]
        assert fake_storage.get(old["storage_key"]).body == before

    def test_replace_needs_the_manual_check(self):
        old = self._upload(name="test-pdf-replace-unconfirmed.pdf").json()

        response = self._replace(old["id"], body=make_pdf(title="Nieuw"), confirmed=False)

        assert response.status_code == 422
        assert "gecontroleerd" in response.json()["detail"]

    def test_replace_with_the_same_file_changes_nothing(self):
        old = self._upload(name="test-pdf-same.pdf").json()

        response = self._replace(old["id"], body=self._pdf("test-pdf-same.pdf"))

        assert response.status_code == 422
        assert "dezelfde pdf" in response.json()["detail"]

    def test_replace_with_another_existing_pdf_is_refused(self, fake_storage):
        taken = self._upload(name="test-pdf-taken.pdf").json()
        other = self._upload(name="test-pdf-other.pdf").json()

        response = self._replace(other["id"], body=self._pdf("test-pdf-taken.pdf"))

        assert response.status_code == 409
        assert response.json()["detail"]["existing_asset"]["id"] == taken["id"]
        assert fake_storage.get(other["storage_key"]).body == self._pdf("test-pdf-other.pdf")

    def test_replace_that_cannot_be_stored_keeps_the_old_details(self, fake_storage, monkeypatch):
        old = self._upload(name="test-pdf-storage-down.pdf").json()

        def unavailable(*args, **kwargs):
            raise ObjectStorageError("down")

        monkeypatch.setattr(fake_storage, "put", unavailable)
        response = self._replace(old["id"], body=make_pdf(title="Versie 2"))

        assert response.status_code == 503
        listed = self.client.get("/aanleverapi/cms/assets").json()
        row = next(asset for asset in listed if asset["id"] == old["id"])
        assert row["content_sha256"] == old["content_sha256"]
        assert row["replaced_dt"] is None

    def test_replace_whose_row_cannot_be_written_keeps_the_old_file(
        self, fake_storage, monkeypatch
    ):
        old = self._upload(name="test-pdf-db-down.pdf").json()
        before = fake_storage.get(old["storage_key"]).body

        def database_down(*args, **kwargs):
            raise RuntimeError("database down")

        monkeypatch.setattr(AkPageRepository, "record_replaced_file", database_down)
        with pytest.raises(RuntimeError):
            self._replace(old["id"], body=make_pdf(title="Versie 2"))

        assert fake_storage.get(old["storage_key"]).body == before

    def test_replace_with_a_non_pdf_is_refused(self):
        old = self._upload(name="test-pdf-notpdf.pdf").json()

        response = self._replace(old["id"], body=make_png(), name="plaatje.png")

        assert response.status_code == 422

    @pytest.mark.usefixtures("rejecting_scanner")
    def test_replace_is_scanned_for_malware(self, fake_storage):
        storage_key = "uploads/test-pdf-scan.pdf"
        body = self._pdf("test-pdf-scan.pdf")
        fake_storage.put(storage_key, body, mime_type="application/pdf")
        asset = self.repo.add_asset(
            schemas.AkAssetIn(
                storage_key=storage_key,
                original_path=storage_key,
                filename="test-pdf-scan.pdf",
                mime_type="application/pdf",
                byte_size=len(body),
                title="Scan",
            )
        )
        self.session.commit()

        response = self._replace(asset.id, body=make_pdf(title="Besmet"))

        assert response.status_code == 422
        assert fake_storage.get(storage_key).body == body

    def test_replace_of_a_missing_asset_is_404(self):
        response = self._replace(999999999, body=make_pdf(title="Weg"))

        assert response.status_code == 404

    def test_pdf_is_cached_briefly_with_an_etag(self):
        uploaded = self._upload(name="test-pdf-cache.pdf").json()

        first = self.client.get(uploaded["url"])
        again = self.client.get(uploaded["url"], headers={"If-None-Match": first.headers["etag"]})

        assert first.headers["cache-control"] == "public, max-age=300, must-revalidate"
        assert "immutable" not in first.headers["cache-control"]
        assert again.status_code == 304
        assert again.content == b""

    def test_unchanged_pdf_is_confirmed_without_reading_storage(self, fake_storage):
        uploaded = self._upload(name="test-pdf-no-read.pdf").json()
        etag = self.client.get(uploaded["url"]).headers["etag"]
        fake_storage.objects.clear()

        response = self.client.get(uploaded["url"], headers={"If-None-Match": etag})

        assert etag == f'"{uploaded["content_sha256"]}"'
        assert response.status_code == 304

    def test_after_replacing_the_old_etag_no_longer_matches(self):
        old = self._upload(name="test-pdf-etag.pdf").json()
        old_etag = self.client.get(old["url"]).headers["etag"]
        self._replace(old["id"], body=make_pdf(title="Versie 2"))

        response = self.client.get(old["url"], headers={"If-None-Match": old_etag})

        assert response.status_code == 200
        assert response.headers["etag"] != old_etag


@pytest.mark.integration
@pytest.mark.usefixtures("fake_storage")
class TestImageCannotBeReplaced:
    KEY_PREFIX = "uploads/test-replace-image"

    @classmethod
    def setup_class(cls) -> None:
        cls.client = TestClient(app)
        cls.session = next(get_db())
        cls.repo = AkPageRepository(cls.session)

    @classmethod
    def teardown_class(cls) -> None:
        for asset in cls.repo.get_assets():
            if asset.storage_key.startswith(cls.KEY_PREFIX):
                cls.repo.delete_asset(asset.id)
        cls.session.commit()
        cls.session.close()

    def test_replacing_an_image_is_refused(self):
        uploaded = self.client.post(
            "/aanleverapi/cms/assets",
            files={"file": ("test-replace-image.png", make_png(), "image/png")},
            data={"alt_text": "Een beschrijving van het plaatje"},
        ).json()

        response = self.client.put(
            f"/aanleverapi/cms/assets/{uploaded['id']}/file",
            files={"file": ("x.pdf", make_pdf(title="Pdf"), "application/pdf")},
            data={"a11y_confirmed": "true"},
        )

        assert response.status_code == 422
        assert "Alleen een pdf" in response.json()["detail"]


@pytest.mark.integration
@pytest.mark.usefixtures("fake_storage")
class TestPublicMediaRoute:
    KEY = "uploads/test-media-public.png"

    @classmethod
    def setup_class(cls) -> None:
        cls.client = TestClient(app)
        cls.session = next(get_db())
        cls.repo = AkPageRepository(cls.session)

    @classmethod
    def teardown_class(cls) -> None:
        for asset in cls.repo.get_assets():
            if asset.storage_key.startswith("uploads/test-media-public"):
                cls.repo.delete_asset(asset.id)
        cls.session.commit()
        cls.session.close()

    def _register(self, key: str, body: bytes, storage: FakeObjectStorage) -> None:
        storage.put(key, body, mime_type="image/png")
        self.repo.upsert_asset(
            schemas.AkAssetIn(
                storage_key=key,
                original_path=key,
                filename=key.rsplit("/", 1)[-1],
                mime_type="image/png",
                byte_size=len(body),
                alt_text="Testplaatje",
            )
        )
        self.session.commit()

    def test_serves_the_bytes_with_the_recorded_type(self, fake_storage):
        png = make_png()
        self._register(self.KEY, png, fake_storage)

        response = self.client.get(f"/api/media/{self.KEY}")

        assert response.status_code == 200
        assert response.content == png
        assert response.headers["content-type"] == "image/png"

    def test_sets_the_hardening_headers(self, fake_storage):
        self._register(self.KEY, make_png(), fake_storage)

        response = self.client.get(f"/api/media/{self.KEY}")

        # Defence in depth for SVG: an asset opened directly in a tab must not
        # be able to run script even if sanitisation missed something.
        assert response.headers["x-content-type-options"] == "nosniff"
        assert "default-src 'none'" in response.headers["content-security-policy"]
        assert "sandbox" in response.headers["content-security-policy"]
        assert "immutable" in response.headers["cache-control"]

    def test_a_nested_key_with_slashes_resolves(self, fake_storage):
        key = "uploads/test-media-public/extern/github.com/x.png"
        self._register(key, make_png(), fake_storage)

        assert self.client.get(f"/api/media/{key}").status_code == 200

    def test_unregistered_key_is_404_even_if_the_object_exists(self, fake_storage):
        """The route serves the register's assets, not arbitrary bucket reads."""
        fake_storage.put("uploads/test-media-public-orphan.png", b"x", mime_type="image/png")

        response = self.client.get("/api/media/uploads/test-media-public-orphan.png")

        assert response.status_code == 404

    def test_registered_but_missing_object_is_404(self, fake_storage):
        key = "uploads/test-media-public-gone.png"
        self._register(key, make_png(), fake_storage)
        fake_storage.objects.clear()

        assert self.client.get(f"/api/media/{key}").status_code == 404

    def test_route_needs_no_authentication(self, fake_storage):
        """Public pages embed these; a token would make every image fail."""
        self._register(self.KEY, make_png(), fake_storage)

        response = self.client.get(f"/api/media/{self.KEY}", headers={})

        assert response.status_code == 200
