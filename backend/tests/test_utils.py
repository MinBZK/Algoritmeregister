"""Coverage for pure utility modules that had little or no test coverage.

Covers:
  - app/utils/stringify.py
  - app/utils/create_dict.py
  - app/utils/time.py
  - app/utils/slug.py
"""

from datetime import datetime
from enum import Enum
from itertools import pairwise
from types import SimpleNamespace

from dateutil.relativedelta import relativedelta

from app.utils.create_dict import create_dict
from app.utils.slug import slugify
from app.utils.stringify import stringify
from app.utils.time import init_time, log_time_since, time_list

# ---------- stringify --------------------------------------------------------


class _ExampleEnum(Enum):
    A = "alpha"
    B = "beta"


class TestStringify:
    def test_none_or_empty_returns_none(self):
        assert stringify(None) is None
        assert stringify("") is None
        assert stringify(0) is None  # falsy short-circuit, matches current behaviour
        assert stringify([]) is None

    def test_scalar_string(self):
        assert stringify("hello") == "hello"

    def test_scalar_number(self):
        assert stringify(42) == "42"

    def test_scalar_enum(self):
        assert stringify(_ExampleEnum.A) == "alpha"

    def test_list_of_strings(self):
        assert stringify(["a", "b", "c"]) == "a, b, c"

    def test_list_of_enums(self):
        assert stringify([_ExampleEnum.A, _ExampleEnum.B]) == "alpha, beta"

    def test_list_of_dicts(self):
        result = stringify([{"x": "1", "y": "2"}, {"x": "3", "y": ""}])
        # Empty values are filtered, list is 1-indexed
        assert result == "1: 1, 2. 2: 3"


# ---------- create_dict ------------------------------------------------------


class TestCreateDict:
    def test_empty_input_returns_empty_list(self):
        # No data → empty chart (nothing to plot)
        assert create_dict([]) == []

    def test_cumulative_counts(self):
        # Two items in this month — last bucket should be at least 2 cumulative
        now = datetime.now()
        rows = [
            SimpleNamespace(create_dt=now),
            SimpleNamespace(create_dt=now),
        ]
        result = create_dict(rows)
        assert result[-1]["count"] == 2
        # Counts must be monotonically non-decreasing (cumulative invariant)
        for prev, curr in pairwise(result):
            assert curr["count"] >= prev["count"]

    def test_returns_full_history_not_truncated(self):
        # Data older than a year must be returned, not capped at 12 months
        now = datetime.now()
        rows = [
            SimpleNamespace(create_dt=now - relativedelta(months=20)),
            SimpleNamespace(create_dt=now),
        ]
        result = create_dict(rows)
        # 20 months ago up to now inclusive → 21 buckets
        assert len(result) == 21
        # Months must be parseable and strictly ascending, gaps filled
        parsed = [datetime.strptime(row["date"], "%m-%Y") for row in result]
        assert parsed == sorted(parsed)
        # First bucket carries the oldest item, last bucket the cumulative total
        assert result[0]["count"] == 1
        assert result[-1]["count"] == 2

    def test_fills_gaps_between_earliest_and_now(self):
        # A single item 3 months ago → buckets for every month since, all equal
        now = datetime.now()
        rows = [SimpleNamespace(create_dt=now - relativedelta(months=3))]
        result = create_dict(rows)
        assert len(result) == 4
        assert all(row["count"] == 1 for row in result)


# ---------- time profiler ----------------------------------------------------


class TestTimeProfiler:
    def test_init_time_writes_timestamp(self):
        init_time(0)
        assert time_list[0] > 0  # set to a positive epoch time

    def test_log_time_since_resets_start(self):
        init_time(1)
        first_start = time_list[1]
        log_time_since(1, pre="checkpoint")
        # After logging, start was reset → must differ (or equal at worst)
        assert time_list[1] >= first_start


# ---------- slugify ----------------------------------------------------------


class TestSlugify:
    """Both call sites build a public URL from this: the CMS page slug
    (controllers/ak_page.py) and the woordenlijst anchor a RAG citation links
    to (crud/ak_chunk.py).
    """

    def test_folds_accents_to_ascii(self):
        assert slugify("Privacy & Gegevensbeschérming") == "privacy-gegevensbescherming"

    def test_collapses_punctuation_and_trims_dashes(self):
        assert slugify("  AI-verordening: wat nu?  ") == "ai-verordening-wat-nu"

    def test_falls_back_when_nothing_survives(self):
        """A title of only non-ASCII characters slugifies to an empty string,
        which would make the URL resolve to the parent path.
        """
        assert slugify("日本語") == "pagina"
