from sqlalchemy import asc, desc, func, select, update
from sqlalchemy.orm import Session, selectinload
from sqlalchemy.sql import Select

from app import models, schemas
from app.schemas import Language
from app.schemas.misc import SortOrder
from app.schemas.organization import OrganisationConfig

from .index import IRepository
from .organisation_sort import SORT_COLUMN_MAP


class OrganisationDetailsRepository(
    IRepository[schemas.OrganisationDetailsIn, schemas.OrganisationDetailsDB]
):
    def __init__(self, session: Session):
        self.session = session

    def __del__(self):
        self.session.commit()

    def get_all(self) -> list[schemas.OrganisationDetailsDB]:
        stmt = select(models.OrganisationDetails).options(
            selectinload(models.OrganisationDetails.organisation)
        )
        organisation_details = self.session.scalars(stmt).all()
        return [
            schemas.OrganisationDetailsDB.model_validate(org_detail)
            for org_detail in organisation_details
        ]

    def add(self, item: schemas.OrganisationDetailsIn) -> schemas.OrganisationDetailsDB:
        organization_detail = models.OrganisationDetails(**dict(item))
        self.session.add(organization_detail)
        self.session.flush()
        self.session.refresh(organization_detail, attribute_names=["organisation"])

        return schemas.OrganisationDetailsDB.model_validate(organization_detail)

    def update_by_id(
        self, id: int, item: schemas.OrganisationDetailsIn
    ) -> schemas.OrganisationDetailsDB | None:
        stmt = (
            update(models.OrganisationDetails)
            .where(models.OrganisationDetails.id == id)
            .values(**dict(item))
        )
        self.session.execute(stmt)
        self.session.flush()

        stmt_select = (
            select(models.OrganisationDetails)
            .where(models.OrganisationDetails.id == id)
            .options(selectinload(models.OrganisationDetails.organisation))
        )
        updated_object = self.session.scalars(stmt_select).first()
        if updated_object:
            return schemas.OrganisationDetailsDB.model_validate(updated_object)

    def get_shown_by_org_id_by_lang(
        self, org_id: str, lang: Language
    ) -> schemas.OrganisationDetailsDB | None:
        stmt = (
            select(models.OrganisationDetails)
            .join(
                models.Organisation,
                models.Organisation.id == models.OrganisationDetails.organisation_id,
            )
            .where(
                models.Organisation.org_id == org_id,
                models.OrganisationDetails.language == lang,
                models.Organisation.show_page,
            )
            .options(selectinload(models.OrganisationDetails.organisation))
        )
        organisation_detail = self.session.scalars(stmt).first()
        if organisation_detail:
            return schemas.OrganisationDetailsDB.model_validate(organisation_detail)

    def get_by_org_id_by_lang(
        self, org_id: int, lang: Language
    ) -> schemas.OrganisationDetailsDB | None:
        stmt = (
            select(models.OrganisationDetails)
            .where(
                models.OrganisationDetails.organisation_id == org_id,
                models.OrganisationDetails.language == lang,
            )
            .options(selectinload(models.OrganisationDetails.organisation))
        )
        organisation_detail = self.session.scalars(stmt).first()
        if organisation_detail:
            return schemas.OrganisationDetailsDB.model_validate(organisation_detail)

    def get_by_name(self, name: str) -> schemas.OrganisationDetailsDB | None:
        stmt = (
            select(models.OrganisationDetails)
            .where(models.OrganisationDetails.name == name)
            .options(selectinload(models.OrganisationDetails.organisation))
        )
        organisation_detail = self.session.scalars(stmt).first()
        if organisation_detail:
            return schemas.OrganisationDetailsDB.model_validate(organisation_detail)

    def __build_org_config_query(
        self,
        lang: Language,
        q: str | None = None,
        sort_by: str | None = None,
        order: SortOrder = SortOrder.asc,
    ) -> Select:
        search = f"%{q.lower()}%" if q is not None else "%%"
        sort_col = (
            SORT_COLUMN_MAP.get(sort_by, models.OrganisationDetails.name)
            if sort_by is not None
            else models.OrganisationDetails.name
        )
        sort_expr = asc(sort_col) if order == SortOrder.asc else desc(sort_col)
        return (
            select(
                models.Organisation.id,
                models.Organisation.code,
                models.Organisation.org_id,
                models.Organisation.roo_type,
                models.Organisation.flow,
                models.Organisation.show_page,
                models.OrganisationDetails.name,
            )
            .join(
                models.Organisation,
                models.Organisation.id == models.OrganisationDetails.organisation_id,
            )
            .where(models.OrganisationDetails.language == lang)
            .where(func.lower(models.OrganisationDetails.name).like(search))
            .order_by(sort_expr)
        )

    def get_org_configs_by_lang(
        self,
        lang: Language,
        limit: int | None = None,
        skip: int | None = None,
        q: str | None = None,
        sort_by: str | None = None,
        order: SortOrder = SortOrder.asc,
    ) -> list[OrganisationConfig]:
        stmt = self.__build_org_config_query(lang, q, sort_by=sort_by, order=order)
        org_configs = self.session.execute(stmt.limit(limit).offset(skip)).mappings().all()
        return [OrganisationConfig.model_validate(org) for org in org_configs]

    def count_org_configs_by_lang(self, lang: Language, q: str | None = None) -> int:
        stmt = select(func.count()).select_from(self.__build_org_config_query(lang, q).subquery())
        return self.session.scalar(stmt) or 0

    def count_org_configs_by_org_id_list_by_lang(
        self, org_list: list[str], lang: Language, q: str | None = None
    ) -> int:
        page_stmt = self.__build_org_config_query(lang, q).where(
            models.Organisation.org_id.in_(org_list)
        )
        stmt = select(func.count()).select_from(page_stmt.subquery())
        return self.session.scalar(stmt) or 0

    def get_org_configs_by_org_list_by_lang(
        self,
        org_list: list[str],
        lang: Language,
        limit: int | None = None,
        skip: int | None = None,
        q: str | None = None,
    ) -> list[OrganisationConfig]:
        stmt = self.__build_org_config_query(lang, q)
        org_configs = (
            self.session.execute(
                stmt.where(models.Organisation.code.in_(org_list)).limit(limit).offset(skip)
            )
            .mappings()
            .all()
        )
        return [OrganisationConfig.model_validate(org) for org in org_configs]

    def get_org_configs_by_org_id_list_by_lang(
        self,
        org_list: list[str],
        lang: Language,
        limit: int | None = None,
        skip: int | None = None,
        q: str | None = None,
        sort_by: str | None = None,
        order: SortOrder = SortOrder.asc,
    ) -> list[OrganisationConfig]:
        stmt = self.__build_org_config_query(lang, q, sort_by=sort_by, order=order)
        org_configs = (
            self.session.execute(
                stmt.where(models.Organisation.org_id.in_(org_list)).limit(limit).offset(skip)
            )
            .mappings()
            .all()
        )
        return [OrganisationConfig.model_validate(org) for org in org_configs]

    def get_org_configs_by_org_id_by_lang(
        self, org_id: str, lang: Language
    ) -> OrganisationConfig | None:
        stmt = self.__build_org_config_query(lang)
        org_config = (
            self.session.execute(stmt.where(models.Organisation.org_id == org_id))
            .mappings()
            .first()
        )
        if org_config:
            return OrganisationConfig.model_validate(org_config)
