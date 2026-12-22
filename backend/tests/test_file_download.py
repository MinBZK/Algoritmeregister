import io
from pathlib import Path

import pytest
from fastapi import HTTPException
from sqlalchemy import delete, select, text

from app import crud as repositories
from app import models
from app.controllers import file_download
from app.controllers.smart_search import search_algoritme_ids
from app.middleware.middleware import get_db
from app.schemas.algoritme_version import AlgoritmeQuery
from app.schemas.misc import Language
from tests.test_smart_search import ConfigMockDB

db = next(get_db())


@pytest.mark.integration
def test_generate_file_download():
    with pytest.raises(HTTPException):
        file_download.generate_download_file(db, org_name="sandbox")


@pytest.mark.parametrize(
    "options",
    [{"org_name": "sandbox"}, {"lars": "00000001"}, {"which_version": "latest"}],
)
def test_a_search_is_refused_where_it_would_be_ignored(options):
    with pytest.raises(ValueError):
        file_download.get_download_data(
            db,
            options.get("lars"),
            options.get("org_name"),
            Language.NLD,
            options.get("which_version", "published"),
            AlgoritmeQuery(searchtext="chatbot"),
        )


@pytest.mark.integration
def test_the_selection_lifts_the_search_timeout_before_the_export():
    session = next(get_db())
    default = session.execute(text("SHOW statement_timeout")).scalar()

    search_algoritme_ids(AlgoritmeQuery(searchtext="chatbot"), session, Language.NLD)

    assert session.execute(text("SHOW statement_timeout")).scalar() == default
    session.rollback()
    session.close()


class TestFileDownload:
    def setup_class(self):
        TESTDATA_FILE = Path("tests/file_download/file_download_test_data.json")
        filepath = Path(TESTDATA_FILE)
        ConfigMockDB.algoritme_version_json_to_db(filepath, db)

    def teardown_class(self):
        db.execute(delete(models.Organisation))
        db.execute(delete(models.PrecomputedValues))
        db.execute(delete(models.AlgoritmeVersion))
        db.execute(delete(models.Algoritme))
        db.commit()
        db.close()

    def test_data_loaded(self):
        stmt = select(models.AlgoritmeVersion)
        result = db.execute(stmt).scalars().all()
        assert len(result) > 0
        record = result[0]
        assert record.standard_version == "1.0"

    def test_org_and_lars_value_error(self):
        stmt = select(models.Algoritme.lars)
        lars = db.execute(stmt).scalars().first()
        assert lars is not None
        org_repo = repositories.OrganisationRepository(db)
        org = org_repo.get_by_lars(lars)
        assert org is not None
        with pytest.raises(ValueError):
            file_download.generate_download_file(
                db,
                lars=lars,
                org_name=org.org_id,
            )

    @pytest.mark.parametrize(
        "file_type, which_version",
        [
            ("csv", "latest"),
            ("csv", "published"),
            ("csv", "published_history"),
            ("excel", "latest"),
            ("excel", "published"),
            ("excel", "published_history"),
        ],
    )
    def test_download(self, file_type, which_version):
        response = file_download.generate_download_file(
            db, file_type=file_type, which_version=which_version
        )
        assert response.headers["Content-Disposition"].startswith("attachment")
        if file_type == "csv":
            assert response.media_type == "text/csv"
        else:
            assert (
                response.media_type
                == "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
            )

    @pytest.mark.parametrize(
        "file_type, which_version",
        [
            ("csv", "latest"),
            ("csv", "published"),
            ("csv", "published_history"),
            ("excel", "latest"),
            ("excel", "published"),
            ("excel", "published_history"),
        ],
    )
    def test_download_lars(self, file_type, which_version):
        stmt = select(models.Algoritme.lars)
        lars = db.execute(stmt).scalars().first()
        response = file_download.generate_download_file(
            db, lars=lars, file_type=file_type, which_version=which_version
        )
        assert response.headers["Content-Disposition"].startswith("attachment")
        if file_type == "csv":
            assert response.media_type == "text/csv"
        else:
            assert (
                response.media_type
                == "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
            )

    @pytest.mark.parametrize(
        "file_type, which_version",
        [
            ("csv", "latest"),
            ("csv", "published"),
            ("excel", "latest"),
            ("excel", "published"),
        ],
    )
    def test_download_org(self, file_type, which_version):
        stmt = select(models.Algoritme.lars)
        lars = db.execute(stmt).scalars().first()
        assert lars is not None
        org_repo = repositories.OrganisationRepository(db)
        org = org_repo.get_by_lars(lars)
        assert org is not None
        response = file_download.generate_download_file(
            db, org_name=org.org_id, file_type=file_type, which_version=which_version
        )
        assert response.headers["Content-Disposition"].startswith("attachment")
        if file_type == "csv":
            assert response.media_type == "text/csv"
        else:
            assert (
                response.media_type
                == "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
            )

    @pytest.mark.critical
    @pytest.mark.parametrize("which_version", ["published", "published_history"])
    def test_a_matching_search_selects_what_the_full_download_holds(self, which_version):
        everything = file_download.get_download_data(db, None, None, Language.NLD, which_version)
        selected = file_download.get_download_data(
            db, None, None, Language.NLD, which_version, AlgoritmeQuery(searchtext="test")
        )

        assert everything
        assert [a.lars for a in selected] == [a.lars for a in everything]

    def test_a_search_without_matches_selects_nothing(self):
        with pytest.raises(HTTPException) as exc:
            file_download.generate_download_file(
                db, search=AlgoritmeQuery(searchtext="zzqqxxvv"), file_type="csv"
            )

        assert exc.value.status_code == 404

    def test_a_selection_gets_its_own_file_name(self):
        response = file_download.generate_download_file(
            db, search=AlgoritmeQuery(searchtext="test"), file_type="csv"
        )

        assert "(selectie)" in response.headers["Content-Disposition"]


