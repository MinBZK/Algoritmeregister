"""Unit tests for the AK media asset rules.

Fixtures are built byte-by-byte rather than read from any real asset.
"""

import re
import struct

import pytest

from app.domain.errors import EntityValidationError
from app.services import ak_asset as service


def make_png(width: int = 40, height: int = 25) -> bytes:
    """A minimal but structurally valid PNG header + IHDR chunk."""
    ihdr_body = struct.pack(">II", width, height) + bytes([8, 6, 0, 0, 0])
    return (
        b"\x89PNG\r\n\x1a\n"
        + struct.pack(">I", len(ihdr_body))
        + b"IHDR"
        + ihdr_body
        + b"\x00\x00\x00\x00IEND\xaeB`\x82"
    )


def make_jpeg(width: int = 120, height: int = 60) -> bytes:
    """SOI, an APP0 segment to be skipped, then a baseline SOF0."""
    app0 = b"\xff\xe0" + struct.pack(">H", 16) + b"JFIF\x00" + b"\x00" * 9
    sof0 = b"\xff\xc0" + struct.pack(">H", 17) + b"\x08" + struct.pack(">HH", height, width)
    return b"\xff\xd8" + app0 + sof0 + b"\x00" * 12 + b"\xff\xd9"


def make_gif(width: int = 7, height: int = 9) -> bytes:
    return b"GIF89a" + struct.pack("<HH", width, height) + b"\x00" * 8


def make_webp_lossy(width: int = 33, height: int = 44) -> bytes:
    payload = b"VP8 " + b"\x00" * 10 + struct.pack("<HH", width, height) + b"\x00" * 8
    return b"RIFF" + struct.pack("<I", len(payload) + 4) + b"WEBP" + payload


class TestSniffImageMimeType:
    @pytest.mark.parametrize(
        ("body", "expected"),
        [
            (make_png(), "image/png"),
            (make_jpeg(), "image/jpeg"),
            (make_gif(), "image/gif"),
            (make_webp_lossy(), "image/webp"),
            (
                b'<?xml version="1.0"?>\n<svg xmlns="http://www.w3.org/2000/svg"></svg>',
                "image/svg+xml",
            ),
            (b"<svg><rect/></svg>" + b" " * 40, "image/svg+xml"),
        ],
    )
    def test_recognises_allowed_types(self, body: bytes, expected: str) -> None:
        assert service.sniff_image_mime_type(body) == expected

    def test_tolerates_bom_and_leading_whitespace_before_svg_root(self):
        body = b"\xef\xbb\xbf\n  <!-- kop -->\n<svg xmlns='x'></svg>"

        # A real file from an editor's tool chain looks like this; refusing it
        # would be a false negative on a legitimate upload.
        assert service.sniff_image_mime_type(body) == "image/svg+xml"

    @pytest.mark.parametrize(
        "body",
        [
            b"",
            b"short",
            b"%PDF-1.7\n%\xe2\xe3\xcf\xd3\ntrailer",
            # A PowerPoint: what a github.com/user-attachments URL returns for
            # the .pptx links in the same corpus, so this is the realistic
            # wrong-type case, not a contrived one.
            b"PK\x03\x04\x14\x00\x06\x00\x08\x00\x00\x00[Content_Types].xml",
            b"<html><body>Not found</body></html>",
        ],
    )
    def test_refuses_everything_else(self, body: bytes) -> None:
        assert service.sniff_image_mime_type(body) is None

    def test_does_not_trust_an_html_error_page_mentioning_svg(self):
        # An error page that happens to contain the word svg must not be
        # mistaken for one -- the `<svg` check is anchored to a real tag.
        body = b"<html><p>svg files are not supported here</p></html>"

        assert service.sniff_image_mime_type(body) is None


