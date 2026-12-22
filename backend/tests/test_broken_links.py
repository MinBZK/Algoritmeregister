from datetime import datetime, timedelta

import pytest
from sqlalchemy import delete

from app import schemas
from app.crud.broken_links import BrokenLinksRepository
from app.domain.enums import BrokenLinkSource
from app.middleware.middleware import get_db
from app.models.dashboard_models.broken_links import BrokenLinks
from app.schemas.misc import Language
from app.utils.logger import get_logger

"""Test broken links repository"""

logger = get_logger(__name__)


@pytest.mark.integration
class TestBrokenLinkRepo:
    def setup_class(self):
        self.db = next(get_db())
        self.repo = BrokenLinksRepository(self.db)
        self.db.execute(delete(BrokenLinks))
        self.db.commit()

    def teardown_class(self):
        self.db.execute(delete(BrokenLinks))
        self.db.commit()

    def test_add(self):
        self.broken_link_record = schemas.BrokenLink(
            id=0,
            name="Test broken link",
            lars="0",
            language=Language.NLD,
            create_dt=datetime.now() - timedelta(days=100),
            organisation="Gemeente Rotterdam",
            batch=1,
            broken_links=[("www.crow.nl", None)],
        )
        broken_link = self.repo.add(self.broken_link_record)
        self.db.commit()
        assert broken_link.name == "Test broken link"
        assert isinstance(broken_link, schemas.BrokenLink)

    def test_get_all(self):
        broken_links_records = self.repo.get_all()
        assert len(broken_links_records) == 1
        assert any(record.organisation == "Gemeente Rotterdam" for record in broken_links_records)
        assert all(isinstance(record, schemas.BrokenLink) for record in broken_links_records)

    def test_get_newest_batch_by_lang(self):
        self.broken_link_record = schemas.BrokenLink(
            id=1,
            name="Test broken link",
            lars="0",
            language=Language.NLD,
            create_dt=datetime.now(),
            organisation="Gemeente Rotterdam",
            batch=50,
            broken_links=[("www.crow.nl", None)],
        )
        self.repo.add(self.broken_link_record)
        self.db.commit()

        newest_batch_links = self.repo.get_newest_batch_by_lang(Language.NLD)
        assert all(isinstance(record, schemas.BrokenLink) for record in newest_batch_links)
        assert len(newest_batch_links) == 1
        assert any(record.batch == 50 for record in newest_batch_links)

    def test_get_newest_batch_two_weeks_by_lang(self):
        self.broken_link_record = schemas.BrokenLink(
            id=2,
            name="Test broken link",
            lars="0",
            language=Language.NLD,
            create_dt=datetime.now() - timedelta(days=13),
            organisation="Gemeente Rotterdam",
            batch=50,
            broken_links=[("www.crow.nl", None)],
        )
        self.repo.add(self.broken_link_record)
        self.db.commit()
        broken_link_counts = self.repo.get_newest_batch_two_weeks_by_lang(Language.NLD)
        assert all(isinstance(record, schemas.BrokenLinkCount) for record in broken_link_counts)
        assert len(broken_link_counts) == 2

    def test_get_newest_batch_by_lang_filters_on_source(self):
        self.repo.add(
            schemas.BrokenLink(
                id=3,
                name="Datakwaliteit",
                language=Language.NLD,
                create_dt=datetime.now(),
                batch=51,
                broken_links=[("https://example.org/weg", 404)],
                source=BrokenLinkSource.algoritmekader,
                ak_path="/voldoen-aan-wetten-en-regels/maatregelen/3-dat-01-datakwaliteit",
            )
        )
        self.db.commit()

        register_links = self.repo.get_newest_batch_by_lang(Language.NLD)
        ak_links = self.repo.get_newest_batch_by_lang(Language.NLD, BrokenLinkSource.algoritmekader)

        assert {record.batch for record in register_links} == {50}
        assert all(record.source == BrokenLinkSource.algoritmeregister for record in register_links)
        assert len(ak_links) == 1
        assert ak_links[0].lars is None
        assert (
            ak_links[0].ak_path
            == "/voldoen-aan-wetten-en-regels/maatregelen/3-dat-01-datakwaliteit"
        )
