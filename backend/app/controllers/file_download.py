import csv
import datetime
import html
import io
import re
import unicodedata
from collections.abc import Iterator
from functools import lru_cache
from typing import Literal
from urllib.parse import quote

import pandas as pd
from fastapi import HTTPException, status
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from app import schemas
from app.controllers.smart_search import search_algoritme_ids
from app.crud import AlgoritmeVersionRepository
from app.schemas.misc import Language
from app.schemas.versions import create_algorithm_in_schema
from app.utils.config_load import collect_structure_data, get_ttl_hash
from app.utils.stringify import stringify

version_options = Literal["published", "latest", "published_history"]

_TERMINATED_ENTITY = re.compile(r"&(?:#\d+|#[xX][0-9a-fA-F]+|[A-Za-z][A-Za-z0-9]*);")


def _unescape_terminated_entities(text: str) -> str:
    return _TERMINATED_ENTITY.sub(lambda m: html.unescape(m.group(0)), text)


@lru_cache(maxsize=8)
def get_column_name_mapping(version: str) -> dict[str, str]:
    standards, _ = collect_structure_data(get_ttl_hash())

    standard = standards[version]
    mapping = {}
    for key in standard:
        mapping[key] = standard[key].title
    return mapping


def _download_data_for_org(
    repo: AlgoritmeVersionRepository, org_name: str, lang: Language, which_version: version_options
) -> list[schemas.AlgoritmeVersionDownload]:
    if which_version == "latest":
        algorithms = repo.get_latest_by_org_by_lang(org_name, lang)
    elif which_version == "published":
        algorithms = repo.get_published_by_org_by_lang(org_name, lang)
    else:
        algorithms = []
    return [schemas.AlgoritmeVersionDownload(**alg.model_dump()) for alg in algorithms]


def _download_data_for_lars(
    repo: AlgoritmeVersionRepository, lars: str, lang: Language, which_version: version_options
) -> list[schemas.AlgoritmeVersionDownload]:
    if which_version == "published_history":
        algorithm_list = repo.get_all_published_versions_by_lars_by_lang(lars, lang)
        return [schemas.AlgoritmeVersionDownload(**alg.model_dump()) for alg in algorithm_list]

    if which_version == "latest":
        algorithm = repo.get_latest_by_lars_by_lang(lars, lang)
    elif which_version == "published":
        algorithm = repo.get_published_by_lars_by_lang(lars, lang)
    else:
        algorithm = None
    if not algorithm:
        return []
    return [schemas.AlgoritmeVersionDownload(**algorithm.model_dump())]


def _download_data_for_all(
    repo: AlgoritmeVersionRepository,
    lang: Language,
    which_version: version_options,
    selection: list[int] | None = None,
) -> list[schemas.AlgoritmeVersionDownload]:
    if which_version == "latest":
        algorithms = repo.get_latest_by_lang(lang)
    elif which_version == "published":
        algorithms = repo.get_published_by_lang(lang, selection)
    elif which_version == "published_history":
        algorithm_list = repo.get_all_published_versions_by_lang(lang, selection)
        return [schemas.AlgoritmeVersionDownload(**alg.model_dump()) for alg in algorithm_list]
    else:
        algorithms = []
    return [schemas.AlgoritmeVersionDownload(**alg.model_dump()) for alg in algorithms]


def get_download_data(
    db: Session,
    lars: str | None,
    org_name: str | None,
    lang: Language,
    which_version: version_options,
    search: schemas.algoritme_version.AlgoritmeQuery | None = None,
) -> list[schemas.AlgoritmeVersionDownload]:
    """
    Prepare algorithm data for download. ``search`` limits it to what that
    search on the algoritmes page finds, on all of its pages.
    """
    if search is not None and (org_name or lars or which_version == "latest"):
        raise ValueError("A search selects from published versions of all organisations only")
    repo = AlgoritmeVersionRepository(db)
    if org_name:
        return _download_data_for_org(repo, org_name, lang, which_version)
    if lars:
        return _download_data_for_lars(repo, lars, lang, which_version)
    selection = search_algoritme_ids(search, db, lang) if search is not None else None
    return _download_data_for_all(repo, lang, which_version, selection)


def _dataframes_by_standard(
    algorithms: list[schemas.AlgoritmeVersionDownload],
) -> dict[str, pd.DataFrame]:
    """Group algorithm rows into one DataFrame per standard_version, stringifying
    only the fields that belong to that version's schema.
    """
    # Rows are collected first and turned into one DataFrame per standard at
    # the end. Building them incrementally with pd.concat copied the whole
    # frame once per row -- quadratic: 0.96s for 1533 rows, against 0.07s here.
    # That matters more than it looks. The download routes are `async def` but
    # call this synchronously, so the work runs on the event loop, and uvicorn
    # runs one worker: a download used to stall every other request for about
    # a second.
    rows_by_standard: dict[str, list[dict[str, str | None]]] = {}
    for algorithm in algorithms:
        # Detect version filter based on that schema
        std = algorithm.standard_version
        if not std:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND, detail="STANDARD_VALUE_NOT_FOUND"
            )

        # Remove lists from data, and remove unused fields for this schema
        schema = create_algorithm_in_schema("v" + std.replace(".", "_"))
        data: dict[str, object] = dict(algorithm)
        stringified_data = {key: stringify(data[key]) for key in data if key in schema.model_fields}

        # Group rows by standard_version
        rows_by_standard.setdefault(std, []).append(stringified_data)
    return {std: pd.DataFrame(rows) for std, rows in rows_by_standard.items()}


