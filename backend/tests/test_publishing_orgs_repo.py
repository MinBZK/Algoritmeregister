"""Tests for AlgoritmeVersionRepository.get_organisations_first_publish_date.

Backs the /organisation/publishing-permonth dashboard trend line: the cumulative
number of organisations that have ever published, dated at each organisation's
first `published` action. The endpoint feeds the repo result through
`create_dict`, so the tests assert both the raw per-organisation rows and the
cumulative series that create_dict produces from them.
"""

import datetime

from sqlalchemy import delete

from app import models
from app.controllers.organisation.public import (
    build_publishing_organisations_permonth,
    get_orgs_count,
)
from app.core.org_type_mapping import org_type_mapping
from app.crud.algoritme_version import AlgoritmeVersionRepository
from app.middleware.authorisation.config._base import Flow
from app.middleware.authorisation.schemas import State
from app.middleware.middleware import get_db
from app.schemas.misc import Language, OperationEnum, OrgType
from app.utils.create_dict import create_dict

UTC = datetime.UTC


def _wipe(db):
    db.execute(delete(models.ActionHistory))
    db.execute(delete(models.AlgoritmeVersion))
    db.execute(delete(models.Algoritme))
    db.execute(delete(models.Organisation))
    db.execute(delete(models.OrganisationDetails))
    db.commit()


class TestPublishingOrganisationsFirstPublishDate:
    @classmethod
    def setup_class(cls):
        cls.db = next(get_db())

    @classmethod
    def teardown_class(cls):
        _wipe(cls.db)
        cls.db.close()

    def setup_method(self):
        _wipe(self.db)
        self.repo = AlgoritmeVersionRepository(self.db)
        self._lars = 10000000

    def _add_org(self, code: str) -> models.Organisation:
        org = models.Organisation(
            code=code,
            org_id=code,
            roo_type=org_type_mapping[Language.NLD][OrgType.gemeente],
            flow=Flow.SELF_PUBLISH_TWO,
        )
        self.db.add(org)
        self.db.flush()
        return org

    def _add_published_algo(
        self,
        org: models.Organisation,
        publish_dt: datetime.datetime,
        *,
        state: State = State.PUBLISHED,
        operation: OperationEnum = OperationEnum.published,
        language: Language = Language.NLD,
    ) -> None:
        """Create one algorithm + version + action-history event for `org`."""
        self._lars += 1
        algo = models.Algoritme(lars=str(self._lars), organisation_id=org.id)
        self.db.add(algo)
        self.db.flush()
        version = models.AlgoritmeVersion(
            algoritme_id=algo.id,
            language=language,
            name="n",
            organization="o",
            state=state,
        )
        self.db.add(version)
        self.db.flush()
        self.db.add(
            models.ActionHistory(
                algoritme_version_id=version.id,
                operation=operation,
                user_id="u",
                create_dt=publish_dt,
            )
        )
        self.db.commit()

    def test_empty_table_returns_empty(self):
        assert self.repo.get_organisations_first_publish_date() == []

    def test_one_row_per_organisation_at_earliest_publish(self):
        # One organisation with two published algorithms: it must count once,
        # dated at the earliest of its two publication events.
        org = self._add_org("a")
        self._add_published_algo(org, datetime.datetime(2023, 3, 10, tzinfo=UTC))
        self._add_published_algo(org, datetime.datetime(2023, 1, 5, tzinfo=UTC))

        rows = self.repo.get_organisations_first_publish_date()
        assert len(rows) == 1
        assert rows[0].create_dt == datetime.datetime(2023, 1, 5, tzinfo=UTC)

    def test_two_organisations_counted_separately(self):
        org_a = self._add_org("a")
        org_b = self._add_org("b")
        self._add_published_algo(org_a, datetime.datetime(2023, 1, 15, tzinfo=UTC))
        self._add_published_algo(org_b, datetime.datetime(2023, 5, 20, tzinfo=UTC))

        rows = self.repo.get_organisations_first_publish_date()
        assert len(rows) == 2

        # create_dict makes the cumulative series: 1 org in 2023-01, 2 by 2023-05.
        series = create_dict(rows)
        by_month = {row["date"]: row["count"] for row in series}
        assert by_month["1-2023"] == 1
        assert by_month["5-2023"] == 2
        assert series[-1]["count"] == 2  # latest month == distinct publishing orgs

    def test_ignores_non_published_versions_and_operations(self):
        org = self._add_org("a")
        # Draft version (never publicly published) → excluded by the state filter.
        self._add_published_algo(
            org,
            datetime.datetime(2023, 2, 1, tzinfo=UTC),
            state=State.STATE_1,
        )
        # Published version but the action is a retraction, not a publish → excluded.
        self._add_published_algo(
            org,
            datetime.datetime(2023, 2, 1, tzinfo=UTC),
            operation=OperationEnum.retracted,
        )
        assert self.repo.get_organisations_first_publish_date() == []

    def test_counts_from_original_publication_after_edit(self):
        # Regression: an algorithm first published in 1-2023 that is later edited creates a
        # new version (published 6-2023) while the original version is superseded (EXPIRED).
        # The organisation must count from its *first* publication (1-2023), not from the
        # current version's date — the query must look across all versions, not only the
        # currently-published one.
        org = self._add_org("a")
        self._lars += 1
        algo = models.Algoritme(lars=str(self._lars), organisation_id=org.id)
        self.db.add(algo)
        self.db.flush()

        # Original version: published 1-2023, later superseded → EXPIRED.
        original = models.AlgoritmeVersion(
            algoritme_id=algo.id,
            language=Language.NLD,
            name="n",
            organization="o",
            state=State.EXPIRED,
        )
        # Current version: the edit, published 6-2023 and still live.
        current = models.AlgoritmeVersion(
            algoritme_id=algo.id,
            language=Language.NLD,
            name="n",
            organization="o",
            state=State.PUBLISHED,
        )
        self.db.add_all([original, current])
        self.db.flush()
        self.db.add_all(
            [
                models.ActionHistory(
                    algoritme_version_id=original.id,
                    operation=OperationEnum.published,
                    user_id="u",
                    create_dt=datetime.datetime(2023, 1, 10, tzinfo=UTC),
                ),
                models.ActionHistory(
                    algoritme_version_id=current.id,
                    operation=OperationEnum.published,
                    user_id="u",
                    create_dt=datetime.datetime(2023, 6, 10, tzinfo=UTC),
                ),
            ]
        )
        self.db.commit()

        rows = self.repo.get_organisations_first_publish_date()
        assert len(rows) == 1
        assert rows[0].create_dt == datetime.datetime(2023, 1, 10, tzinfo=UTC)


