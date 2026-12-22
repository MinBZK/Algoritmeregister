import json

from sqlalchemy import delete

from app import controllers, models, schemas
from app.crud.action_history import ActionHistoryRepository
from app.middleware.authorisation.schemas import Role
from app.middleware.middleware import get_db
from app.schemas.misc import OperationEnum, OrgType
from app.services.keycloak import KeycloakUser
from app.utils.logger import get_logger

"""Test action history repository"""

logger = get_logger(__name__)


class TestActionHistoryRepo:
    def setup_class(self):
        self.user_sandbox = KeycloakUser(
            username="test",
            groups=["sandbox"],
            roles=[Role.Administrator],
            id="0",
            first_name="",
            last_name="",
        )

        self.db = next(get_db())
        self.repo = ActionHistoryRepository(self.db)

        self.db.execute(delete(models.ActionHistory))
        self.db.execute(delete(models.AlgoritmeVersion))
        self.db.execute(delete(models.Algoritme))
        self.db.execute(delete(models.Organisation))
        self.db.commit()

        # Store default body
        filename = "tests/files/algorithm_5_v1_0.json"
        with open(filename) as file:
            data = json.load(file)
        self.body = schemas.AlgoritmeVersionContent(**data)

        sandbox_org = models.Organisation(code="sandbox", org_id="sandbox", type=OrgType.gemeente)
        self.db.add(sandbox_org)
        self.db.commit()
        # Post one algorithm to share among tests
        post_response = controllers.post_one("sandbox", self.body, self.db, self.user_sandbox)
        self.lars_code = post_response.lars_code
        self.algoritme_version_id = post_response.alg_version_id

        self.mock_action = [
            models.ActionHistory(
                algoritme_version_id=self.algoritme_version_id,
                operation=OperationEnum.created,
                user_id="mock_user",
            ),
            models.ActionHistory(
                algoritme_version_id=self.algoritme_version_id,
                operation=OperationEnum.new_version,
                user_id="mock_user",
            ),
        ]
        self.db.add_all(self.mock_action)
        self.db.commit()

    def teardown_class(self):
        self.db.execute(delete(models.ActionHistory))
        self.db.execute(delete(models.AlgoritmeVersion))
        self.db.execute(delete(models.Algoritme))
        self.db.execute(delete(models.Organisation))
        self.db.commit()
        self.db.close()

    def test_get_all(self):
        actions = self.repo.get_all()
        assert len(actions) == 3
        assert any(a.user_id == "mock_user" for a in actions)
        assert all(isinstance(a, schemas.ActionHistoryDB) for a in actions)

    def test_add(self):
        new_action = schemas.ActionHistoryIn(
            algoritme_version_id=self.algoritme_version_id,
            operation=OperationEnum.published,
            user_id="mock_user_2",
        )
        added_action = self.repo.add(new_action)
        assert isinstance(added_action, schemas.ActionHistoryDB)
        assert added_action.user_id == "mock_user_2"

        actions = self.repo.get_all()
        assert len(actions) == 4
        assert any(a.user_id == "mock_user_2" for a in actions)
