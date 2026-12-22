from sqlalchemy import delete, select

from app import models, schemas
from app.core.org_type_mapping import org_type_mapping
from app.crud.organisation import OrganisationRepository
from app.crud.organisation_details import OrganisationDetailsRepository
from app.middleware.authorisation.config._base import Flow
from app.middleware.middleware import get_db
from app.schemas.misc import Language, OrgType


class TestOrganisationDetailsRepo:
    def setup_method(self):
        self.db = next(get_db())
        self.clean_up()
        self.org_details_repo = OrganisationDetailsRepository(self.db)
        self.org_repo = OrganisationRepository(self.db)

        self.test_org = schemas.OrganisationIn(
            code="test_org",
            org_id="test_org",
            roo_type=org_type_mapping[Language.NLD][OrgType.gemeente],
            flow=Flow.SELF_PUBLISH_TWO,
            show_page=False,
        )
        self.org_repo.add(self.test_org)

    def teardown_method(self):
        self.clean_up()
        self.db.close()

    def clean_up(self):
        self.db.execute(delete(models.Organisation))
        self.db.execute(delete(models.OrganisationDetails))
        self.db.commit()

    def get_org(self, org_id):
        org = self.db.scalars(
            select(models.Organisation).where(models.Organisation.org_id == org_id)
        ).first()
        return org

    def create_org_detail(self, org, lang=Language.NLD):
        org_detail_entry = schemas.OrganisationDetailsIn(
            name="Test Org",
            organisation_id=org.id,
            language=lang,
            contact_info="Test",
            about="test",
        )
        added_org_details = self.org_details_repo.add(org_detail_entry)
        return added_org_details

    def test_add(self):
        org = self.get_org(self.test_org.org_id)
        assert org is not None
        added_org_details = self.create_org_detail(org)
        self.db.commit()
        assert isinstance(added_org_details, schemas.OrganisationDetailsDB)

    def test_get_all(self):
        test_org2 = schemas.OrganisationIn(
            code="test_org2",
            org_id="test_org2",
            roo_type=org_type_mapping[Language.NLD][OrgType.gemeente],
            flow=Flow.SELF_PUBLISH_TWO,
            show_page=False,
        )
        self.org_repo.add(test_org2)
        org2 = self.get_org(test_org2.org_id)
        assert org2 is not None
        self.create_org_detail(org2)

        results = self.org_details_repo.get_all()
        self.db.commit()
        assert all(isinstance(r, schemas.OrganisationDetailsDB) for r in results)

    def test_update_by_id(self):
        self.db.execute(delete(models.OrganisationDetails))
        self.db.commit()
        org = self.get_org(self.test_org.org_id)
        assert org is not None

        added_org_details = self.create_org_detail(org)
        self.db.commit()

        fake_db_org_edited = schemas.OrganisationDetailsIn(
            name="Test Org edited",
            organisation_id=org.id,
            language=Language.NLD,
            contact_info="Test edited",
            about="test edited",
        )
        updated_org_details = self.org_details_repo.update_by_id(
            added_org_details.id, fake_db_org_edited
        )
        self.db.commit()
        assert isinstance(updated_org_details, schemas.OrganisationDetailsDB)
        assert updated_org_details.name == fake_db_org_edited.name

    def test_get_shown_by_org_id_by_lang(self):
        org_detail_none = self.org_details_repo.get_shown_by_org_id_by_lang(
            self.test_org.org_id, Language.NLD
        )
        assert org_detail_none is None
        self.db.execute(delete(models.Organisation))
        self.db.commit()

        test_org = schemas.OrganisationIn(
            code="test_org",
            org_id="test_org",
            roo_type=org_type_mapping[Language.NLD][OrgType.gemeente],
            flow=Flow.SELF_PUBLISH_TWO,
            show_page=True,
        )
        self.org_repo.add(test_org)
        self.db.commit()

        org = self.get_org(test_org.org_id)
        assert org is not None
        added_org_details = self.create_org_detail(org)
        self.db.commit()
        org_detail = self.org_details_repo.get_shown_by_org_id_by_lang(
            test_org.org_id, Language.NLD
        )
        self.db.commit()
        assert isinstance(org_detail, schemas.OrganisationDetailsDB)
        assert org_detail.name == added_org_details.name
        assert org_detail.organisation_id == org.id
        assert org_detail.language == Language.NLD
        assert org_detail.show_page is True

    def test_get_by_org_id_by_lang(self):
        org = self.get_org(self.test_org.org_id)
        assert org is not None
        org_details_none = self.org_details_repo.get_by_org_id_by_lang(org.id, Language.NLD)
        assert org_details_none is None

        self.create_org_detail(org)
        self.db.commit()
        org_details = self.org_details_repo.get_by_org_id_by_lang(org.id, Language.NLD)
        assert org_details is not None
        assert isinstance(org_details, schemas.OrganisationDetailsDB)
        assert org_details.organisation_id == org.id

    def test_get_by_name(self):
        org = self.get_org(self.test_org.org_id)
        assert org is not None
        self.create_org_detail(org)
        self.db.commit()
        org_details = self.org_details_repo.get_by_name("Test Org")
        assert isinstance(org_details, schemas.OrganisationDetailsDB)
        assert org_details.name == "Test Org"

    def test_count_org_configs_by_lang_empty(self):
        # No org_details rows yet — count should be zero
        assert self.org_details_repo.count_org_configs_by_lang(Language.NLD) == 0

    def test_count_org_configs_by_lang_matches_get(self):
        org = self.get_org(self.test_org.org_id)
        assert org is not None
        self.create_org_detail(org)
        self.db.commit()

        # Count must equal the row count from the page-fetching method when no
        # pagination is applied. This is the invariant the controller relies on.
        page = self.org_details_repo.get_org_configs_by_lang(Language.NLD)
        count = self.org_details_repo.count_org_configs_by_lang(Language.NLD)
        assert count == len(page) == 1

    def test_count_org_configs_by_lang_with_q_filter(self):
        org = self.get_org(self.test_org.org_id)
        assert org is not None
        self.create_org_detail(org)
        self.db.commit()

        # q filter applies to both get and count
        assert self.org_details_repo.count_org_configs_by_lang(Language.NLD, q="test") == 1
        assert self.org_details_repo.count_org_configs_by_lang(Language.NLD, q="nomatch") == 0

    def test_count_org_configs_by_org_id_list_by_lang(self):
        org = self.get_org(self.test_org.org_id)
        assert org is not None
        self.create_org_detail(org)
        self.db.commit()

        # Matching org_id list returns 1
        c = self.org_details_repo.count_org_configs_by_org_id_list_by_lang(
            [self.test_org.org_id], Language.NLD
        )
        assert c == 1

        # Empty list returns 0 (no orgs match)
        assert self.org_details_repo.count_org_configs_by_org_id_list_by_lang([], Language.NLD) == 0

        # Non-matching org_id returns 0
        c = self.org_details_repo.count_org_configs_by_org_id_list_by_lang(
            ["does_not_exist"], Language.NLD
        )
        assert c == 0