class TestBuildPublishingOrganisationsPermonth:
    """Tests for controllers.organisation.public.build_publishing_organisations_permonth.

    The dashboard 'publicerende organisaties' trend must count exactly the same
    organisations as the public organisation page (get_orgs_count): organisations
    with an own published NLD algorithm OR a visible organisation page (show_page),
    each with an NLD name. Real publishers keep their first-publication date; the
    show_page-only organisations have no publication date and no recorded moment for
    when their page was filled in, so they land in the current month and only lift
    the present-day total to match the organisation page.
    """

    @classmethod
    def setup_class(cls):
        cls.db = next(get_db())

    @classmethod
    def teardown_class(cls):
        _wipe(cls.db)
        cls.db.close()

    def setup_method(self):
        _wipe(self.db)
        self._lars = 20000000

    def _add_org(
        self, code: str, *, show_page: bool = False, name: str | None = None
    ) -> models.Organisation:
        """Add an organisation, optionally with an NLD OrganisationDetails name.

        get_publishing_org_ids only counts organisations that have a name in the
        requested language, mirroring the organisation page, so tests that expect an
        organisation to be counted must pass a name.
        """
        org = models.Organisation(
            code=code,
            org_id=code,
            roo_type=org_type_mapping[Language.NLD][OrgType.gemeente],
            flow=Flow.SELF_PUBLISH_TWO,
            show_page=show_page,
        )
        self.db.add(org)
        self.db.flush()
        if name is not None:
            self.db.add(
                models.OrganisationDetails(
                    organisation_id=org.id,
                    language=Language.NLD,
                    name=name,
                )
            )
        self.db.commit()
        return org

    def _add_published_algo(
        self,
        org: models.Organisation,
        publish_dt: datetime.datetime,
    ) -> None:
        self._lars += 1
        algo = models.Algoritme(lars=str(self._lars), organisation_id=org.id)
        self.db.add(algo)
        self.db.flush()
        version = models.AlgoritmeVersion(
            algoritme_id=algo.id,
            language=Language.NLD,
            name="n",
            organization="o",
            state=State.PUBLISHED,
        )
        self.db.add(version)
        self.db.flush()
        self.db.add(
            models.ActionHistory(
                algoritme_version_id=version.id,
                operation=OperationEnum.published,
                user_id="u",
                create_dt=publish_dt,
            )
        )
        self.db.commit()

    def test_empty_returns_empty(self):
        assert build_publishing_organisations_permonth(self.db) == []

    def test_show_page_only_org_counts_towards_total(self):
        # One real publisher (dated 1-2023) and one show_page-only org (never published).
        publisher = self._add_org("a", name="Org A")
        self._add_published_algo(publisher, datetime.datetime(2023, 1, 10, tzinfo=UTC))
        self._add_org("b", show_page=True, name="Org B")

        series = build_publishing_organisations_permonth(self.db)
        # Total counts both; the show_page-only org lifts the present-day total.
        assert series[-1].count == 2
        # History stays truthful: in 1-2023 only the real publisher is counted.
        by_month = {row.date: row.count for row in series}
        assert by_month["1-2023"] == 1

    def test_total_equals_organisation_page_count(self):
        # The whole point of the fix: the trend total must equal get_orgs_count.
        publisher = self._add_org("a", name="Org A")
        self._add_published_algo(publisher, datetime.datetime(2023, 1, 10, tzinfo=UTC))
        self._add_org("b", show_page=True, name="Org B")
        self._add_org("c", show_page=True, name="Org C")

        series = build_publishing_organisations_permonth(self.db)
        page_count = get_orgs_count(self.db, Language.NLD)
        assert series[-1].count == page_count == 3

    def test_publisher_without_nld_name_excluded_like_org_page(self):
        # The organisation page only counts orgs with an NLD name, so a publisher
        # lacking one is excluded here too — keeping the two figures aligned.
        publisher = self._add_org("a")  # no OrganisationDetails name
        self._add_published_algo(publisher, datetime.datetime(2023, 1, 10, tzinfo=UTC))

        assert build_publishing_organisations_permonth(self.db) == []
        assert get_orgs_count(self.db, Language.NLD) == 0
