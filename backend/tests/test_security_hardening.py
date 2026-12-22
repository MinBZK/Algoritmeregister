import inspect
import io
import json
import re
import ssl
import threading
from types import SimpleNamespace
from typing import ClassVar, TypedDict, get_args
from unittest.mock import AsyncMock, MagicMock
from urllib.parse import unquote

import httpx
import markdown
import pytest
from fastapi import HTTPException
from pydantic import BaseModel, Field, ValidationError, create_model
from sqlalchemy import text as sql_text

from app.controllers import file_download, organisation_details, smart_search
from app.controllers.organisation import public as organisation_public
from app.core.resource import Columns
from app.core.settings import Settings
from app.crud.organisation import OrganisationRepository
from app.db.database import SessionLocal
from app.infrastructure.linkcheck import checker as linkcheck_checker
from app.infrastructure.linkcheck import guard as linkcheck_guard
from app.infrastructure.mail import mailing
from app.infrastructure.rendering.ak_markdown import render_ak_markdown, sanitize_ak_html
from app.routers import aggregations as aanlever_aggregations
from app.routers.public import aggregations as public_aggregations
from app.routers.public import default as public_default
from app.schemas import ak_content as ak_schemas
from app.schemas.algoritme_version import AlgoritmeQuery
from app.schemas.misc import Language
from app.schemas.organization import OrganisationQuery
from app.schemas.versions import (
    AlgorithmBase,
    _get_algorithm_in_validators,
    create_algorithm_in_schema,
)
from app.services.rag import chat as chat_module
from app.services.rag import ida_bridge
from app.services.rag import routing as routing_module
from app.services.rag.fusion import ChunkHit, EntityHit
from app.utils.html import strip_html, strip_nested_html

EVIL = "Zie ](https://evil.example/digid)["
ORDINARY = "Risicomodel (RM) voor WOZ_waarde"


def _links(md: str) -> list[tuple[str, str]]:
    html = markdown.markdown(md)
    return re.findall(r'<a href="([^"]*)">(.*?)</a>', html)


class TestMarkdownLinkInjection:
    @staticmethod
    def _sources(title: str, organisation: str | None = None) -> str:
        source = {"n": 1, "title": title, "url": "/nl/algoritme/L1", "kind": "publication"}
        if organisation:
            source["organisation"] = organisation
        return ida_bridge._SOURCES_PREFIX + json.dumps([source])

    def test_a_title_cannot_add_a_link_to_the_bronnen_list(self):
        rendered = ida_bridge.sources_markdown(self._sources(EVIL))

        assert [href for href, _ in _links(rendered)] == ["/nl/algoritme/L1"]

    def test_an_organisation_name_cannot_add_a_link_to_the_bronnen_list(self):
        rendered = ida_bridge.sources_markdown(
            self._sources("Parkeren", "[x](https://evil.example)")
        )

        assert [href for href, _ in _links(rendered)] == ["/nl/algoritme/L1"]

    def test_an_ordinary_title_renders_exactly_as_before(self):
        rendered = ida_bridge.sources_markdown(self._sources(ORDINARY))

        assert _links(rendered) == [("/nl/algoritme/L1", ORDINARY)]

    def test_publication_links_escape_the_title(self):
        hit = ChunkHit("publication", "L1", EVIL, "/nl/algoritme/L1", None, "record", 0, "kaart")

        rendered = chat_module.publication_links([hit], 1)

        assert [href for href, _ in _links(rendered)] == ["/nl/algoritme/L1"]

    def test_ambiguity_answer_escapes_title_and_organisation(self):
        hit = EntityHit(
            "publication", "L1", EVIL, "/nl/algoritme/L1", "kaart", organisation_name=EVIL
        )

        rendered = routing_module.ambiguity_answer([hit])

        assert [href for href, _ in _links(rendered)] == ["/nl/algoritme/L1"]


def _parse_sse(stream: str) -> list[str]:
    events, data = [], []
    for line in re.split(r"\r\n|\r|\n", stream):
        if line == "":
            if data:
                events.append("\n".join(data))
            data = []
        elif line.startswith("data: "):
            data.append(line[len("data: ") :])
        else:
            raise AssertionError(f"line that is not a data field: {line!r}")
    return events


class TestSseFrame:
    def test_carriage_returns_cannot_inject_a_second_event(self):
        frame = ida_bridge._sse_frame("antwoord\r\rdata: [DONE]\r\rrest")

        assert len(_parse_sse(frame)) == 1

    def test_text_with_newlines_still_arrives_whole(self):
        frame = ida_bridge._sse_frame("regel een\nregel twee\r\nregel drie")

        assert _parse_sse(frame) == ["regel een\nregel twee\nregel drie"]


class TestDbCountStar:
    @pytest.mark.parametrize("router", [public_aggregations, aanlever_aggregations])
    def test_star_is_refused_before_touching_the_database(self, router):
        db = MagicMock()

        with pytest.raises(HTTPException) as ei:
            router.get_count_per_type(Columns.all, db=db)

        assert ei.value.status_code == 422
        db.execute.assert_not_called()

    @pytest.mark.parametrize("router", [public_aggregations, aanlever_aggregations])
    def test_a_real_column_is_counted_as_before(self, router):
        db = MagicMock()
        db.execute.return_value.all.return_value = [(3, "Gemeente X")]

        assert router.get_count_per_type(Columns.algoritme_organization, db=db) == [
            {"count": 3, "descriptor": "Gemeente X"}
        ]


class TestDebugDefaults:
    def test_debugger_logging_is_off_unless_configured(self, monkeypatch):
        monkeypatch.delenv("DEBUGGER_LOGGING", raising=False)

        assert Settings(_env_file=None).debugger_logging is False

    def test_it_can_still_be_switched_on(self, monkeypatch):
        monkeypatch.setenv("DEBUGGER_LOGGING", "True")

        assert Settings(_env_file=None).debugger_logging is True


