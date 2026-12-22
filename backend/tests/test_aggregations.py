"""Tests for AlgoritmeVersionRepository.count_published_with_filled_columns.

The endpoint /aanleverapi/completeness/ and /api/completeness/ both delegate
to this single repo method, so testing it here covers both router shapes.
"""

import pytest
from sqlalchemy import delete

from app import models
from app.core.org_type_mapping import org_type_mapping
from app.core.publication_standard import publication_standard
from app.crud.algoritme_version import (
    AlgoritmeVersionRepository,
    _column_is_filled,
    _completeness_fields,
)
from app.middleware.authorisation.config._base import Flow
from app.middleware.authorisation.schemas import State
from app.routers import v1_0
from app.schemas.misc import Language, OrgType
from app.utils.config_load import collect_structure_data, get_ttl_hash


def _empty_the_tables(db):
    """Clear the algorithm tables so counts only see rows the test created.

    Only ever called on the ``rollback_db`` session, so these deletes are undone when the
    surrounding transaction rolls back. Never run this against a committing session — it
    would wipe the developer's dev database.
    """
    db.execute(delete(models.AlgoritmeVersion))
    db.execute(delete(models.Algoritme))
    db.execute(delete(models.Organisation))
    db.execute(delete(models.OrganisationDetails))
    db.flush()


class TestCountPublishedWithFilledColumns:
    @pytest.fixture(autouse=True)
    def _isolated_db(self, rollback_db):
        self.db = rollback_db
        self.repo = AlgoritmeVersionRepository(self.db)
        _empty_the_tables(self.db)
        # Minimal Organisation + Algoritme so AlgoritmeVersion FKs resolve.
        org = models.Organisation(
            code="t",
            org_id="t",
            roo_type=org_type_mapping[Language.NLD][OrgType.gemeente],
            flow=Flow.SELF_PUBLISH_TWO,
        )
        self.db.add(org)
        self.db.flush()
        self.algo = models.Algoritme(lars="11111111", organisation_id=org.id)
        self.db.add(self.algo)
        self.db.flush()

    def _add_version(self, **overrides):
        defaults = {
            "algoritme_id": self.algo.id,
            "language": Language.NLD,
            "name": "n",
            "organization": "o",
            "state": State.PUBLISHED,
        }
        defaults.update(overrides)
        self.db.add(models.AlgoritmeVersion(**defaults))
        self.db.flush()

    def _add_complete_version(self, **overrides):
        """A row with every field of the preferred standard filled, so the wildcard counts it."""
        version = publication_standard["preferredVersion"]
        complete = dict.fromkeys(_completeness_fields(version), "x")
        complete["standard_version"] = version
        complete["status"] = "In gebruik"
        complete["publication_category"] = "Impactvolle algoritmes"
        complete["begin_date"] = "2024-01"
        complete["contact_email"] = "a@b.nl"
        self._add_version(**(complete | overrides))

    def test_empty_table_returns_zero(self):
        assert self.repo.count_published_with_filled_columns(["name"]) == 0

    def test_counts_only_published(self):
        self._add_version(name="a", organization="x")
        self._add_version(name="b", organization="y", state=State.STATE_1)  # draft
        assert self.repo.count_published_with_filled_columns(["name", "organization"]) == 1

    def test_empty_string_treated_as_unfilled(self):
        self._add_version(name="ok", organization="x")
        self._add_version(name="", organization="x")  # empty string → unfilled
        assert self.repo.count_published_with_filled_columns(["name"]) == 1

    def test_null_treated_as_unfilled(self):
        self._add_version(name="ok", organization="x")
        self._add_version(name=None, organization="x")
        assert self.repo.count_published_with_filled_columns(["name"]) == 1

    def test_specific_columns_filter(self):
        # row A: name set, description_short missing
        # row B: both set
        self._add_version(name="A", description_short=None)
        self._add_version(name="B", description_short="filled")
        assert self.repo.count_published_with_filled_columns(["name"]) == 2
        assert self.repo.count_published_with_filled_columns(["name", "description_short"]) == 1

    def test_wildcard_counts_a_fully_filled_row(self):
        self._add_complete_version()
        self._add_version(name="minimal")  # most fields NULL
        assert self.repo.count_published_with_filled_columns(["*"]) == 1

    def test_none_columns_equivalent_to_wildcard(self):
        self._add_complete_version()
        # Both `None` and `["*"]` mean "every field of the row's own standard version"
        assert self.repo.count_published_with_filled_columns(None) == 1

    def test_wildcard_ignores_columns_outside_the_rows_standard_version(self):
        """Legacy columns (``iama``, ``dpia``, ``mprd``, …) are not part of v1.0.

        Requiring every physical column made the wildcard structurally always 0, since
        no published v1.0 row fills the fields that older standards had.
        """
        self._add_complete_version(iama=None, dpia=None, mprd=None, department=None, type=None)
        assert self.repo.count_published_with_filled_columns(["*"]) == 1

    def test_wildcard_skips_rows_on_an_unknown_standard_version(self):
        self._add_complete_version(standard_version="99.0")
        assert self.repo.count_published_with_filled_columns(["*"]) == 0

    def test_residual_rich_text_markup_is_unfilled(self):
        """A cleared rich-text field keeps markup; score.ts strips it, so we must too."""
        self._add_version(description_short="<p>echte inhoud</p>")
        self._add_version(description_short="<p><br></p>")
        self._add_version(description_short="<p>&nbsp;</p>")
        self._add_version(description_short="   ")
        assert self.repo.count_published_with_filled_columns(["description_short"]) == 1

    def test_empty_json_grouping_is_unfilled(self):
        """``*_grouping`` fields hold JSON ``null`` or ``[]`` when nothing was filled in."""
        self._add_version(source_data_grouping=[{"title": "t", "link": "https://x"}])
        self._add_version(source_data_grouping=[])
        self._add_version(source_data_grouping=None)
        assert self.repo.count_published_with_filled_columns(["source_data_grouping"]) == 1