def _write_excel(dataframes: dict[str, pd.DataFrame], lang: Language, stream: io.BytesIO) -> None:
    with pd.ExcelWriter(stream) as writer:
        for key in sorted(dataframes.keys(), reverse=True):
            df = dataframes[key]
            if lang == Language.NLD:
                df = df.rename(columns=get_column_name_mapping(key))
            df = df.replace(r"\n", "", regex=True).T
            df = df.replace(r"<[^<>]*>", "", regex=True)
            df.to_excel(writer, sheet_name=key, index=True, header=False)
            _keep_formulas_as_text(writer.sheets[key])


def _keep_formulas_as_text(worksheet) -> None:
    """Every exported value is text, but openpyxl stores a string that starts with "="
    as a live formula, so an algorithm field could run as a formula in the reader's
    Excel. Store those cells as the literal text instead; all other cells are left alone.
    """
    for row in worksheet.iter_rows():
        for cell in row:
            if cell.data_type == "f":
                cell.data_type = "s"


def _write_csv(dataframes: dict[str, pd.DataFrame], stream: io.BytesIO) -> None:
    # concat the dataframes vertically and write to stream
    df = pd.concat(dataframes.values(), ignore_index=True)
    df = df.replace(r"\r?\n", " ", regex=True)
    df = df.replace(r"<[^<>]*>", "", regex=True)
    df = df.rename(columns={"lars": "algorithm_id"})
    for col in df.select_dtypes(include="object").columns:
        df[col] = df[col].apply(
            lambda x: _unescape_terminated_entities(x) if isinstance(x, str) else x
        )
    df.to_csv(
        stream,
        index=False,
        header=True,
        sep=",",
        encoding="utf-8-sig",
        quoting=csv.QUOTE_ALL,
    )


def generate_download_stream(
    algorithms: list[schemas.AlgoritmeVersionDownload],
    lang: Language,
    file_type: Literal["excel", "csv"] = "excel",
) -> io.BytesIO:
    dataframes = _dataframes_by_standard(algorithms)

    stream = io.BytesIO()
    if file_type == "excel":
        _write_excel(dataframes, lang, stream)
    elif file_type == "csv":
        _write_csv(dataframes, stream)

    stream.seek(0)

    return stream


def _stream_chunks(stream: io.BytesIO, chunk_size: int = 64 * 1024) -> Iterator[bytes]:
    """Hand the finished buffer to Starlette a chunk at a time.

    The response used to be built as ``io.BytesIO(stream.read())``, which held
    three copies of the file at once -- the original buffer, the bytes read out
    of it, and the new buffer wrapping them. Reading from the existing buffer
    keeps one. Iterating a BytesIO directly would work too, but it splits on
    newlines, which on compressed xlsx means thousands of tiny ASGI messages.
    """
    while chunk := stream.read(chunk_size):
        yield chunk


def generate_download_file(
    db: Session,
    lang: Language = Language.NLD,
    *,
    org_name: str | None = None,
    lars: str | None = None,
    which_version: version_options = "published",
    file_type: Literal["excel", "csv"] = "excel",
    search: schemas.algoritme_version.AlgoritmeQuery | None = None,
):
    """
    Generates excel file. Can do so for all descriptions under and org or a single one (by lars).

    Args:
        - db (Session): SQLAlchemy Session
        - lang (Language): specified language, defaults to NLD
        *,
        - org_name (str|None): organisation name. Causes excel to be for whole organisation
        - lars (str|None): lars-code for a description. Causes excel to be for one description only.
        Either org_name or lars can be specified, never both. If neither are specified, the whole DB will be queried.
        - which_version (published|latest|published_history): Specifies whether you want the published version,
        the latest (possibly unpublished) version or all published versions (history) of the algorithm.
    """
    if lars and org_name:
        raise ValueError("Please enter one of two identifiers: lars | org_name")

    algorithms = get_download_data(db, lars, org_name, lang, which_version, search)
    if len(algorithms) == 0:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="NO_DATA_FOUND",
        )
    stream = generate_download_stream(algorithms, lang=lang, file_type=file_type)

    timestamp = datetime.datetime.now().strftime("%Y%m%d")
    filename: str = ""
    file_extension = "xlsx" if file_type == "excel" else "csv"
    if lars:
        name = algorithms[0].name or "Onbekend"
        filename = f"{name} {timestamp}.{file_extension}"
    elif org_name:
        filename = (
            f"Algoritmebeschrijvingen van {algorithms[0].organization} {timestamp}.{file_extension}"
        )
    elif search is not None:
        filename = f"Algoritmebeschrijvingen (selectie) {timestamp}.{file_extension}"
    else:
        filename = f"Algoritmebeschrijvingen {timestamp}.{file_extension}"

    if file_type == "csv":
        media_type = "text/csv"
    else:
        media_type = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    response = StreamingResponse(_stream_chunks(stream), media_type=media_type)
    response.headers["Content-Disposition"] = content_disposition(filename)
    return response


_UNSAFE_FILENAME_CHARS = re.compile(r"[^A-Za-z0-9 ._()-]")


def content_disposition(filename: str) -> str:
    """``attachment`` header for a filename built from user text.

    The name comes from an editor-written algorithm or organisation name, so it
    is never interpolated raw: a quote in it could close ``filename=`` and add
    parameters of its own, such as a ``filename*`` with another extension. The
    ASCII ``filename`` is a fallback; browsers prefer the RFC 5987 ``filename*``,
    which keeps the real name, accents included.
    """
    ascii_name = unicodedata.normalize("NFKD", filename).encode("ascii", "ignore").decode()
    ascii_name = _UNSAFE_FILENAME_CHARS.sub("_", ascii_name)
    return f"attachment; filename=\"{ascii_name}\"; filename*=UTF-8''{quote(filename, safe='')}"