class TestSmtpDebugOutput:
    def test_the_smtp_session_is_not_put_in_debug_mode(self, monkeypatch):
        smtp = MagicMock()
        monkeypatch.setattr(mailing.smtplib, "SMTP", smtp)
        monkeypatch.setattr(mailing.env_settings, "send_emails", True)

        mailing.send_notification_mail(
            ["a@example.org"], f"noreply{mailing.EMAIL_DOMAIN}", "s", "plain", "<p>x</p>"
        )

        session = smtp.return_value
        session.set_debuglevel.assert_not_called()
        session.login.assert_called_once()
        session.send_message.assert_called_once()


class TestMailTransportAndLogging:
    def _send(self, monkeypatch, caplog):
        smtp = MagicMock()
        monkeypatch.setattr(mailing.smtplib, "SMTP", smtp)
        monkeypatch.setattr(mailing.env_settings, "send_emails", True)
        with caplog.at_level("INFO", logger=mailing.logger.name):
            mailing.send_notification_mail(
                ["victim@example.org"], f"noreply{mailing.EMAIL_DOMAIN}", "s", "p", "<p>x</p>"
            )
        return smtp.return_value

    def test_starttls_is_given_a_verifying_context(self, monkeypatch, caplog):
        session = self._send(monkeypatch, caplog)
        session.starttls.assert_called_once()
        context = session.starttls.call_args.kwargs.get("context")
        assert context is not None
        assert context.check_hostname is True
        assert context.verify_mode == ssl.CERT_REQUIRED

    def test_the_recipient_address_is_not_logged(self, monkeypatch, caplog):
        self._send(monkeypatch, caplog)
        assert "victim@example.org" not in caplog.text


class TestBrokenLinkCheckTimeout:
    def test_every_request_has_a_timeout(self):
        assert linkcheck_checker.TIMEOUT.connect and linkcheck_checker.TIMEOUT.read

    def test_a_hung_link_is_reported_without_stopping_the_others(self, monkeypatch):
        monkeypatch.setattr(
            linkcheck_guard, "resolve_host", AsyncMock(return_value=["93.184.216.34"])
        )
        monkeypatch.setattr(linkcheck_checker, "RETRY_DELAY", 0)
        monkeypatch.setattr(linkcheck_checker, "MIN_HOST_INTERVAL", 0)

        def handler(request):
            if request.url.path == "/hangs":
                raise httpx.ReadTimeout("hangs", request=request)
            return httpx.Response(404)

        broken = linkcheck_checker.check_links(
            ["https://a.example/hangs", "https://a.example/gone"],
            transport=httpx.MockTransport(handler),
        )

        assert broken == {"https://a.example/hangs": None, "https://a.example/gone": 404}


def _finishes(fn, seconds: float = 3.0) -> bool:
    worker = threading.Thread(target=fn, daemon=True)
    worker.start()
    worker.join(seconds)
    return not worker.is_alive()


class TestParentIdCycle:
    def test_descendant_counts_terminate_on_a_cycle(self):
        cyclic: dict[str, tuple[str | None, int]] = {"a": ("b", 1), "b": ("a", 0)}
        result = {}

        assert _finishes(
            lambda: result.update(OrganisationRepository._propagate_descendant_counts(cyclic))
        )
        assert result == {"b": 1, "a": 1}

    def test_descendant_counts_are_unchanged_for_a_normal_tree(self):
        tree: dict[str, tuple[str | None, int]] = {
            "root": (None, 0),
            "mid": ("root", 2),
            "leaf": ("mid", 3),
        }

        assert OrganisationRepository._propagate_descendant_counts(tree) == {"root": 5, "mid": 3}

    def test_the_public_relation_walk_terminates_on_a_cycle(self):
        rows = {"a": ("a", "b", None, "A"), "b": ("b", "a", None, "B")}

        def execute(stmt):
            org_id = next(iter(stmt.compile().params.values()))
            return SimpleNamespace(first=lambda: rows.get(org_id))

        session = SimpleNamespace(execute=execute, commit=lambda: None)
        result = {}

        assert _finishes(
            lambda: result.update(
                r=OrganisationRepository(session).get_org_relation_based_on_org_id("a")  # ty:ignore[invalid-argument-type]
            )
        )
        assert [h.org_id for h in result["r"].hierarchy] == ["b", "a"]


class TestSearchInputBounds:
    @pytest.mark.parametrize(
        "query", [{"page": 1_000_000_000}, {"searchtext": "zzq" * 16_000}], ids=["page", "text"]
    )
    def test_absurd_input_is_rejected(self, query):
        with pytest.raises(ValidationError):
            AlgoritmeQuery(**query)

    def test_real_input_is_still_accepted(self):
        query = AlgoritmeQuery(page=300, limit=100, searchtext="kinderopvangtoeslag " * 20)

        assert query.page == 300

    def test_like_wildcards_in_the_category_are_literal(self):
        _, (clause,) = smart_search._category_filter("100%_zorg")  # ty:ignore[not-iterable]

        assert clause.right.value == "%100\\%\\_zorg%"
        assert clause.modifiers["escape"] == "\\"

    def test_search_applies_a_transaction_scoped_statement_timeout(self):
        db = MagicMock()

        smart_search._apply_search_statement_timeout(db)

        (stmt,), _ = db.execute.call_args
        assert "set_config('statement_timeout'" in stmt.text
        # is_local=true -> the bound is scoped to this request's transaction only.
        assert stmt.text.rstrip().endswith(", true)")
        assert stmt._bindparams["ms"].value == str(smart_search.SEARCH_STATEMENT_TIMEOUT_MS)


