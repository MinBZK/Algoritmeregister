import datetime
import json

from fastapi import BackgroundTasks
from sqlalchemy import delete, select

from app import controllers, models, schemas
from app.controllers.action import (
    update_state_by_lars,
)
from app.core.org_type_mapping import org_type_mapping
from app.crud.organisation import OrganisationRepository
from app.middleware.authorisation.config._base import Flow
from app.middleware.authorisation.schemas import Role, State
from app.middleware.middleware import get_db
from app.schemas.misc import Language, OrgType, RelationWithMinistry
from app.services.keycloak import KeycloakUser


class TestOrganisationRepo:
    def setup_class(self):
        self.user_regular = KeycloakUser(
            username="test",
            groups=["sandbox"],
            roles=[Role.ROLE_1],
            id="2",
            first_name="",
            last_name="",
        )
        self.db = next(get_db())

    def setup_method(self):
        self.clean_up()

    def teardown_method(self):
        self.clean_up()

    def teardown_class(self):
        self.db.close()

    def clean_up(self):
        self.db.execute(delete(models.ActionHistory))
        self.db.execute(delete(models.AlgoritmeVersion))
        self.db.execute(delete(models.Algoritme))
        self.db.execute(delete(models.Organisation))
        self.db.execute(delete(models.OrganisationDetails))
        self.db.commit()

    def create_organisation(
        self,
        code="sandbox",
        org_id="sandbox_org_id",
        org_type: OrgType = OrgType.gemeente,
        flow=Flow.SELF_PUBLISH_TWO,
        **overrides,
    ):
        sandbox_org = models.Organisation(
            code=code,
            org_id=org_id,
            roo_type=org_type_mapping[Language.NLD][org_type],
            flow=flow,
            **overrides,
        )
        self.db.add(sandbox_org)
        self.db.commit()
        return sandbox_org

    def test_organisation_get_all(self):
        self.create_organisation()
        org_repo = OrganisationRepository(self.db)
        result = org_repo.get_all()
        assert isinstance(result, list)
        assert all(isinstance(o, schemas.OrganisationDB) for o in result)
        assert any(o.code == "sandbox" for o in result)
        self.db.execute(delete(models.Organisation))
        self.db.commit()

    def test_organisation_delete_by_code(self):
        self.create_organisation()
        org_repo = OrganisationRepository(self.db)
        org_repo.delete_by_code("sandbox")
        result = org_repo.get_all()
        assert result == []

    def test_organisation_get_by_code(self):
        self.create_organisation()
        org_repo = OrganisationRepository(self.db)
        result = org_repo.get_by_code("sandbox")
        assert result is not None
        assert result.code == "sandbox"

    def test_organisation_get_by_lars(self):
        filename = "tests/files/algorithm_5_v1_0.json"
        with open(filename) as file:
            data = json.load(file)
        self.body = schemas.AlgoritmeVersionContent(**data)
        sandbox_org = self.create_organisation(flow=Flow.ICTU_LAST)
        post_response = controllers.post_one(
            "sandbox_org_id", self.body, self.db, self.user_regular
        )
        self.lars_code = post_response.lars_code
        org_repo = OrganisationRepository(self.db)
        result = org_repo.get_by_lars(self.lars_code)
        assert result is not None
        assert result.code == sandbox_org.code

    def test_organisation_get_by_type(self):
        self.create_organisation()
        org_repo = OrganisationRepository(self.db)
        result = org_repo.get_by_type(OrgType.gemeente)
        assert isinstance(result, list)
        assert all(isinstance(o, schemas.OrganisationDB) for o in result)
        assert any(o.roo_type == org_type_mapping[Language.NLD][OrgType.gemeente] for o in result)

    def test_organisation_delete_by_org_id(self):
        self.create_organisation()
        org_repo = OrganisationRepository(self.db)
        org_repo.delete_by_org_id("sandbox_org_id")
        result = org_repo.get_all()
        assert result == []

    def test_organisation_get_org_code_to_org_id_mapping(self):
        self.create_organisation()
        org_repo = OrganisationRepository(self.db)
        result = org_repo.get_org_code_to_org_id_mapping()
        assert isinstance(result, dict)
        assert result.get("sandbox") == "sandbox_org_id"

    def test_organisation_gen_published_nl_algos(self):
        filename = "tests/files/algorithm_5_v1_0.json"
        with open(filename) as file:
            data = json.load(file)
        self.body = schemas.AlgoritmeVersionContent(**data)
        self.create_organisation(flow=Flow.ICTU_LAST)
        post_response = controllers.post_one(
            "sandbox_org_id", self.body, self.db, self.user_regular
        )
        self.lars_code = post_response.lars_code
        background_tasks = BackgroundTasks()
        update_state_by_lars(
            self.db,
            self.user_regular,
            self.lars_code,
            "sandbox_org_id",
            "release",
            background_tasks,
        )
        update_state_by_lars(
            self.db,
            self.user_regular,
            self.lars_code,
            "sandbox_org_id",
            "publish",
            background_tasks,
        )

        org_repo = OrganisationRepository(self.db)
        subq = org_repo.gen_published_nl_algos()
        results = self.db.execute(subq.select()).scalars().all()
        assert len(results) == 1

    def test_organisation_gen_organisation_details_lang(self):
        sandbox_org = models.Organisation(
            code="sandbox",
            org_id="sandbox",
            roo_type=org_type_mapping[Language.NLD][OrgType.gemeente],
            flow=Flow.ICTU_LAST,
        )
        self.db.add(sandbox_org)
        self.db.flush()
        sandbox_org_details = models.OrganisationDetails(
            organisation_id=sandbox_org.id,
            language=Language.NLD,
            name="Sandbox Organisatie",
            create_dt=datetime.datetime.now(),
        )
        self.db.add(sandbox_org_details)
        self.db.commit()
        org_repo = OrganisationRepository(self.db)
        subq = org_repo.gen_organisation_details_lang(Language.NLD)
        results = self.db.execute(subq.select()).all()
        assert len(results) == 1
        assert results[0].name == "Sandbox Organisatie"
        subq = org_repo.gen_organisation_details_lang(
            Language.NLD, models.OrganisationDetails.name == "Sandbox Organisatie"
        )
        results = self.db.execute(subq.select()).all()
        assert len(results) == 1

    def test_organisation_filter_org_types(self):
        def nld(t: OrgType) -> str:
            return org_type_mapping[Language.NLD][t]

        orgs = [
            models.Organisation(
                code="org1",
                org_id="org1",
                roo_type=nld(OrgType.gemeente),
                flow=Flow.SELF_PUBLISH_TWO,
            ),
            models.Organisation(
                code="org2",
                org_id="org2",
                roo_type=nld(OrgType.adviescollege),
                flow=Flow.SELF_PUBLISH_TWO,
            ),
            models.Organisation(
                code="org3",
                org_id="org3",
                roo_type=nld(OrgType.ministerie),
                flow=Flow.SELF_PUBLISH_TWO,
            ),
            models.Organisation(
                code="org4",
                org_id="org4",
                roo_type=nld(OrgType.agentschap),
                flow=Flow.SELF_PUBLISH_TWO,
            ),
            models.Organisation(
                code="org5",
                org_id="org5",
                roo_type=nld(OrgType.politie),
                flow=Flow.SELF_PUBLISH_TWO,
            ),
            models.Organisation(
                code="org6",
                org_id="org6",
                roo_type=nld(OrgType.organisatie_met_overheidsbemoeienis),
                flow=Flow.SELF_PUBLISH_TWO,
            ),
            models.Organisation(
                code="org7",
                org_id="org7",
                roo_type=nld(OrgType.zelfstandig_bestuursorgaan),
                flow=Flow.SELF_PUBLISH_TWO,
            ),
            models.Organisation(
                code="org8",
                org_id="org8",
                roo_type=nld(OrgType.rechtspraak),
                flow=Flow.SELF_PUBLISH_TWO,
            ),
            models.Organisation(
                code="org9",
                org_id="org9",
                roo_type=nld(OrgType.openbaar_lichaam_voor_beroep_en_bedrijf),
                flow=Flow.SELF_PUBLISH_TWO,
            ),
            models.Organisation(
                code="org10",
                org_id="org10",
                roo_type=nld(OrgType.interdepartementale_commissie),
                flow=Flow.SELF_PUBLISH_TWO,
            ),
            models.Organisation(
                code="org11",
                org_id="org11",
                roo_type=nld(OrgType.koepelorganisatie),
                flow=Flow.SELF_PUBLISH_TWO,
            ),
            models.Organisation(
                code="org12",
                org_id="org12",
                roo_type=nld(OrgType.regionaal_samenwerkingsorgaan),
                flow=Flow.SELF_PUBLISH_TWO,
            ),
            models.Organisation(
                code="org13",
                org_id="org13",
                roo_type=nld(OrgType.organisatieonderdeel),
                flow=Flow.SELF_PUBLISH_TWO,
            ),
        ]
        self.db.add_all(orgs)
        self.db.commit()
        org_repo = OrganisationRepository(self.db)
        subq = select(models.Organisation).subquery()
        result_ministeries = self.db.execute(org_repo.get_ministeries_KD(subq)).all()
        assert len(result_ministeries) == 1
        result_agentschappen = self.db.execute(org_repo.get_agentschappen(subq)).all()
        assert len(result_agentschappen) == 1
        result_uto = self.db.execute(org_repo.get_UTO(subq)).all()
        assert len(result_uto) == 5
        result_boo = self.db.execute(org_repo.get_BOO(subq)).all()
        assert len(result_boo) == 4
        result_overig = self.db.execute(org_repo.get_Overig(subq)).all()
        assert len(result_overig) == 2
        result_overig_public = self.db.execute(org_repo.get_OverigPublic(subq)).all()
        assert len(result_overig_public) == 2

    def test_kd_count_uses_official_name_without_type(self):
        """
        KD count must match via official_name_without_type, not the OrganisationDetails
        display name. Regression test: ministries whose display name diverged from their
        official_name_without_type (e.g. EZK still showing "en Klimaat") used to produce
        KD=0 even when they had published algorithms.
        """
        ministry = models.Organisation(
            code="ezk",
            org_id="mnre_ezk_test",
            roo_type=org_type_mapping[Language.NLD][OrgType.ministerie],
            official_name_without_type=RelationWithMinistry.economische_zaken,
            show_page=True,
            flow=Flow.SELF_PUBLISH_TWO,
        )
        self.db.add(ministry)
        self.db.flush()

        # Stale display name — has the old "en Klimaat" suffix that no longer
        # matches the RelationWithMinistry value "Economische Zaken".
        self.db.add(
            models.OrganisationDetails(
                organisation_id=ministry.id,
                language=Language.NLD,
                name="Ministerie van Economische Zaken en Klimaat",
                create_dt=datetime.datetime.now(),
            )
        )

        algoritme = models.Algoritme(lars="00000001", organisation_id=ministry.id)
        self.db.add(algoritme)
        self.db.flush()

        self.db.add(
            models.AlgoritmeVersion(
                algoritme_id=algoritme.id,
                language=Language.NLD,
                state=State.PUBLISHED,
                name="Test algoritme EZK",
            )
        )
        self.db.commit()

        org_repo = OrganisationRepository(self.db)
        results = org_repo.get_overview_published_nat_org_public(Language.NLD)

        ezk_row = next(r for r in results if r.name == RelationWithMinistry.economische_zaken)
        assert ezk_row.KD == 1

    def test_organisation_add(self):
        org_repo = OrganisationRepository(self.db)

        result = org_repo.add(
            schemas.OrganisationIn(
                code="test-add-org",
                org_id="test-add-org-id",
                show_page=True,
                flow=Flow.SELF_PUBLISH_TWO,
            )
        )

        assert result.code == "test-add-org"
        assert org_repo.get_by_code("test-add-org") is not None

    def test_organisation_get_by_org_id(self):
        self.create_organisation(code="test-get-by-org-id", org_id="test-org-id-a")
        org_repo = OrganisationRepository(self.db)

        result = org_repo.get_by_org_id("test-org-id-a")

        assert result is not None
        assert result.code == "test-get-by-org-id"

    def test_organisation_get_by_org_id_returns_none_when_absent(self):
        org_repo = OrganisationRepository(self.db)

        assert org_repo.get_by_org_id("test-org-id-does-not-exist") is None

    def test_organisation_get_by_id(self):
        org = self.create_organisation(code="test-get-by-id", org_id="test-get-by-id-org")
        org_repo = OrganisationRepository(self.db)

        result = org_repo.get_by_id(org.id)

        assert result is not None
        assert result.org_id == "test-get-by-id-org"

    def test_organisation_get_by_id_returns_none_when_absent(self):
        org_repo = OrganisationRepository(self.db)

        assert org_repo.get_by_id(999999999) is None

    def test_organisation_get_roo_known_org_ids(self):
        known = self.create_organisation(
            code="test-roo-known",
            org_id="test-roo-known-id",
            last_updated_dt_tooi=datetime.datetime.now(datetime.UTC),
        )
        self.create_organisation(code="test-roo-unknown", org_id="test-roo-unknown-id")
        org_repo = OrganisationRepository(self.db)

        result = org_repo.get_roo_known_org_ids()

        assert known.org_id in result
        assert "test-roo-unknown-id" not in result

    def test_organisation_update_by_code(self):
        self.create_organisation(code="test-update-by-code", org_id="test-update-by-code-old")
        org_repo = OrganisationRepository(self.db)

        org_repo.update_by_code(
            "test-update-by-code",
            schemas.OrganisationIn(
                code="test-update-by-code",
                org_id="test-update-by-code-new",
                show_page=True,
                flow=Flow.SELF_PUBLISH_TWO,
            ),
        )

        updated = org_repo.get_by_code("test-update-by-code")
        assert updated is not None
        assert updated.org_id == "test-update-by-code-new"

    def test_organisation_update_by_org_id(self):
        self.create_organisation(code="test-update-by-orgid-old", org_id="test-update-by-orgid")
        org_repo = OrganisationRepository(self.db)

        org_repo.update_by_org_id(
            "test-update-by-orgid",
            schemas.OrganisationIn(
                code="test-update-by-orgid-new",
                org_id="test-update-by-orgid",
                show_page=True,
                flow=Flow.SELF_PUBLISH_TWO,
            ),
        )

        updated = org_repo.get_by_org_id("test-update-by-orgid")
        assert updated is not None
        assert updated.code == "test-update-by-orgid-new"

    def test_organisation_get_descendant_org_ids(self):
        root = self.create_organisation(code="test-desc-root", org_id="test-desc-root-id")
        child = self.create_organisation(
            code="test-desc-child", org_id="test-desc-child-id", parent_id=root.org_id
        )
        grandchild = self.create_organisation(
            code="test-desc-grandchild",
            org_id="test-desc-grandchild-id",
            parent_id=child.org_id,
        )
        self.create_organisation(code="test-desc-unrelated", org_id="test-desc-unrelated-id")
        org_repo = OrganisationRepository(self.db)

        result = org_repo.get_descendant_org_ids(root.org_id)

        assert set(result) == {root.org_id, child.org_id, grandchild.org_id}

    def test_organisation_get_descendant_org_ids_leaf_returns_only_itself(self):
        leaf = self.create_organisation(code="test-desc-leaf", org_id="test-desc-leaf-id")
        org_repo = OrganisationRepository(self.db)

        assert org_repo.get_descendant_org_ids(leaf.org_id) == [leaf.org_id]

    def test_organisation_get_name_by_org_id(self):
        org = self.create_organisation(code="test-name-org", org_id="test-name-org-id")
        self.db.add(
            models.OrganisationDetails(
                organisation_id=org.id, language=Language.NLD, name="Testorganisatie"
            )
        )
        self.db.commit()
        org_repo = OrganisationRepository(self.db)

        assert org_repo.get_name_by_org_id(org.org_id, Language.NLD) == "Testorganisatie"

    def test_organisation_get_name_by_org_id_returns_none_when_no_details_row(self):
        org = self.create_organisation(
            code="test-name-org-no-details", org_id="test-name-no-details"
        )
        org_repo = OrganisationRepository(self.db)

        assert org_repo.get_name_by_org_id(org.org_id, Language.NLD) is None

    def test_organisation_get_name_by_org_id_returns_none_for_unknown_org(self):
        org_repo = OrganisationRepository(self.db)

        assert org_repo.get_name_by_org_id("test-name-does-not-exist", Language.NLD) is None
