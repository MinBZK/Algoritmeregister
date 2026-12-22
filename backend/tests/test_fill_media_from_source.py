import httpx

from scripts.fill_media_from_source import fill_media
from tests.test_ak_asset_storage import FakeObjectStorage

SOURCE = "https://register.example/"


def _client(served: dict[str, bytes], requested: list[str]) -> httpx.Client:
    def handler(request: httpx.Request) -> httpx.Response:
        requested.append(request.url.path)
        body = served.get(request.url.path)
        return httpx.Response(200, content=body) if body is not None else httpx.Response(404)

    return httpx.Client(transport=httpx.MockTransport(handler))


def test_missing_files_are_copied_and_present_ones_left_alone():
    storage = FakeObjectStorage()
    storage.put("uploads/oud.png", b"local", mime_type="image/png")
    requested: list[str] = []
    client = _client({"/api/media/uploads/handleiding.pdf": b"%PDF-1.7"}, requested)

    stats = fill_media(
        [("uploads/handleiding.pdf", "application/pdf"), ("uploads/oud.png", "image/png")],
        storage,
        client,
        SOURCE,
    )

    assert stats == {"present": 1, "copied": 1, "failed": 0}
    assert requested == ["/api/media/uploads/handleiding.pdf"]
    copied = storage.get("uploads/handleiding.pdf")
    assert copied.body == b"%PDF-1.7"
    assert copied.mime_type == "application/pdf"
    assert storage.get("uploads/oud.png").body == b"local"


def test_a_file_the_source_does_not_serve_is_counted_and_not_stored():
    storage = FakeObjectStorage()

    stats = fill_media([("uploads/weg.pdf", "application/pdf")], storage, _client({}, []), SOURCE)

    assert stats == {"present": 0, "copied": 0, "failed": 1}
    assert not storage.exists("uploads/weg.pdf")