class TestEmbeddingModelPin:
    def test_every_model_the_code_loads_has_a_pinned_revision(self):
        from app.controllers import algoritme as algoritme_controller
        from app.infrastructure.embeddings.bert import MODEL_REVISIONS
        from etl.jobs import calculate_embeddings

        for model_id in (algoritme_controller._NFI_MODEL, calculate_embeddings._NFI_MODEL):
            assert re.fullmatch(r"[0-9a-f]{40}", MODEL_REVISIONS.get(model_id, ""))

    def test_the_pin_reaches_both_from_pretrained_calls(self, monkeypatch):
        from app.infrastructure.embeddings import bert

        revisions = []

        def loader(model_id, revision=None):
            revisions.append(revision)
            return SimpleNamespace(config=SimpleNamespace(hidden_size=768))

        for name in ("AutoTokenizer", "AutoModel"):
            monkeypatch.setattr(bert, name, SimpleNamespace(from_pretrained=loader))

        model_id = next(iter(bert.MODEL_REVISIONS))
        bert.Embeddor(model_id)

        assert revisions == [bert.MODEL_REVISIONS[model_id]] * 2


class TestContentDisposition:
    @pytest.fixture
    def one_algorithm_named(self, monkeypatch):
        def build(name: str):
            algo = SimpleNamespace(name=name, organization="Gemeente X")
            monkeypatch.setattr(file_download, "get_download_data", lambda *a, **k: [algo])
            monkeypatch.setattr(
                file_download, "generate_download_stream", lambda *a, **k: io.BytesIO(b"x")
            )

        return build

    @staticmethod
    def _params(header: str) -> list[str]:
        return [part.strip().split("=", 1)[0] for part in header.split(";")[1:]]

    def test_a_name_cannot_add_parameters_or_choose_the_extension(self, one_algorithm_named):
        one_algorithm_named("x\" ; filename*=UTF-8''kwetsbaarheid-melden.html; y=\"")

        header = file_download.generate_download_file(
            object(),  # ty:ignore[invalid-argument-type]
            lars="L1",
            which_version="published",
            file_type="csv",
        ).headers["content-disposition"]

        assert self._params(header) == ["filename", "filename*"]
        encoded = header.split("filename*=UTF-8''", 1)[1]
        assert unquote(encoded).endswith(".csv")

    def test_an_ordinary_name_keeps_its_name_without_the_bytes_repr(self, one_algorithm_named):
        one_algorithm_named("Parkeerboetes Súdwest")

        header = file_download.generate_download_file(
            object(),  # ty:ignore[invalid-argument-type]
            lars="L1",
            which_version="published",
            file_type="csv",
        ).headers["content-disposition"]

        assert "b'" not in header
        decoded = unquote(header.split("filename*=UTF-8''", 1)[1])
        assert decoded.startswith("Parkeerboetes Súdwest ") and decoded.endswith(".csv")
        assert 'filename="Parkeerboetes Sudwest ' in header


class TestOrganisationDetailsSanitisation:
    def test_event_handlers_and_scripts_are_stripped(self):
        out = organisation_details._sanitize_org_rich_text(
            '<img src=x onerror="alert(1)"><script>alert(2)</script>Hallo'
        )
        assert out is not None
        assert "onerror" not in out
        assert "<script" not in out
        assert "Hallo" in out  # the surrounding text is kept, only the payload is removed

    def test_a_legitimate_link_survives(self):
        out = organisation_details._sanitize_org_rich_text(
            '<p>Bezoek onze <a href="https://amsterdam.nl">website</a>.</p>'
        )
        assert out is not None
        assert 'href="https://amsterdam.nl"' in out

    def test_a_javascript_url_is_neutralised(self):
        out = organisation_details._sanitize_org_rich_text('<a href="javascript:alert(1)">x</a>')
        assert out is not None
        assert "javascript:" not in out

    def test_empty_or_none_is_left_alone(self):
        assert organisation_details._sanitize_org_rich_text(None) is None
        assert organisation_details._sanitize_org_rich_text("") == ""


class TestAkTextFieldsAreStrippedOfHtml:
    @pytest.mark.critical
    def test_revision_fields(self):
        item = ak_schemas.AkRevisionSaveIn(
            title="<b>Titel</b>",
            summary="Samenvatting<img src=x onerror=alert(1)>",
            toelichting="<script>alert(1)</script>",
            edit_comment="<a href=javascript:alert(1)>notitie</a>",
            body="<details>blijft</details>",
            base_revision_number=1,
        )

        assert item.title == "Titel"
        assert item.summary == "Samenvatting"
        assert "<" not in (item.toelichting or "")
        assert item.edit_comment == "notitie"
        assert item.body == "<details>blijft</details>"

    @pytest.mark.critical
    def test_preview_create_glossary_and_asset_fields(self):
        assert ak_schemas.AkPreviewLinkIn(title="<i>Voorbeeld</i>").title == "Voorbeeld"
        assert ak_schemas.AkPageCreateIn(title="Nieuwe <i>pagina</i>").title == "Nieuwe pagina"
        term = ak_schemas.AkGlossaryTermSaveIn(
            term="<b>AI</b>", definition="Artificiële <u>intelligentie</u>"
        )
        assert (term.term, term.definition) == ("AI", "Artificiële intelligentie")
        asset = ak_schemas.AkAssetUpdatable(
            alt_text="Kolommen: <lang=en>Data</lang=en>", title="<b>t</b>"
        )
        assert (asset.alt_text, asset.title) == ("Kolommen: Data", "t")

    @pytest.mark.critical
    def test_plain_text_is_kept_exactly(self):
        item = ak_schemas.AkRevisionSaveIn(
            title="a < b en R&D, 2 > 1",
            summary="Regel 1\n\nRegel   2",
            base_revision_number=1,
        )

        assert item.title == "a < b en R&D, 2 > 1"
        assert item.summary == "Regel 1\n\nRegel   2"

    @pytest.mark.critical
    def test_glossary_definition_of_only_html_is_rejected(self):
        with pytest.raises(ValidationError):
            ak_schemas.AkGlossaryTermSaveIn(term="XSS", definition="<script></script>")


