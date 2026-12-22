import re
import unicodedata

_SLUG_STRIP_RE = re.compile(r"[^a-z0-9]+")


def slugify(title: str) -> str:
    """Turn a title into a URL slug.

    Kept deliberately plain: lowercase ASCII, non-alphanumerics collapsed to a
    single dash. The slug ends up in the URL, so an editor can correct it before
    first publication -- after that, changing it costs a redirect.
    """
    normalised = unicodedata.normalize("NFKD", title)
    ascii_only = normalised.encode("ascii", "ignore").decode("ascii").lower()
    return _SLUG_STRIP_RE.sub("-", ascii_only).strip("-") or "pagina"