class TestCompletenessFieldsComeFromConfig:
    """Completeness is defined once, by ``score_weight`` in the metadata-standard config.

    The form's progress bar sums the same weights (served to it in the OpenAPI schema), so
    these assertions pin the shared contract: only weighted fields count, and the weights
    are reachable from the JSON the frontend receives.
    """

    def test_only_fields_with_a_weight_count(self):
        schemas_by_version, _ = collect_structure_data(get_ttl_hash())
        for version, properties in schemas_by_version.items():
            counted = set(_completeness_fields(version))
            for key, prop in properties.items():
                if key in counted:
                    assert prop.score_weight > 0, f"{version}.{key} counted despite weight 0"
                elif prop.score_weight > 0:
                    # Only acceptable reason to drop a weighted field: it has no column.
                    assert key not in models.AlgoritmeVersion.__table__.columns, (
                        f"{version}.{key} has weight {prop.score_weight} but is not counted"
                    )

    def test_preferred_standard_has_weighted_fields(self):
        """A config with every weight at 0 would silently make nothing ever complete."""
        version = publication_standard["preferredVersion"]
        fields = _completeness_fields(version)
        assert fields, f"standard {version} weights every field 0"
        # The required fields of the standard must at least be part of it.
        schemas_by_version, _ = collect_structure_data(get_ttl_hash())
        required = {k for k, p in schemas_by_version[version].items() if p.required}
        assert required <= set(fields), f"unweighted required fields: {required - set(fields)}"

    def test_weights_reach_the_openapi_schema_the_form_reads(self):
        """``store/score.ts`` reads ``score_weight`` out of ``AlgorithmIn.properties``."""
        properties = v1_0.api.openapi()["components"]["schemas"]["AlgorithmIn"]["properties"]
        assert properties["name"]["score_weight"] == 1
        # Weight 0 must be present, not omitted, or the frontend cannot distinguish
        # "does not count" from "field the backend forgot to describe".
        assert properties["organization"]["score_weight"] == 0


class TestColumnIsFilled:
    """Unit-level test for the SQL-predicate helper.

    String types must require both NOT NULL and != ''; other types only
    NOT NULL. This mirrors the prior Python is_filled() semantics that
    callers depend on.
    """

    def test_string_column_predicate_includes_empty_check(self):
        predicate = _column_is_filled(models.AlgoritmeVersion.__table__.c.name)
        sql = str(predicate.compile(compile_kwargs={"literal_binds": True}))
        assert "IS NOT NULL" in sql
        assert "!= ''" in sql

    def test_non_string_column_predicate_only_null_check(self):
        predicate = _column_is_filled(models.AlgoritmeVersion.__table__.c.create_dt)
        sql = str(predicate.compile(compile_kwargs={"literal_binds": True}))
        assert "IS NOT NULL" in sql
        assert "!= ''" not in sql

    def test_json_column_predicate_rejects_json_null_and_empty_array(self):
        predicate = _column_is_filled(models.AlgoritmeVersion.__table__.c.lawful_basis_grouping)
        sql = str(predicate.compile(compile_kwargs={"literal_binds": True}))
        assert "IS NOT NULL" in sql
        assert "jsonb_typeof" in sql
        assert "!= 'null'" in sql
        assert "jsonb_array_length" in sql
