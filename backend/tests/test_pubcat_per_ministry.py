import datetime

from sqlalchemy import delete

from app import models, schemas
from app.controllers import smart_search
from app.core.org_type_mapping import org_type_mapping
from app.crud.algoritme_version import _permitted_values
from app.crud.organisation import OrganisationRepository
from app.middleware.authorisation.config._base import Flow
from app.middleware.authorisation.schemas import State
from app.middleware.middleware import get_db
from app.schemas.misc import Language, OrgType, RelationWithMinistry

EZK = RelationWithMinistry.economische_zaken


class TestPubcatPerMinistry:
    """The 'Publicatiecategorieën per ministerie' overview must agree cell-for-cell with the
    algorithm overview's ?ministry= / ?publicationcategory= filter, so clicking a number
    lands on exactly those algorithms."""

    def setup_class(self):
        self.db = next(get_db())

    def setup_method(self):
        self.clean_up()

    def teardown_method(self):
        self.clean_up()

    def teardown_class(self):
        self.db.close()

    def clean_up(self):
        self.db.execute(delete(models.AlgoritmeVersion))
        self.db.execute(delete(models.Algoritme))
        self.db.execute(delete(models.Organisation))
        self.db.execute(delete(models.OrganisationDetails))
        self.db.commit()

    def _add_org(self, code, org_id, org_type, **kwargs):
        org = models.Organisation(
            code=code,
            org_id=org_id,
            roo_type=org_type_mapping[Language.NLD][org_type],
            flow=Flow.SELF_PUBLISH_TWO,
            **kwargs,
        )
        self.db.add(org)
        self.db.flush()
        return org

    def _add_published_algo(self, org, lars, category_by_lang):
        algo = models.Algoritme(lars=lars, organisation_id=org.id)
        self.db.add(algo)
        self.db.flush()
        for lang, category in category_by_lang.items():
            self.db.add(
                models.AlgoritmeVersion(
                    algoritme_id=algo.id,
                    language=lang,
                    state=State.PUBLISHED,
                    name=f"Algo {lars} {lang}",
                    publication_category=category,
                    create_dt=datetime.datetime.now(),
                )
            )
        self.db.flush()

    def _build_dataset(self):
        """EZK ministry + one EZK agentschap. Counts: A=2, B=1, C=1, plus one uncategorised
        (older standard) that counts only toward Total, and one gemeente algo that must be
        excluded (non-national)."""
        order = _permitted_values("publication_category")  # canonical [A, B, C] (Dutch)
        a, b, c = order

        ezk = self._add_org("ezk", "mnre_ezk", OrgType.ministerie, official_name_without_type=EZK)
        self._add_published_algo(ezk, "00000001", {Language.NLD: a})
        self._add_published_algo(ezk, "00000002", {Language.NLD: a})
        self._add_published_algo(ezk, "00000003", {Language.NLD: c})
        # Uncategorised (publication_category is None) — counts only in Total.
        self._add_published_algo(ezk, "00000004", {Language.NLD: None})

        # Agentschap belonging to EZK via relation_with_ministry → category B.
        rvo = self._add_org(
            "rvo",
            "rvo_org",
            OrgType.agentschap,
            relation_with_ministry=EZK,
            official_name_without_type="Rijksdienst voor Ondernemend Nederland",
        )
        self._add_published_algo(rvo, "00000005", {Language.NLD: b})

        # Municipality with a (misleading) relation_with_ministry — must NOT count, it is not
        # a national organisation and the ?ministry= filter excludes it too.
        gem = self._add_org("gem", "gem_org", OrgType.gemeente, relation_with_ministry=EZK)
        self._add_published_algo(gem, "00000006", {Language.NLD: a})

        self.db.commit()
        return order

    def _assert_matches_overview(self, language, row):
        """Every cell equals what perform_smart_search returns for the same params."""
        total_resp = smart_search.perform_smart_search(
            algoritme_query=schemas.AlgoritmeQuery(ministry=row.name),
            db=self.db,
            language=language,
        )
        assert total_resp.total_count == row.total

        for value, count in [
            (row.high_risk_value, row.high_risk),
            (row.impactful_value, row.impactful),
            (row.other_value, row.other),
        ]:
            resp = smart_search.perform_smart_search(
                algoritme_query=schemas.AlgoritmeQuery(
                    ministry=row.name, publicationcategory=value
                ),
                db=self.db,
                language=language,
            )
            assert resp.total_count == count

    def test_counts_nld(self):
        order = self._build_dataset()
        a, b, c = order
        org_repo = OrganisationRepository(self.db)
        rows = org_repo.get_overview_published_by_pubcat_per_ministry(Language.NLD)

        assert len(rows) == len(RelationWithMinistry)
        ezk = next(r for r in rows if r.name == EZK)
        assert (ezk.high_risk, ezk.impactful, ezk.other) == (2, 1, 1)
        assert ezk.total == 5  # 2 + 1 + 1 + 1 uncategorised
        assert (ezk.high_risk_value, ezk.impactful_value, ezk.other_value) == (a, b, c)

        # A ministry without data is present with all-zero counts.
        fin = next(r for r in rows if r.name == RelationWithMinistry.financiën)
        assert (fin.total, fin.high_risk, fin.impactful, fin.other) == (0, 0, 0, 0)

        self._assert_matches_overview(Language.NLD, ezk)