class TestReadImageDimensions:
    @pytest.mark.parametrize(
        ("body", "mime_type", "expected"),
        [
            (make_png(40, 25), "image/png", (40, 25)),
            (make_jpeg(120, 60), "image/jpeg", (120, 60)),
            (make_gif(7, 9), "image/gif", (7, 9)),
            (make_webp_lossy(33, 44), "image/webp", (33, 44)),
        ],
    )
    def test_reads_dimensions_per_format(self, body, mime_type, expected) -> None:
        assert service.read_image_dimensions(body, mime_type) == expected

    def test_jpeg_skips_preceding_segments(self):
        """The frame size is not at a fixed offset -- APP0 has to be walked past."""
        assert service.read_image_dimensions(make_jpeg(800, 600), "image/jpeg") == (800, 600)

    @pytest.mark.parametrize(
        ("body", "mime_type"),
        [
            (b"<svg width='2em'></svg>", "image/svg+xml"),  # no pixel size at all
            (b"\x89PNG\r\n\x1a\n" + b"\x00" * 4, "image/png"),  # truncated
            (b"\xff\xd8\xff", "image/jpeg"),  # truncated
            (make_png(), "image/tiff"),  # unsupported type
        ],
    )
    def test_returns_none_rather_than_raising(self, body, mime_type) -> None:
        # ak_asset.width/height are nullable exactly so this is not a failure.
        assert service.read_image_dimensions(body, mime_type) == (None, None)


class TestValidateImage:
    def test_returns_the_sniffed_type(self):
        assert service.validate_image(make_png()) == "image/png"

    def test_ignores_a_lying_declared_type(self):
        """A remote server's Content-Type is an assertion, not evidence."""
        assert service.validate_image(make_png(), declared_mime_type="application/pdf") == (
            "image/png"
        )

    def test_rejects_empty(self):
        with pytest.raises(EntityValidationError, match="leeg"):
            service.validate_image(b"")

    def test_rejects_oversized(self):
        oversized = make_png() + b"\x00" * service.MAX_ASSET_BYTES

        with pytest.raises(EntityValidationError, match="te groot"):
            service.validate_image(oversized)

    def test_rejects_non_image_and_names_the_declared_type(self):
        with pytest.raises(EntityValidationError, match=re.escape("application/vnd.ms-powerpoint")):
            service.validate_image(
                b"PK\x03\x04\x14\x00\x06\x00\x08\x00\x00\x00xxxx",
                declared_mime_type="application/vnd.ms-powerpoint",
            )


class TestSanitiseSvg:
    def test_removes_script_element(self):
        body = b"<svg><script>alert(1)</script><rect/></svg>"

        cleaned = service.sanitise_svg(body)

        assert b"script" not in cleaned
        assert b"<rect/>" in cleaned

    def test_removes_self_closing_and_spaced_script_tags(self):
        body = b"<svg>< script src='x.js' /><rect/></svg>"

        cleaned = service.sanitise_svg(body)

        assert b"x.js" not in cleaned

    def test_removes_event_handlers(self):
        body = b"<svg onload=\"alert(1)\"><circle onmouseover='x()' r='4'/></svg>"

        cleaned = service.sanitise_svg(body)

        assert b"onload" not in cleaned
        assert b"onmouseover" not in cleaned
        assert b"r='4'" in cleaned, "a harmless attribute must survive"

    def test_removes_javascript_urls_in_both_href_forms(self):
        body = b"<svg><a xlink:href=\"javascript:alert(1)\"><use href='javascript:x'/></a></svg>"

        cleaned = service.sanitise_svg(body)

        assert b"javascript:" not in cleaned

    def test_removes_foreign_object(self):
        body = b"<svg><foreignObject><body onload='x'/></foreignObject><rect/></svg>"

        cleaned = service.sanitise_svg(body)

        assert b"foreignObject" not in cleaned
        assert b"<rect/>" in cleaned

    def test_leaves_a_clean_svg_byte_identical(self):
        body = (
            b'<?xml version="1.0"?><svg xmlns="http://www.w3.org/2000/svg"><path d="M0 0"/></svg>'
        )

        assert service.sanitise_svg(body) == body

    def test_prepare_asset_bytes_only_touches_svg(self):
        png = make_png()

        assert service.prepare_asset_bytes(png, "image/png") is png
        assert b"script" not in service.prepare_asset_bytes(
            b"<svg><script>x</script></svg>", "image/svg+xml"
        )


