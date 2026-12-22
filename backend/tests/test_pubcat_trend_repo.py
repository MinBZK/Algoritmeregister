from datetime import UTC, datetime

from sqlalchemy import delete

from app import models
from app.crud.algoritme_version import AlgoritmeVersionRepository
from app.middleware.authorisation.schemas import State
from app.middleware.middleware import get_db
from app.schemas.misc import Language, OperationEnum, OrgType

"""Tests for the per-publication-category monthly trend reconstruction
(get_pubcat_counts_permonth). Shares the per-version interval logic with the status
trend, so these focus on the publication_category values and the stray-retraction edge.
"""


def _utc(year: int, month: int, day: int) -> datetime:
    return datetime(year, month, day, 12, 0, 0, tzinfo=UTC)


class TestPubcatTrendRepo:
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

        # --- Algorithm A: Impactvolle -> Overige, plus a stray late retraction ---
        algo_a = models.Algoritme(lars="AAAAAAAA", organisation_id=org.id)
        self.db.add(algo_a)
        self.db.flush()
        a_v1 = models.AlgoritmeVersion(
            algoritme_id=algo_a.id,
            language=Language.NLD,
            publication_category="Impactvolle algoritmes",
            state=State.EXPIRED,
            create_dt=_utc(2024, 1, 15),
        )
        a_v2 = models.AlgoritmeVersion(
            algoritme_id=algo_a.id,
            language=Language.NLD,
            publication_category="Overige algoritmes",
            state=State.PUBLISHED,
            create_dt=_utc(2024, 3, 10),
        )
        self.db.add_all([a_v1, a_v2])
        self.db.flush()

        # --- Algorithm B: Hoog-risico, published then retracted (count must drop) ---
        algo_b = models.Algoritme(lars="BBBBBBBB", organisation_id=org.id)
        self.db.add(algo_b)
        self.db.flush()
        b_v1 = models.AlgoritmeVersion(
            algoritme_id=algo_b.id,
            language=Language.NLD,
            publication_category="Hoog-risico AI-systeem",
            state=State.EXPIRED,
            create_dt=_utc(2024, 2, 1),
        )
        self.db.add(b_v1)
        self.db.flush()

        events = [
            (a_v1.id, OperationEnum.published, _utc(2024, 1, 20)),
            (a_v1.id, OperationEnum.retracted, _utc(2024, 3, 15)),
            (a_v2.id, OperationEnum.published, _utc(2024, 3, 15)),
            # stray late retraction on the OLD version — must not close v2's interval
            (a_v1.id, OperationEnum.retracted, _utc(2024, 5, 1)),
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

        series = self.repo.get_pubcat_counts_permonth(Language.NLD)
        self.by_cat = {s.category: {d.date: d.count for d in s.data} for s in series}

    def teardown_class(self):
        self.db.execute(delete(models.ActionHistory))
        self.db.execute(delete(models.AlgoritmeVersion))
        self.db.execute(delete(models.Algoritme))
        self.db.execute(delete(models.Organisation))
        self.db.commit()
        self.db.close()

    def test_returns_three_category_series(self):
        assert set(self.by_cat) == {
            "Hoog-risico AI-systeem",
            "Impactvolle algoritmes",
            "Overige algoritmes",
        }

    def test_impactvolle_then_switches_to_overige(self):
        impact = self.by_cat["Impactvolle algoritmes"]
        overige = self.by_cat["Overige algoritmes"]
        # Jan/Feb: A published as "Impactvolle algoritmes"
        assert impact["1-2024"] == 1
        assert impact["2-2024"] == 1
        assert overige["1-2024"] == 0
        # Mar onward: A switched to "Overige algoritmes"
        assert impact["3-2024"] == 0
        assert overige["3-2024"] == 1
        assert overige["4-2024"] == 1

    def test_stray_retraction_of_old_version_does_not_close_new_interval(self):
        # The 2024-05-01 retraction targets v1 (already superseded); v2 stays published.
        assert self.by_cat["Overige algoritmes"]["5-2024"] == 1

    def test_retracted_algorithm_drops_out(self):
        hoog = self.by_cat["Hoog-risico AI-systeem"]
        assert hoog["2-2024"] == 1
        assert hoog["3-2024"] == 1
        # Retracted 2024-04-05 -> not counted at end of April
        assert hoog["4-2024"] == 0