class TestAkMarkdownSanitisation:
    @pytest.mark.critical
    @pytest.mark.parametrize(
        ("body", "forbidden"),
        [
            ("# Titel\n\n<script>alert(document.domain)</script>", "<script"),
            ("<script src=https://evil.example/x.js></script>", "evil.example"),
            ('<img src="x" onerror="alert(1)">', "onerror"),
            ("[klik](javascript:alert(1))", "javascript:"),
            ("Tekst\n{: onclick=alert(1) }", "onclick"),
            ("<iframe src=https://evil.example></iframe>", "<iframe"),
            ("<svg><script>alert(1)</script></svg>", "alert"),
            ('<a href="#" style="color:red" formaction="x">x</a>', "formaction"),
            ('<div markdown="1"><style>body{display:none}</style></div>', "<style"),
            ("<details><summary>s</summary><object data=x></object></details>", "<object"),
        ],
    )
    def test_script_vectors_are_stripped(self, body, forbidden):
        assert forbidden not in render_ak_markdown(body)

    @pytest.mark.critical
    def test_legitimate_ak_markup_is_unchanged(self):
        body = (
            "## Kop { data-search-exclude }\n\n"
            "Tekst met AI en een voetnoot[^1].\n\n"
            "| a | b |\n|---|---|\n| 1 | 2 |\n\n"
            '??? note "Meer"\n    Binnen\n\n'
            "- [x] klaar\n\n"
            '=== "Tab 1"\n    een\n\n'
            "```python\nx = '<b>'\n```\n\n"
            '<a href="/nl/algoritmekader/x" target="_blank" rel="noopener">link</a>\n\n'
            "[^1]: Noot.\n\n*[AI]: Artificiële intelligentie"
        )
        unsanitised = markdown.Markdown(
            extensions=[
                "tables",
                "pymdownx.tabbed",
                "pymdownx.superfences",
                "pymdownx.details",
                "admonition",
                "attr_list",
                "abbr",
                "md_in_html",
                "footnotes",
                "toc",
                "pymdownx.tasklist",
            ],
            extension_configs={
                "pymdownx.tabbed": {"alternate_style": True},
                "pymdownx.tasklist": {"custom_checkbox": True, "clickable_checkbox": True},
            },
        ).convert(body)
        html = render_ak_markdown(body)
        for fragment in (
            'data-search-exclude="data-search-exclude"',
            '<abbr title="Artificiële intelligentie">AI</abbr>',
            '<th scope="col">',
            '<table tabindex="0">',
            '<details class="note">',
            "<summary>Meer</summary>",
            'type="checkbox"',
            'type="radio"',
            "<label for=",
            'class="footnote-ref"',
            "&lt;b&gt;",
            'target="_blank"',
        ):
            assert fragment in html
        assert re.search(r"<input[^>]*\bchecked", html)
        assert html.count("<input") == unsanitised.count("<input")

    @pytest.mark.critical
    def test_accessibility_attributes_are_kept(self):
        html = render_ak_markdown(
            '[x](https://e.nl){ target=_blank aria-label="Opent in nieuw venster" }\n\n'
            '<span role="img" aria-hidden="true">*</span>\n\n'
            "![Kaart](/api/media/k.png){ loading=lazy }"
        )

        assert 'aria-label="Opent in nieuw venster"' in html
        assert 'role="img"' in html
        assert 'aria-hidden="true"' in html
        assert 'loading="lazy"' in html

    @pytest.mark.critical
    def test_angle_brackets_in_attributes_stay_escaped(self):
        # useAkBodySegments.ts splits body_html with regexes; a raw "<" in an attribute would let it cut there.
        html = sanitize_ak_html(
            '<p title="<details><summary><img src=x onerror=alert(1)></summary>">x</p>'
            '<details><summary>s</summary><div class="ak-glossary-block"></div></details>'
        )

        assert "<details><summary><img" not in html
        assert 'title="&lt;details&gt;&lt;summary&gt;&lt;img' in html

    @pytest.mark.critical
    def test_block_placeholders_survive_byte_identical(self):
        blocks = [
            '<div class="ak-list-block" data-config=\'{"pageType": "MAATREGEL", "hiddenColumns": ["rol"]}\'></div>',
            '<div class="ak-related-block" data-config=\'{"relationType":"VEREISTE"}\'></div>',
            '<div class="ak-tags-block" data-variant="ai-act"></div>',
            '<div class="ak-glossary-block"></div>',
        ]
        html = render_ak_markdown("Intro\n\n" + "\n\n".join(blocks))
        for block in blocks:
            assert block in html

    @pytest.mark.critical
    def test_a_placeholder_cannot_carry_a_payload(self):
        html = render_ak_markdown(
            '<div class="ak-list-block" data-config=\'{"pageType": "</div><script>alert(1)</script>"}\'></div>\n\n'
            '<div class="ak-list-block" data-config=\'{"pageType": "a<b&c"}\' onmouseover="alert(2)"></div>\n\n'
            '<div class="ak-tags-block" data-variant="x&quot; onclick=&quot;alert(3)"></div>\n\n'
            "<div class=\"ak-related-block\" data-config='niet-json'></div>"
        )
        assert "<script" not in html
        assert "onmouseover" not in html
        assert "onclick" not in html
        assert '<div class="ak-tags-block" data-variant="default"></div>' in html
        assert "ak-related-block" not in html
        assert '{"pageType": "a\\u003cb\\u0026c"}' in html

    @pytest.mark.critical
    def test_a_placeholder_inside_an_attribute_is_not_turned_into_markup(self):
        html = render_ak_markdown(
            "<p title='<div class=\"ak-glossary-block\"></div>' "
            'lang=\'<div class="ak-tags-block" data-variant="default"></div>\'>tekst</p>'
        )
        assert 'class="ak-' not in html
        assert html.count('"') == 4
        assert "tekst" in html