class TestAltTextNeedsReview:
    @pytest.mark.parametrize(
        "alt_text",
        [
            None,
            "",
            "   ",
            "image",  # 2x in the real GitHub set
            "Image",
            "Format",  # 1x in the real GitHub set
            "afbeelding",
            "screenshot",
            # The fourth real GitHub alt text: an opaque asset id.
            "ai_lifecycle_visual_7FC0D14E-A775-A92E-DE5A38FDB7C238EB_75759",
            "MITRE_Maturity-Model-Overview_0.png",
            "abc",
        ],
    )
    def test_flags_unusable(self, alt_text) -> None:
        assert service.alt_text_needs_review(alt_text) is True

    @pytest.mark.parametrize(
        "alt_text",
        [
            "RACI matrix",
            "Voorbeeld invulling RACI matrix",
            "De afbeelding visualiseert de acht stappen van de levenscyclus.",
            # Contains a hex-looking run but is real prose, so the
            # no-whitespace gate must keep it off the list.
            "Model deadbeef1234 in schema",
        ],
    )
    def test_accepts_usable(self, alt_text) -> None:
        assert service.alt_text_needs_review(alt_text) is False

    def test_all_four_real_github_alt_texts_need_review(self):
        """Not a heuristic artefact: the real corpus genuinely has none usable."""
        real = [
            "image",
            "image",
            "Format",
            "ai_lifecycle_visual_7FC0D14E-A775-A92E-DE5A38FDB7C238EB_75759",
        ]

        assert all(service.alt_text_needs_review(alt) for alt in real)


class TestStorageKeys:
    @pytest.mark.parametrize(
        ("url", "mime_type", "expected"),
        [
            (
                "https://github.com/user-attachments/assets/47996f0e-d769-4ac5-a504-db12da4d1e21",
                "image/png",
                "extern/github.com/47996f0e-d769-4ac5-a504-db12da4d1e21.png",
            ),
            (
                "https://www.gemmaonline.nl/images/gemma/c/cf/GMT_GM_RACI.png",
                "image/png",
                "extern/www.gemmaonline.nl/GMT_GM_RACI.png",
            ),
            # The cache-buster query string is not part of the file's identity.
            (
                "https://www.toegankelijkheidsverklaring.nl/files/verklaring/label/abc.svg?176365",
                "image/svg+xml",
                "extern/www.toegankelijkheidsverklaring.nl/abc.svg",
            ),
        ],
    )
    def test_derives_a_readable_key(self, url, mime_type, expected) -> None:
        assert service.storage_key_for_remote(url, mime_type) == expected

    def test_is_deterministic_so_a_rerun_hits_the_same_row(self):
        url = "https://github.com/user-attachments/assets/abc-123"

        first = service.storage_key_for_remote(url, "image/png")
        second = service.storage_key_for_remote(url, "image/png")

        assert first == second

    def test_does_not_double_up_the_extension(self):
        url = "https://example.org/plaatje.jpeg"

        # `.jpeg` maps to `.jpg`, so a naive append would give `plaatje.jpeg.jpg`.
        assert service.storage_key_for_remote(url, "image/jpeg") == "extern/example.org/plaatje.jpg"

    def test_strips_path_traversal_from_a_remote_basename(self):
        url = "https://example.org/a/b/../../../etc/passwd.png"

        key = service.storage_key_for_remote(url, "image/png")

        assert ".." not in key
        assert key.startswith("extern/example.org/")

    def test_source_file_key_mirrors_the_source_path(self):
        assert service.storage_key_for_source_file("afbeeldingen/eu.jpeg") == "afbeeldingen/eu.jpeg"

    def test_public_url_is_root_relative(self):
        """Root-relative keeps AR's `img-src 'self'` CSP satisfied unchanged."""
        url = service.public_url_for("ak/extern/github.com/x.png")

        assert url == "/api/media/ak/extern/github.com/x.png"
        assert not url.startswith("http")
