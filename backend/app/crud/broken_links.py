from datetime import datetime, time, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app import schemas
from app.domain.enums import BrokenLinkSource
from app.models.dashboard_models.broken_links import BrokenLinks
from app.schemas.broken_links import BrokenLink, BrokenLinkCount
from app.schemas.misc import Language

from .index import IRepository


class BrokenLinksRepository(IRepository[schemas.BrokenLink, schemas.BrokenLink]):
    def __init__(self, session: Session):
        self.session = session

    def __del__(self):
        self.session.commit()

    def get_all(self) -> list[schemas.BrokenLink]:
        broken_links = self.session.scalars(select(BrokenLinks)).all()
        return [schemas.BrokenLink.model_validate(record) for record in broken_links]

    def add(self, broken_link: schemas.BrokenLink) -> schemas.BrokenLink:  # ty:ignore[invalid-method-override]
        brokenlinks_model = BrokenLinks(**broken_link.model_dump())
        self.session.add(brokenlinks_model)
        self.session.flush()
        return schemas.BrokenLink.model_validate(brokenlinks_model)

    def get_newest_batch_by_lang(
        self, lang: Language, source: BrokenLinkSource = BrokenLinkSource.algoritmeregister
    ) -> list[schemas.BrokenLink]:
        max_batch_stmt = select(func.max(BrokenLinks.batch)).where(
            BrokenLinks.language == lang, BrokenLinks.source == source
        )
        max_batch = self.session.scalar(max_batch_stmt)
        broken_links_stmt = (
            select(BrokenLinks)
            .where(
                BrokenLinks.language == lang,
                BrokenLinks.source == source,
                BrokenLinks.batch == max_batch,
            )
            .order_by(BrokenLinks.create_dt.desc())
        )
        broken_links = self.session.scalars(broken_links_stmt).all()
        return [BrokenLink.model_validate(link) for link in broken_links]

    def get_newest_batch_two_weeks_by_lang(
        self, lang: Language, source: BrokenLinkSource = BrokenLinkSource.algoritmeregister
    ) -> list[schemas.BrokenLinkCount]:
        fourteen_days_ago = datetime.now() - timedelta(days=14)

        stmt = (
            select(
                func.count(BrokenLinks.id).label("count"),
                func.date(BrokenLinks.create_dt),
            )
            .where(
                BrokenLinks.language == lang,
                BrokenLinks.source == source,
                BrokenLinks.create_dt >= fourteen_days_ago,
            )
            .group_by(BrokenLinks.create_dt)
        )
        broken_links_count = self.session.execute(stmt).all()
        return [
            BrokenLinkCount(count=count, create_dt=datetime.combine(create_dt, time.min))
            for count, create_dt in broken_links_count
        ]