class TestDownloadBuildersAreMemorySafe:
    """The download path is the biggest single consumer of a pod's memory:
    one cold ``/api/downloads/{lang}`` request retained +81 MB of RSS, and
    ``/api/downloads/history/{lang}`` +144 MB. Two avoidable amplifiers --
    a ``pd.concat`` per row, and a second full copy of the finished file --
    are removed here, so these tests pin the output that must not change.
    """

    @staticmethod
    def _rows():
        from app import schemas

        return [
            schemas.AlgoritmeVersionDownload(
                lars=f"lars-{i}",
                org_id="org-1",
                standard_version=std,
                name=f"Algoritme {i}",
                # newlines and HTML: both writers strip them, so they have to
                # survive grouping intact to be stripped identically
                description_short=f"Regel 1\nRegel 2 <b>vet</b> &amp; meer {i}",
                # a list on half the rows and None on the rest, so the column
                # mixes stringify's join branch with its None branch -- that is
                # what makes pandas pick a different dtype per column
                category=["Wet A", "Wet B"] if i % 2 else None,
                impacttoetsen="Toets X" if i % 3 else None,
            )
            for i, std in enumerate(["1.0", "0.4", "1.0", "0.4", "1.0", "0.4"])
        ]

    @staticmethod
    def _reference_dataframes(algorithms):
        """The pre-change implementation, verbatim, as the oracle."""
        import pandas as pd

        from app.schemas.versions import create_algorithm_in_schema
        from app.utils.stringify import stringify

        dataframes = {}
        for algorithm in algorithms:
            std = algorithm.standard_version
            schema = create_algorithm_in_schema("v" + std.replace(".", "_"))
            data = dict(algorithm)
            stringified = {k: stringify(data[k]) for k in data if k in schema.model_fields}
            if std not in dataframes:
                dataframes[std] = pd.DataFrame(stringified, index=[0])
            else:
                dataframes[std] = pd.concat(
                    [dataframes[std], pd.DataFrame(stringified, index=[0])], ignore_index=True
                )
        return dataframes

    def test_grouping_matches_the_row_by_row_concat_it_replaces(self):
        """Same cells, same columns, same order.

                The NA sentinel is normalised first, not ignored. Under pandas 3 the
        two construction routes land on a different one for some columns --
        ``None`` in an object column, ``nan`` in a ``str`` column -- because
        the old route built one frame per row, and a row whose value was None
        gave that frame an object column. Nothing downstream can see the
        difference: ``test_rendered_output_is_identical_to_the_old_route``
        pins the bytes both writers actually produce.
        """
        from pandas.testing import assert_frame_equal

        def normalised(df):
            """Same cells regardless of which NA sentinel pandas picked."""
            return df.astype(object).where(df.notna(), None)

        rows = self._rows()
        expected = self._reference_dataframes(rows)
        actual = file_download._dataframes_by_standard(rows)

        assert set(actual) == set(expected)
        for std in expected:
            assert_frame_equal(normalised(actual[std]), normalised(expected[std]))
            assert list(actual[std].columns) == list(expected[std].columns)

    def test_rendered_output_is_identical_to_the_old_route(self):
        """The contract that actually matters: the file a user downloads."""
        import openpyxl

        from app.schemas.misc import Language

        rows = self._rows()
        old = self._reference_dataframes(rows)
        new = file_download._dataframes_by_standard(rows)

        old_csv, new_csv = io.BytesIO(), io.BytesIO()
        file_download._write_csv(old, old_csv)
        file_download._write_csv(new, new_csv)
        assert new_csv.getvalue() == old_csv.getvalue()

        old_xlsx, new_xlsx = io.BytesIO(), io.BytesIO()
        file_download._write_excel(old, Language.NLD, old_xlsx)
        file_download._write_excel(new, Language.NLD, new_xlsx)

        def cells(buffer):
            book = openpyxl.load_workbook(io.BytesIO(buffer.getvalue()))
            return {
                name: [[c.value for c in row] for row in book[name].rows]
                for name in book.sheetnames
            }

        assert cells(new_xlsx) == cells(old_xlsx)

    def test_missing_standard_version_still_raises_404(self):
        from app import schemas

        rows = [schemas.AlgoritmeVersionDownload(lars="x", org_id="y", standard_version=None)]
        with pytest.raises(HTTPException) as exc:
            file_download._dataframes_by_standard(rows)
        assert exc.value.status_code == 404

    @pytest.mark.parametrize("file_type", ["excel", "csv"])
    def test_stream_still_contains_every_row(self, file_type):
        from app.schemas.misc import Language

        rows = self._rows()
        stream = file_download.generate_download_stream(rows, Language.NLD, file_type)
        payload = stream.getvalue()

        assert len(payload) > 0
        if file_type == "csv":
            text = payload.decode("utf-8-sig")
            for row in rows:
                assert row.name in text
        else:
            import openpyxl

            book = openpyxl.load_workbook(io.BytesIO(payload))
            assert set(book.sheetnames) == {"1.0", "0.4"}

    def test_response_body_is_the_whole_file_and_is_not_copied_twice(self):
        """The response used to be built as ``io.BytesIO(stream.read())`` --
        a second full copy of a file that is already fully in memory. It now
        streams the existing buffer in chunks; the bytes must be identical.
        """
        from app.schemas.misc import Language

        rows = self._rows()
        # One buffer, not two: an xlsx embeds a build timestamp, so two runs
        # are not byte-identical and comparing them would flake by the second.
        stream = file_download.generate_download_stream(rows, Language.NLD, "excel")
        expected = stream.getvalue()
        stream.seek(0)

        streamed = b"".join(file_download._stream_chunks(stream))

        assert streamed == expected
        assert len(streamed) > 0

    def test_chunking_handles_an_empty_buffer(self):
        assert list(file_download._stream_chunks(io.BytesIO(b""))) == []


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        (
            "https://wetten.overheid.nl/jci1.3:c:BWBR0005416&hoofdstuk=XV&paragraaf=3&artikel=225",
            "https://wetten.overheid.nl/jci1.3:c:BWBR0005416&hoofdstuk=XV&paragraaf=3&artikel=225",
        ),
        (
            "https://example.nl/?a=1&sectie=2&regio=3&not=4",
            "https://example.nl/?a=1&sectie=2&regio=3&not=4",
        ),
        ("Tom &amp; Jerry&nbsp;&#8364;&#x20AC;", "Tom & Jerry\u00a0\u20ac\u20ac"),
        ("&lt;b&gt;", "<b>"),
    ],
)
def test_csv_unescape_only_decodes_terminated_entities(raw, expected):
    assert file_download._unescape_terminated_entities(raw) == expected
