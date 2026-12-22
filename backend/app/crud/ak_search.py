from sqlalchemy import (
    Row,
    String,
    Text,
    and_,
    any_,
    bindparam,
    cast,
    func,
    literal,
    or_,
    select,
    true,
)
from sqlalchemy.dialects.postgresql import ARRAY, REGCONFIG, TSQUERY, TSVECTOR
from sqlalchemy.orm import Session

from app import models

AK_SOURCE_TYPES = ("ak_page", "ak_glossary")

_AK_WORDS_QUERY = (
    "SELECT content_tsv FROM rag_chunk WHERE source_type IN ('ak_page', 'ak_glossary')"
)


def _nld():
    return cast(literal("NLD"), REGCONFIG)


def _or_query(terms: str):
    and_query = cast(func.plainto_tsquery(_nld(), terms), String)
    return cast(func.replace(and_query, "&", "|"), TSQUERY)


def _chunk_columns():
    chunk = models.RagChunk
    return (
        chunk.source_type,
        chunk.source_id,
        chunk.title,
        chunk.path,
        chunk.page_type,
        chunk.field,
        chunk.chunk_index,
        chunk.content,
    )


def _published_ak_chunks(stmt):
    chunk = models.RagChunk
    page = models.AkPage
    return stmt.outerjoin(
        page, and_(chunk.source_type == "ak_page", cast(page.id, String) == chunk.source_id)
    ).where(
        chunk.source_type.in_(AK_SOURCE_TYPES),
        or_(
            chunk.source_type != "ak_page",
            and_(
                page.published_revision_id.is_not(None),
                chunk.revision_id == page.published_revision_id,
            ),
        ),
    )


class AkSearchRepository:
    def __init__(self, session: Session):
        self.session = session

    def limit_statement_time(self, milliseconds: int) -> None:
        self.session.execute(select(func.set_config("statement_timeout", str(milliseconds), True)))

    def text_matches(self, terms: str, limit: int) -> list[Row]:
        chunk = models.RagChunk
        query = select(_or_query(terms).label("or_query")).cte("q")
        rank = func.ts_rank_cd(chunk.content_tsv, query.c.or_query)
        per_page = (chunk.source_type, chunk.source_id)
        ranked = (
            _published_ak_chunks(
                select(
                    *_chunk_columns(),
                    func.max(rank).over(partition_by=per_page).label("page_rank"),
                    func.row_number()
                    .over(
                        partition_by=per_page,
                        order_by=(chunk.field == "summary", rank.desc(), chunk.chunk_index),
                    )
                    .label("n"),
                    func.count().over(partition_by=per_page).label("matches_on_page"),
                )
                .select_from(chunk)
                .join(query, true())
            )
            .where(chunk.content_tsv.bool_op("@@")(query.c.or_query))
            .subquery()
        )
        stmt = (
            select(ranked).where(ranked.c.n == 1).order_by(ranked.c.page_rank.desc()).limit(limit)
        )
        return list(self.session.execute(stmt).all())

    def vector_matches(self, vector: list[float], max_distance: float, limit: int) -> list[Row]:
        chunk = models.RagChunk
        distance = chunk.embedding.cosine_distance(vector)
        nearest = _published_ak_chunks(
            select(
                *_chunk_columns(),
                distance.label("distance"),
                func.row_number()
                .over(partition_by=(chunk.source_type, chunk.source_id), order_by=distance)
                .label("n"),
            ).select_from(chunk)
        ).subquery()
        stmt = (
            select(nearest)
            .where(nearest.c.n == 1, nearest.c.distance <= max_distance)
            .order_by(nearest.c.distance)
            .limit(limit)
        )
        return list(self.session.execute(stmt).all())

    def corrected_terms(self, terms: list[str], threshold: float) -> list[str]:
        words = func.ts_stat(_AK_WORDS_QUERY).table_valued("word").alias("w")
        typed = (
            func.unnest(bindparam("terms", terms, type_=ARRAY(Text)))
            .table_valued("term", with_ordinality="position")
            .render_derived(name="t")
        )
        similarity = func.similarity(words.c.word, func.lower(typed.c.term))
        stmt = (
            select(words.c.word)
            .select_from(typed)
            .join(words, similarity > threshold)
            .distinct(typed.c.position)
            .order_by(typed.c.position, similarity.desc())
        )
        return list(self.session.scalars(stmt))

    def headlines(self, terms: str, texts: list[str], options: str) -> list[str]:
        snippets = (
            func.unnest(bindparam("texts", texts, type_=ARRAY(Text)))
            .table_valued("snippet", with_ordinality="position")
            .render_derived(name="s")
        )
        stmt = select(
            func.ts_headline(_nld(), snippets.c.snippet, _or_query(terms), options)
        ).order_by(snippets.c.position)
        return list(self.session.scalars(stmt))

    def words_with_stems(self, stems: list[str], words: list[str]) -> list[tuple[str, str]]:
        typed = (
            func.unnest(bindparam("stems", stems, type_=ARRAY(Text)))
            .table_valued("stem")
            .render_derived(name="s")
        )
        found = (
            func.unnest(bindparam("words", words, type_=ARRAY(Text)))
            .table_valued("word")
            .render_derived(name="w")
        )
        stmt = select(typed.c.stem, found.c.word).join(
            found,
            typed.c.stem == any_(func.tsvector_to_array(func.to_tsvector(_nld(), found.c.word))),
        )
        return list(self.session.execute(stmt).tuples())

    def searched_words(self, terms: list[str]) -> list[str]:
        typed = (
            func.unnest(bindparam("terms", terms, type_=ARRAY(Text)))
            .table_valued("term", with_ordinality="position")
            .render_derived(name="t")
        )
        stmt = (
            select(typed.c.term)
            .where(func.to_tsvector(_nld(), typed.c.term) != cast(literal(""), TSVECTOR))
            .order_by(typed.c.position)
        )
        return list(self.session.scalars(stmt))

    def published_html(self, page_ids: list[int]) -> dict[int, str]:
        page = models.AkPage
        revision = models.AkPageRevision
        stmt = (
            select(page.id, revision.body_html)
            .join(revision, page.published_revision_id == revision.id)
            .where(page.id.in_(page_ids))
        )
        return {page_id: html for page_id, html in self.session.execute(stmt).tuples() if html}