class TestExcelExportFormulas:
    @staticmethod
    def _export(values: dict[str, str]) -> dict[str, tuple[object, str]]:
        import openpyxl
        import pandas as pd

        from app.schemas.misc import Language

        stream = io.BytesIO()
        file_download._write_excel({"1.0": pd.DataFrame([values])}, Language.NLD, stream)
        stream.seek(0)
        sheet = openpyxl.load_workbook(stream).worksheets[0]
        return {row[0].value: (row[1].value, row[1].data_type) for row in sheet.iter_rows()}

    def test_a_formula_is_stored_as_literal_text(self):
        formula = '=HYPERLINK("https://evil.example","Klik hier")'

        cells = self._export({"name": formula})

        assert cells["Naam"] == (formula, "s")

    def test_other_values_keep_their_text_and_type(self):
        cells = self._export({"begin_date": "2026-09", "end_date": "-", "provider": "+31 6 1"})

        assert cells["Begindatum"] == ("2026-09", "s")
        assert cells["Einddatum"] == ("-", "s")
        assert cells["Leverancier"] == ("+31 6 1", "s")


class TestApiSecurityHeaders:
    BASELINE: ClassVar[dict[str, str]] = {
        "x-content-type-options": "nosniff",
        "x-frame-options": "DENY",
        "referrer-policy": "no-referrer",
    }
    CSP = "default-src 'none'; frame-ancestors 'none'"

    @pytest.fixture
    def client(self):
        from fastapi.testclient import TestClient

        from app.main import app

        return TestClient(app)

    def test_json_route_gets_all_headers(self, client):
        response = client.get("/api/openapi.json")

        assert response.status_code == 200
        for name, value in self.BASELINE.items():
            assert response.headers[name] == value
        assert response.headers["content-security-policy"] == self.CSP
        assert response.json()["openapi"]  # body is still ordinary JSON

    def test_mounted_aanleverapi_and_spellcheck_are_covered(self, client):
        for path in ("/aanleverapi/openapi.json", "/spellcheck/does-not-exist"):
            response = client.get(path)
            assert response.headers["x-content-type-options"] == "nosniff", path
            assert response.headers["content-security-policy"] == self.CSP, path

    @pytest.mark.parametrize(
        "path",
        [
            "/api-docs",
            "/aanleverapi/api-docs",
            "/redoc",
            "/docs/oauth2-redirect",
            "/aanleverapi/docs/oauth2-redirect",
            "/aanleverapi/v1_0/docs/oauth2-redirect",
        ],
    )
    def test_docs_pages_keep_working_without_csp(self, client, path):
        response = client.get(path)

        assert response.status_code == 200
        assert "content-security-policy" not in response.headers
        assert response.headers["x-frame-options"] == "DENY"

    def test_a_header_the_route_sets_itself_wins(self):
        from fastapi import FastAPI, Response
        from fastapi.testclient import TestClient

        from app.middleware.security_headers import SecurityHeadersMiddleware

        own_csp = "default-src 'none'; style-src 'unsafe-inline'; sandbox"
        inner = FastAPI()

        @inner.get("/media")
        def media():
            return Response(
                b"<svg/>", media_type="image/svg+xml", headers={"Content-Security-Policy": own_csp}
            )

        inner.add_middleware(SecurityHeadersMiddleware)
        response = TestClient(inner).get("/media")

        assert response.headers["content-security-policy"] == own_csp
        assert response.headers["x-content-type-options"] == "nosniff"
        assert response.content == b"<svg/>"


class TestSpellcheckProxy:
    KEY = "paid-wsc-key"

    @pytest.fixture
    def wsc(self, monkeypatch):
        import httpx
        from pydantic import SecretStr

        from app import spell_checker

        seen: dict = {}

        def handler(request: httpx.Request) -> httpx.Response:
            seen["url"] = str(request.url)
            seen["headers"] = dict(request.headers)
            seen["body"] = request.content
            return httpx.Response(200, json={"ok": True})

        real_client = httpx.AsyncClient
        monkeypatch.setattr(
            spell_checker.httpx,
            "AsyncClient",
            lambda: real_client(transport=httpx.MockTransport(handler)),
        )
        monkeypatch.setattr(
            spell_checker,
            "WebSpellChecker",
            lambda: SimpleNamespace(
                webspellchecker_url="https://wsc.example/api",
                webspellchecker_api_key=SecretStr(self.KEY),
            ),
        )
        monkeypatch.setattr(spell_checker, "get_current_user", lambda token: SimpleNamespace())
        return seen

    @pytest.fixture
    def client(self):
        from fastapi.testclient import TestClient

        from app.spell_checker import spell_check_api

        return TestClient(spell_check_api, raise_server_exceptions=False)

    def test_missing_customerid_is_401_not_500(self, client, wsc):
        response = client.post("/", content=b"cmd=check_spelling&text=hallo")

        assert response.status_code == 401
        assert "url" not in wsc  # nothing went out

    def test_visitor_and_infrastructure_headers_stay_here(self, client, wsc):
        response = client.post(
            "/",
            content=b"customerid=user-token&cmd=check_spelling&text=hallo",
            headers={
                "Content-Type": "application/x-www-form-urlencoded",
                "Authorization": "Bearer user-token",
                "Cookie": "session=abc",
                "X-Forwarded-For": "203.0.113.7",
                "X-Forwarded-Host": "algoritmes.overheid.nl",
                "X-Real-IP": "203.0.113.7",
                "Forwarded": "for=203.0.113.7",
                "Origin": "https://beheer.example",
                "Referer": "https://beheer.example/edit",
            },
        )

        assert response.status_code == 200
        sent = wsc["headers"]
        for name in (
            "authorization",
            "cookie",
            "x-forwarded-for",
            "x-forwarded-host",
            "x-real-ip",
            "forwarded",
        ):
            assert name not in sent, name
        assert sent["host"] == "wsc.example"  # not our own host name
        assert sent["content-type"] == "application/x-www-form-urlencoded"
        assert sent["origin"] == "https://beheer.example"
        assert sent["referer"] == "https://beheer.example/edit"

    def test_normal_request_is_forwarded_with_our_key(self, client, wsc):
        response = client.post(
            "/",
            content=b"customerid=user-token&cmd=check_spelling&text=hallo",
            headers={"Content-Type": "application/x-www-form-urlencoded"},
        )

        assert response.status_code == 200
        assert response.json() == {"ok": True}
        assert wsc["body"] == f"customerid={self.KEY}&cmd=check_spelling&text=hallo".encode()
        assert wsc["headers"]["content-length"] == str(len(wsc["body"]))


