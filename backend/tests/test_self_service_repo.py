from unittest.mock import Mock, patch

from sqlalchemy import delete

from app import models, schemas
from app.crud.self_service_logging import SelfServiceLoggingRepository
from app.middleware.authorisation.schemas import State
from app.middleware.middleware import get_db

"""Test self service repository"""


class TestSelfServiceRepo:
    def setup_class(self):
        self.db = next(get_db())
        self.db.execute(delete(models.SelfServiceLogging))
        self.db.commit()
        self.repo = SelfServiceLoggingRepository(self.db)

    def teardown_class(self):
        self.db.execute(delete(models.SelfServiceLogging))
        self.db.commit()
        self.db.close()

    def test_add(self):
        logging = schemas.SelfServiceLoggingIn(user_id="user", algoritme_version_id=1)
        added_entry = self.repo.add(logging)
        assert added_entry.user_id == logging.user_id
        assert added_entry.algoritme_version_id == logging.algoritme_version_id
        assert isinstance(added_entry, schemas.SelfServiceLoggingDB)

    def test_get_all(self):
        all_entries = self.repo.get_all()
        assert isinstance(all_entries, list)
        assert len(all_entries) >= 1
        assert any(isinstance(entry, schemas.SelfServiceLoggingDB) for entry in all_entries)

    def test_get_by_user_id(self):
        user_id = "user"
        entry = self.repo.get_by_user_id(user_id)
        assert entry is not None
        assert entry.user_id == user_id
        assert isinstance(entry, schemas.SelfServiceLoggingDB)

    def test_get_by_algorithm_version_id(self):
        algorithm_version_id = 1
        entry = self.repo.get_by_algorithm_version_id(str(algorithm_version_id))
        assert entry is not None
        assert entry.algoritme_version_id == algorithm_version_id
        assert isinstance(entry, schemas.SelfServiceLoggingDB)

    def test_get_by_algorithm_version_id_and_user(self):
        algorithm_version_id = 1
        user_id = "user"
        entry = self.repo.get_by_algorithm_version_id_and_user(algorithm_version_id, user_id)
        assert entry is not None
        assert entry.algoritme_version_id == algorithm_version_id
        assert entry.user_id == user_id
        assert isinstance(entry, schemas.SelfServiceLoggingDB)

    def test_clean_up_by_algorithm_version_id(self):
        mock_session = Mock()
        repo = SelfServiceLoggingRepository(mock_session)
        repo.clean_up_by_algorithm_version_id(1)
        assert mock_session.execute.called
        assert mock_session.commit.called

    def test_add_latest_algo_version_entry_by_org(self):
        mock_session = Mock()
        self_service_repo = SelfServiceLoggingRepository(mock_session)

        # Mock incomplete algoritme_version return value
        mock_alg_repo = Mock()
        algoritme_version_mock = [Mock(id=10, state=State.STATE_1)]
        mock_alg_repo.get_latest_by_org_by_lang.return_value = algoritme_version_mock

        # Mock there are no existing entries
        mock_session.scalars.return_value.all.return_value = []

        # Mock there is a action history entry
        mock_action_history_row = Mock(
            user_id="user_123", algoritme_version_id=10, operation="created"
        )
        mock_session.scalar.return_value = mock_action_history_row

        with patch(
            "app.crud.self_service_logging.AlgoritmeVersionRepository",
            return_value=mock_alg_repo,
        ):
            self_service_repo.add_latest_algo_version_entry_by_org("org_1")

        # Check results of add
        added_obj = mock_session.add.call_args[0][0]
        assert added_obj.user_id == "user_123"
        assert added_obj.algoritme_version_id == 10

        assert mock_session.add.called
        assert mock_session.commit.called
