from datetime import UTC, datetime

from sqlalchemy import delete

from app import models
from app.crud.algoritme_version import AlgoritmeVersionRepository
from app.middleware.authorisation.schemas import State
from app.middleware.middleware import get_db
from app.schemas.misc import Language, OperationEnum, OrgType

"""Tests for the per-status monthly trend reconstruction (get_status_counts_permonth).

The counts are rebuilt from action_history + each version's status. Intervals are built
*per version*, so a stray late retraction of an older version must not close a newer
version's interval. These tests build a controlled event history and assert the resulting
point-in-time monthly series.
"""


def _utc(year: int, month: int, day: int) -> datetime:
    return datetime(year, month, day, 12, 0, 0, tzinfo=UTC)


class TestStatusTrendRepo:
    def setup_class(self):
        self.db = next(get_db())
        self.repo = AlgoritmeVersionRepository(self.db)

        self.db.execute(delete(models.ActionHistory))
        self.db.execute(delete(models.AlgoritmeVersion))
        self.db.execute(delete(models.Algoritme))
        self.db.execute(delete(models.Organisation))
        self.db.commit()

        org = models.Organisation(code="sandbox", org_id="sandbox", type=OrgType.gemeente)
        self.db.add(org)
        self.db.flush()

        # --- Algorithm A: In ontwikkeling -> In gebruik, plus a stray late retraction ---
        algo_a = models.Algoritme(lars="AAAAAAAA", organisation_id=org.id)
        self.db.add(algo_a)
        self.db.flush()
        a_v1 = models.AlgoritmeVersion(
            algoritme_id=algo_a.id,
            language=Language.NLD,
            status="In ontwikkeling",
            state=State.EXPIRED,
            create_dt=_utc(2024, 1, 15),
        )
        a_v2 = models.AlgoritmeVersion(
            algoritme_id=algo_a.id,
            language=Language.NLD,
            status="In gebruik",
            state=State.PUBLISHED,
            create_dt=_utc(2024, 3, 10),
        )
        self.db.add_all([a_v1, a_v2])
        self.db.flush()

        # --- Algorithm B: Buiten gebruik, published then retracted (count must drop) ---
        algo_b = models.Algoritme(lars="BBBBBBBB", organisation_id=org.id)
        self.db.add(algo_b)
        self.db.flush()
        b_v1 = models.AlgoritmeVersion(
            algoritme_id=algo_b.id,
            language=Language.NLD,
            status="Buiten gebruik",
            state=State.EXPIRED,
            create_dt=_utc(2024, 2, 1),
        )
        self.db.add(b_v1)
        self.db.flush()

        events = [
            # A: v1 published Jan, superseded by v2 in Mar
            (a_v1.id, OperationEnum.published, _utc(2024, 1, 20)),
            (a_v1.id, OperationEnum.retracted, _utc(2024, 3, 15)),
            (a_v2.id, OperationEnum.published, _utc(2024, 3, 15)),
            # stray late retraction on the OLD version — must not close v2's interval
            (a_v1.id, OperationEnum.retracted, _utc(2024, 5, 1)),
            # B: published Feb, retracted Apr
            (b_v1.id, OperationEnum.published, _utc(2024, 2, 5)),
            (b_v1.id, OperationEnum.retracted, _utc(2024, 4, 5)),
        ]
        self.db.add_all(
            models.ActionHistory(
                algoritme_version_id=vid, operation=op, user_id="test", create_dt=dt
            )
            for vid, op, dt in events
        )
        self.db.commit()

        series = self.repo.get_status_counts_permonth(Language.NLD)
        self.by_status = {s.status: {d.date: d.count for d in s.data} for s in series}

    def teardown_class(self):
        self.db.execute(delete(models.ActionHistory))
        self.db.execute(delete(models.AlgoritmeVersion))
        self.db.execute(delete(models.Algoritme))
        self.db.execute(delete(models.Organisation))
        self.db.commit()
        self.db.close()

    def test_returns_three_status_series(self):
        assert set(self.by_status) == {"In ontwikkeling", "In gebruik", "Buiten gebruik"}

    def test_history_starts_at_first_publication_month(self):
        # Earliest publication is 2024-01, so every series starts there with no gaps.
        assert self.by_status["In gebruik"].get("1-2024") == 0
        assert "12-2023" not in self.by_status["In gebruik"]

    def test_in_ontwikkeling_then_switches_to_in_gebruik(self):
        dev = self.by_status["In ontwikkeling"]
        use = self.by_status["In gebruik"]
        # Jan/Feb: A is published as "In ontwikkeling"
        assert dev["1-2024"] == 1
        assert dev["2-2024"] == 1
        assert use["1-2024"] == 0
        # Mar onward: A switched to "In gebruik"
        assert dev["3-2024"] == 0
        assert use["3-2024"] == 1
        assert use["4-2024"] == 1

    def test_stray_retraction_of_old_version_does_not_close_new_interval(self):
        # The 2024-05-01 retraction targets v1 (already superseded); v2 stays published.
        assert self.by_status["In gebruik"]["5-2024"] == 1

    def test_retracted_algorithm_drops_out(self):
        buiten = self.by_status["Buiten gebruik"]
        assert buiten["2-2024"] == 1
        assert buiten["3-2024"] == 1
        # Retracted 2024-04-05 -> not counted at end of April
        assert buiten["4-2024"] == 0
