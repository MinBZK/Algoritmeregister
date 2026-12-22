import re
from typing import NamedTuple

_LINK_RE = re.compile(r"\[([^\]]*)\]\([^)]*\)")
_ADMONITION_RE = re.compile(r'^\s*(?:!!!|\?\?\?)\s+\S+(?:\s+"([^"]*)")?\s*$', re.M)
_HTML_TAG_RE = re.compile(r"<[^>]+>")
_HEADING_RE = re.compile(r"^#{1,6}\s")
_MARKDOWN_HEADING_RE = re.compile(r"^(#{1,6}+)[ \t]*+(\S.*)$", re.M)
# Een stuk hieronder is geen antwoord maar een kopje of een knoplabel. Los
# geïndexeerd matcht zo'n fragment sterk op een korte vraag en wordt het als bron
# geciteerd: "wat is de meest recente releasenote?" kreeg een chunk terug die
# alleen «November 2023» bevatte, en dat las als het antwoord.
MIN_PIECE_CHARS = 40


class Chunk(NamedTuple):
    field: str
    chunk_index: int
    content: str


class SourceChunk(NamedTuple):
    chunk: Chunk
    context: str


def to_plain_text(markdown: str) -> str:
    text = _LINK_RE.sub(r"\1", markdown)
    text = _ADMONITION_RE.sub(lambda m: m.group(1) or "", text)
    text = _HTML_TAG_RE.sub("", text)
    lines = [line.rstrip() for line in text.split("\n")]
    return "\n".join(line.lstrip() if line.strip() else line for line in lines).strip()


def _opens_new_chunk(current: str, block: str, chunk_size: int) -> bool:
    """Whether ``block`` must start a fresh chunk instead of extending ``current``.

    A heading always opens one; otherwise blocks keep accumulating until adding
    the next would exceed ``chunk_size`` (the ``+ 2`` accounts for the blank
    line that joins two blocks).
    """
    if not current:
        return False
    return bool(_HEADING_RE.match(block)) or len(current) + 2 + len(block) > chunk_size


def _sliding_windows(text: str, chunk_size: int, chunk_overlap: int) -> list[str]:
    """Cut an over-long run of text into overlapping windows of ``chunk_size``."""
    step = max(1, chunk_size - chunk_overlap)
    pieces: list[str] = []
    for start in range(0, len(text), step):
        piece = text[start : start + chunk_size].strip()
        if piece:
            pieces.append(piece)
        if start + chunk_size >= len(text):
            break
    return pieces


def _split_on_lines(text: str, chunk_size: int, chunk_overlap: int) -> list[str]:
    pieces: list[str] = []
    current = ""
    for line in text.split("\n"):
        if len(line) > chunk_size:
            pieces.append(current)
            pieces.extend(_sliding_windows(line, chunk_size, chunk_overlap))
            current = ""
        elif current and len(current) + 1 + len(line) > chunk_size:
            pieces.append(current)
            current = line
        else:
            current = f"{current}\n{line}" if current else line
    pieces.append(current)
    return [piece.strip() for piece in pieces if piece.strip()]


def heading_trails(pieces: list[str]) -> list[str]:
    levels: dict[int, str] = {}
    trails: list[str] = []
    for piece in pieces:
        for hashes, text in _MARKDOWN_HEADING_RE.findall(piece):
            level = len(hashes)
            levels = {n: h for n, h in levels.items() if n < level}
            # h1 is de paginatitel.
            if level > 1:
                levels[level] = text.strip()
        trails.append(" > ".join(levels[n] for n in sorted(levels)))
    return trails


def _split_sections(body: str, chunk_size: int, chunk_overlap: int) -> list[str]:
    blocks = [b.strip() for b in re.split(r"\n\s*\n", body) if b.strip()]
    pieces: list[str] = []
    current = ""

    for block in blocks:
        if _opens_new_chunk(current, block, chunk_size):
            if current.strip():
                pieces.append(current.strip())
            current = ""
        current = f"{current}\n\n{block}" if current else block
        if len(current) > chunk_size:
            pieces.extend(_split_on_lines(current, chunk_size, chunk_overlap))
            current = ""
    if current.strip():
        pieces.append(current.strip())
    return _merge_stragglers(pieces)


def _looks_like_a_heading(piece: str) -> bool:
    """Eén korte regel zonder zinsafsluiting: een kopje, niet een alinea. De
    lengte alleen is niet genoeg -- "Inleidende alinea." is ook kort, maar wel
    inhoud."""
    return (
        len(piece) < MIN_PIECE_CHARS
        and "\n" not in piece.strip()
        and not piece.rstrip().endswith((".", "!", "?", ":", ";"))
    )


def _merge_stragglers(pieces: list[str]) -> list[str]:
    """Plakt een los kopje aan het stuk eronder; daar hoort het bij. Staat het
    als laatste, dan gaat het achteraan het vorige stuk."""
    merged: list[str] = []
    pending = ""
    for piece in pieces:
        piece = f"{pending}\n\n{piece}" if pending else piece
        pending = ""
        if _looks_like_a_heading(piece):
            pending = piece
            continue
        merged.append(piece)
    if not pending:
        return merged
    if merged:
        merged[-1] = f"{merged[-1]}\n\n{pending}"
        return merged
    # De hele tekst is korter dan de ondergrens; dan is dit wat er is.
    return [pending]


def build_page_chunks(
    page,
    revision,
    term_labels: list[str],
    sources: list[str],
    chunk_size: int = 1000,
    chunk_overlap: int = 200,
) -> list[Chunk]:
    title = (getattr(revision, "title", None) or "").strip()
    chunks: list[Chunk] = []

    summary_text = _summary_text(page, revision, title, term_labels, sources)
    if summary_text:
        chunks.append(Chunk("summary", 0, summary_text))

    toelichting = (getattr(revision, "toelichting", None) or "").strip()
    if toelichting:
        chunks.append(Chunk("toelichting", 0, f"{title}\n{to_plain_text(toelichting)}".strip()))

    body = (getattr(revision, "body", None) or "").strip()
    if body:
        chunks.extend(_body_chunks(title, body, chunk_size, chunk_overlap))

    return chunks


def _summary_text(page, revision, title: str, term_labels: list[str], sources: list[str]) -> str:
    summary_parts = [title, str(getattr(page, "page_type", "") or "")]
    if term_labels:
        summary_parts.append("Van toepassing op: " + ", ".join(term_labels))
    if sources:
        summary_parts.append("Bronnen: " + ", ".join(sources))
    summary = (getattr(revision, "summary", None) or "").strip()
    if summary:
        summary_parts.append(to_plain_text(summary))
    return "\n".join(part for part in summary_parts if part).strip()


def _body_chunks(title: str, body: str, chunk_size: int, chunk_overlap: int) -> list[Chunk]:
    pieces = _split_sections(to_plain_text(body), chunk_size, chunk_overlap)
    trails = ["", *heading_trails(pieces)]
    chunks: list[Chunk] = []
    for index, piece in enumerate(pieces):
        section = trails[index] if not _HEADING_RE.match(piece) else ""
        header = f"{title}\n## {section}" if section else title
        chunks.append(Chunk("body", index, f"{header}\n{piece}".strip()))
    return chunks


def build_glossary_chunk(term: str, definition: str) -> Chunk:
    return Chunk("definition", 0, f"{term.strip()}: {to_plain_text(definition).strip()}")