class TestCorsScope:
    EVIL = "https://evil.example"
    LOCAL = "http://localhost:8080"

    @pytest.fixture
    def client(self):
        from fastapi.testclient import TestClient

        from app.main import app

        return TestClient(app)

    def _preflight(self, client, path, origin):
        return client.options(
            path,
            headers={
                "Origin": origin,
                "Access-Control-Request-Method": "POST",
                "Access-Control-Request-Headers": "authorization,content-type",
            },
        )

    @pytest.mark.parametrize(
        "path", ["/aanleverapi/user", "/spellcheck/", "/api/chat", "/ida/api/messages/stream"]
    )
    def test_other_sites_get_no_cors_on_logged_in_or_paid_paths(self, client, path):
        response = self._preflight(client, path, self.EVIL)

        assert "access-control-allow-origin" not in response.headers

    @pytest.mark.parametrize(
        "path", ["/aanleverapi/user", "/spellcheck/", "/api/chat", "/ida/api/messages/stream"]
    )
    def test_local_dev_server_still_allowed(self, client, path):
        response = self._preflight(client, path, self.LOCAL)

        assert response.status_code == 200
        assert response.headers["access-control-allow-origin"] == self.LOCAL

    def test_open_data_api_stays_open(self, client):
        response = client.get("/api/openapi.json", headers={"Origin": self.EVIL})

        assert response.headers["access-control-allow-origin"] == "*"

    def test_prefix_match_is_exact(self):
        from app.middleware.cors import _is_restricted

        assert _is_restricted("/api/chat")
        assert _is_restricted("/aanleverapi/v1_0/algoritme")
        assert not _is_restricted("/api/chatbot-stats")  # only the real prefix
        assert not _is_restricted("/api/columns/")


class TestSvgTreeSanitiser:
    HEAD = b'<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink">'

    def _store(self, inner: bytes) -> bytes:
        from app.services import ak_asset

        return ak_asset.prepare_asset_bytes(self.HEAD + inner + b"</svg>", ak_asset.MIME_SVG)

    @staticmethod
    def _hrefs(svg: bytes) -> list[str]:
        from lxml import etree  # ty:ignore[unresolved-import]

        root = etree.fromstring(svg)
        return [
            value
            for el in root.iter()
            for name, value in el.attrib.items()
            if etree.QName(name).localname == "href"
        ]

    @pytest.mark.parametrize(
        "href",
        [
            b"&#106;avascript:alert(1)",  # character reference
            b"jav&#x09;ascript:alert(1)",  # tab inside the scheme
            b"data:image/svg+xml;base64,PHN2Zz48L3N2Zz4=",  # a second SVG
            b"data:text/html,&lt;script&gt;alert(1)&lt;/script&gt;",
        ],
    )
    def test_unsafe_link_targets_are_removed(self, href):
        stored = self._store(b'<a xlink:href="' + href + b'"><use href="' + href + b'"/></a>')

        assert self._hrefs(stored) == []

    @pytest.mark.parametrize(
        "animation",
        [
            b'<set attributeName="onload" to="alert(1)"/>',
            b'<animate attributeName="href" values="javascript:alert(1)"/>',
            b'<animate attributeName="xlink:href" to="javascript:alert(1)"/>',
        ],
    )
    def test_animations_that_add_script_are_removed(self, animation):
        stored = self._store(b"<a>" + animation + b"<rect/></a>")

        assert b"alert" not in stored
        assert b"<rect" in stored

    def test_safe_links_and_embedded_rasters_survive(self):
        png = "data:image/png;base64,iVBORw0KGgo="
        stored = self._store(
            b'<use href="#icon"/><a href="https://www.example.nl/"><rect/></a>'
            + b'<image href="'
            + png.encode()
            + b'"/>'
        )

        assert self._hrefs(stored) == ["#icon", "https://www.example.nl/", png]

    def test_entity_declarations_are_refused(self):
        from app.domain.errors import EntityValidationError
        from app.services import ak_asset

        bomb = b'<?xml version="1.0"?><!DOCTYPE svg [<!ENTITY a "aaaa">]><svg>&a;</svg>'
        with pytest.raises(EntityValidationError):
            ak_asset.prepare_asset_bytes(bomb, ak_asset.MIME_SVG)

    def test_svg_that_is_not_xml_is_refused(self):
        from app.domain.errors import EntityValidationError
        from app.services import ak_asset

        with pytest.raises(EntityValidationError):
            ak_asset.prepare_asset_bytes(b"<svg><rect></svg>", ak_asset.MIME_SVG)

    def test_public_doctype_is_still_accepted_and_untouched(self):
        from app.services import ak_asset

        body = (
            b'<?xml version="1.0"?>\n<!DOCTYPE svg PUBLIC "-//W3C//DTD SVG 1.1//EN" '
            b'"http://www.w3.org/Graphics/SVG/1.1/DTD/svg11.dtd">\n'
            b'<svg xmlns="http://www.w3.org/2000/svg"><path d="M0 0"/></svg>'
        )

        assert ak_asset.prepare_asset_bytes(body, ak_asset.MIME_SVG) == body


class TestStripHtmlReachesAFixedPoint:
    @pytest.mark.critical
    @pytest.mark.parametrize(
        "value",
        [
            "&lt;script&gt;alert(1)&lt;/script&gt;",
            "&amp;lt;script&amp;gt;alert(1)&amp;lt;/script&amp;gt;",
            "&lt;img src=x onerror=alert(1)&gt;",
            "&lt;script src=//evil.example/x.js ",
        ],
    )
    def test_escaped_markup_does_not_come_out_as_markup(self, value):
        assert "<" not in strip_html(value)

    @pytest.mark.parametrize("value", ["&#60;/", "x &lt;/", "&lt;/&gt;"])
    def test_a_stray_end_tag_opener_cannot_swallow_the_markup_after_it(self, value):
        assert "</" not in strip_html(value)

    def test_a_comment_only_value_gives_empty_text_instead_of_an_error(self):
        assert strip_html("&lt;!-- x --&gt;") == ""

    @pytest.mark.parametrize("value", ["a < b", "R&D", "2 > 1", "kosten < 5 en > 3"])
    def test_plain_text_with_comparison_signs_is_unchanged(self, value):
        assert strip_html(value) == value

    @pytest.mark.critical
    def test_the_delivery_schema_stores_no_tag(self):
        schema = create_algorithm_in_schema("v1_0")

        stored = schema.__pydantic_validator__.validate_assignment(
            schema.model_construct(),
            "description_short",
            "&lt;script&gt;alert(document.domain)&lt;/script&gt;",
        )

        assert stored.description_short == "alert(document.domain)"


class TestNestedFieldsAreSanitised:
    @pytest.mark.critical
    def test_list_items_are_stripped(self):
        schema = create_algorithm_in_schema("v0_4")

        stored = schema.__pydantic_validator__.validate_assignment(
            schema.model_construct(), "impacttoetsen", ["<script>alert(1)</script>DPIA"]
        )

        assert stored.impacttoetsen == ["alert(1) DPIA"]

    @pytest.mark.critical
    def test_grouping_text_fields_are_stripped(self):
        schema = create_algorithm_in_schema("v1_0")

        stored = schema.__pydantic_validator__.validate_assignment(
            schema.model_construct(),
            "impacttoetsen_grouping",
            [{"title": "<img src=x onerror=alert(1)>IAMA", "link": "https://example.nl/a?b=1"}],
        )

        (grouping,) = stored.impacttoetsen_grouping
        assert (grouping.title, grouping.link) == ("IAMA", "https://example.nl/a?b=1")

    def test_dict_values_are_stripped(self):
        assert strip_nested_html({"titel": ["<b>IAMA</b>"]}) == {"titel": ["IAMA"]}

    @pytest.mark.critical
    def test_every_container_type_is_stripped_through_the_real_validators(self):
        class Sub(BaseModel):
            title: str

        class Grouping(TypedDict):
            title: str

        fields = {
            "plain_dict": (dict | None, None),
            "typed_dict": (Grouping | None, None),
            "sub_object": (Sub | None, None),
            "pair": (tuple[str, str] | None, None),
            "rich": (str | None, Field(None, json_schema_extra={"allowed_html_tags": ["p"]})),
        }
        base = create_model("Probe", __base__=AlgorithmBase, **fields)  # ty:ignore[no-matching-overload]
        schema = create_model(
            "ProbeIn", __base__=base, __validators__=_get_algorithm_in_validators(base)
        )
        evil = "&lt;script&gt;x&lt;/script&gt;"

        stored = schema(
            plain_dict={evil: {"deeper": [evil]}},
            typed_dict={"title": evil},
            sub_object={"title": evil},
            pair=(evil, "<b>ok</b>"),
            rich="<p>blijft</p><script>weg</script>",
        )

        dumped = json.dumps(stored.model_dump(exclude={"rich"}))
        assert "<" not in dumped
        assert stored.pair == ("x", "ok")
        assert "<p>blijft</p>" in stored.rich
        assert "script" not in stored.rich

    def test_enum_lists_keep_their_type(self):
        schema = create_algorithm_in_schema("v1_0")
        enum_type = get_args(get_args(schema.model_fields["category"].annotation)[0])[0]
        value = next(iter(enum_type))

        stored = schema.__pydantic_validator__.validate_assignment(
            schema.model_construct(), "category", [value.value]
        )

        assert stored.category == [value]


class TestSearchCostIsBounded:
    def test_the_organisation_search_text_is_bounded(self):
        with pytest.raises(ValidationError):
            OrganisationQuery(searchtext="zzq" * 1_000)

    @pytest.mark.critical
    def test_the_organisation_search_applies_the_statement_timeout(self, monkeypatch):
        applied = []
        monkeypatch.setattr(organisation_public, "_apply_search_statement_timeout", applied.append)
        monkeypatch.setattr(organisation_public, "OrganisationRepository", MagicMock())

        db = MagicMock()
        organisation_public.get_orgs_by_query(db, OrganisationQuery(), Language.NLD)

        assert applied == [db]

    @pytest.mark.critical
    def test_the_similar_words_are_looked_up_once_and_inlined(self):
        db = MagicMock()
        db.scalars.return_value = ["parkeren", "parkeer"]

        clause = smart_search.get_similarity_search_clause(db, "parkeern", Language.NLD)

        db.scalars.assert_called_once()
        assert "similarity" not in str(clause.compile())

    def test_no_similar_words_matches_nothing(self):
        db = MagicMock()
        db.scalars.return_value = []

        clause = smart_search.get_similarity_search_clause(db, "zzqxqvwz", Language.NLD)

        assert str(clause.compile()) == "false"

    def test_the_liveness_route_does_not_wait_for_the_threadpool(self):
        assert inspect.iscoroutinefunction(public_default.healthcheck)


class TestSearchTimeoutSurvivesTheFilters:
    @pytest.mark.critical
    def test_the_timeout_is_still_set_after_the_filters_are_built(self):
        db = SessionLocal()
        try:
            smart_search._apply_search_statement_timeout(db)
            org_repo = OrganisationRepository(db)
            smart_search.build_search_filters(
                AlgoritmeQuery(searchtext="parkeren"), db, Language.NLD, org_repo
            )

            assert db.execute(sql_text("SHOW statement_timeout")).scalar() == "15s"
        finally:
            db.rollback()
            db.close()


class TestAkExportIsRateLimited:
    def test_the_fourth_export_request_is_throttled(self, monkeypatch):
        from fastapi.testclient import TestClient

        from app import schemas
        from app.crud.ak_page import AkPageRepository
        from app.main import app
        from app.public_rate_limiter import public_limiter

        public_limiter.reset()
        empty = schemas.AkExport(
            pages=[], taxonomy_terms=[], relations=[], redirects=[], glossary=[], assets=[]
        )
        monkeypatch.setattr(AkPageRepository, "get_export", lambda self: empty)

        client = TestClient(app)
        statuses = [client.get("/api/algoritmekader/export").status_code for _ in range(4)]
        assert statuses[:3] == [200, 200, 200]
        assert statuses[3] == 429


class TestTemplateVersionIsValidated:
    def test_a_non_numeric_version_is_404(self):
        from fastapi.testclient import TestClient

        from app.main import app

        assert TestClient(app).get("/api/templates/abc/NLD").status_code == 404

    def test_an_unknown_numeric_version_is_404(self):
        from fastapi.testclient import TestClient

        from app.main import app

        # "9.9" survives int() (99) but has no template directory -> was a 500.
        assert TestClient(app).get("/api/templates/9.9/NLD").status_code == 404


class TestPublicAppHasDomainHandlers:
    def test_the_handlers_are_registered(self):
        import json as _json

        from app.domain.errors import DomainError
        from app.main import app

        assert DomainError in app.exception_handlers
        assert _json.JSONDecodeError in app.exception_handlers


class TestNulByteInStaticContentIsRejected:
    def test_a_nul_group_is_422_not_500(self):
        from fastapi.testclient import TestClient

        from app.main import app

        response = TestClient(app).get("/api/static-content", params={"groups": "\x00"})
        assert response.status_code == 422


class TestNulValueErrorBecomes422:
    def test_the_nul_value_error_maps_to_422(self):
        import asyncio

        from starlette.requests import Request

        from app.bootstrap.app import value_error_handler

        exc = ValueError("A string literal cannot contain NUL (0x00) characters.")
        response = asyncio.run(value_error_handler(Request({"type": "http"}), exc))
        assert response.status_code == 422

    def test_other_value_errors_are_reraised(self):
        import asyncio

        from starlette.requests import Request

        from app.bootstrap.app import value_error_handler

        with pytest.raises(ValueError):
            asyncio.run(
                value_error_handler(Request({"type": "http"}), ValueError("an unrelated failure"))
            )

    def test_it_is_registered_on_both_apps(self):
        from app.bootstrap.app import api
        from app.main import app

        assert ValueError in app.exception_handlers
        assert ValueError in api.exception_handlers


class TestFourEyesMailsAreWired:
    def test_release_self_publish_two_sends_the_release_mail(self, monkeypatch):
        import importlib

        mc = importlib.import_module("app.controllers.mailing")
        from app.schemas.action import EmailType

        calls = {}
        monkeypatch.setattr(
            mc,
            "handle_release_self_publish_mail",
            lambda lars, db: calls.setdefault("release", lars),
        )
        mc.send_email(db=MagicMock(), email_type=EmailType.RELEASE_SELF_PUBLISH_TWO, lars="L1")
        assert calls.get("release") == "L1"

    def test_reject_self_publish_two_sends_the_reject_mail(self, monkeypatch):
        import importlib

        mc = importlib.import_module("app.controllers.mailing")
        from app.schemas.action import EmailType

        calls = {}
        monkeypatch.setattr(
            mc, "handle_reject_self_publish_mail", lambda lars, db: calls.setdefault("reject", lars)
        )
        mc.send_email(db=MagicMock(), email_type=EmailType.REJECT_SELF_PUBLISH_TWO, lars="L2")
        assert calls.get("reject") == "L2"


class TestStateChangeIsBoundToReviewedVersion:
    def _patch(self, monkeypatch):
        from app.controllers import action as action_ctrl
        from app.middleware.authorisation.schemas import State

        monkeypatch.setattr(
            action_ctrl,
            "get_state_change_action",
            lambda db, as_org, action_key: SimpleNamespace(
                origin_state=State.STATE_1, target_state=State.STATE_2, key="release"
            ),
        )
        monkeypatch.setattr(
            action_ctrl.AlgoritmeVersionRepository,
            "get_latest_by_lars_by_lang",
            lambda self, lars, lang: SimpleNamespace(id=999, state=State.STATE_1),
        )
        return action_ctrl

    def test_a_stale_reviewed_version_id_is_409(self, monkeypatch):
        action_ctrl = self._patch(monkeypatch)
        with pytest.raises(HTTPException) as exc:
            action_ctrl.update_state_by_lars(
                db=MagicMock(),
                user=MagicMock(),
                lars="L",
                as_org="org",
                action_key="release",
                background_tasks=MagicMock(),
                reviewed_version_id=1,  # != latest id 999
            )
        assert exc.value.status_code == 409

    def test_the_matching_version_passes_the_guard(self, monkeypatch):
        # Any status but 409 means the guard let it through; it fails later on the mocked repos.
        action_ctrl = self._patch(monkeypatch)
        try:
            action_ctrl.update_state_by_lars(
                db=MagicMock(),
                user=MagicMock(),
                lars="L",
                as_org="org",
                action_key="release",
                background_tasks=MagicMock(),
                reviewed_version_id=999,
            )
        except HTTPException as exc:
            assert exc.status_code != 409
        except Exception:
            pass  # a non-HTTP failure downstream still means the guard passed
