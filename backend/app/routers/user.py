from typing import Annotated

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.controllers import user as user_controller
from app.middleware.authorisation.authoriser import Authoriser, AuthType
from app.middleware.authorisation.schemas import Role
from app.middleware.keycloak_authenticator import get_current_user
from app.middleware.middleware import get_db
from app.schemas import GetUsersResponse
from app.schemas.user import User
from app.services.keycloak.schemas import (
    KeycloakUser,
    KeycloakUserNew,
    KeycloakUserUpdate,
)

router = APIRouter(tags=["User"])


@router.get(
    "/user",
    dependencies=[Depends(Authoriser(AuthType.RoleOnly, role=Role.ICTU))],
)
def get_all_users(
    db: Annotated[Session, Depends(get_db)],
    limit: Annotated[int, Query(ge=1, le=50)] = 10,
    skip: Annotated[int, Query(ge=0)] = 0,
    q: Annotated[str | None, Query(max_length=50)] = None,
    role: str | None = None,
    org: str | None = None,
) -> GetUsersResponse:
    return user_controller.get_all_users(db, limit, skip, q, role, org)


@router.post(
    "/user",
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(Authoriser(AuthType.RoleOnly, role=Role.ICTU))],
)
def create_user(
    db: Annotated[Session, Depends(get_db)],
    user: Annotated[KeycloakUser, Depends(get_current_user)],
    body: KeycloakUserNew,
) -> User:
    return user_controller.create_user(db, body, granted_by=user)


@router.get(
    "/user/me",
    dependencies=[Depends(Authoriser(AuthType.BaseOnly))],
)
def get_me(
    db: Annotated[Session, Depends(get_db)],
    user: Annotated[KeycloakUser, Depends(get_current_user)],
) -> User:
    return user_controller.get_user(db, user.id)


@router.get(
    "/user/{user_id}",
    dependencies=[Depends(Authoriser(AuthType.RoleOnly, role=Role.ICTU))],
)
def get_user(
    db: Annotated[Session, Depends(get_db)],
    user_id: str,
) -> User:
    return user_controller.get_user(db, user_id)


@router.put(
    "/user/{user_id}",
    dependencies=[Depends(Authoriser(AuthType.RoleOnly, role=Role.Administrator))],
)
def update_user(
    db: Annotated[Session, Depends(get_db)],
    user_id: str,
    body: KeycloakUserUpdate,
) -> User:
    return user_controller.update_user(db, user_id, body)


@router.delete(
    "/user/{user_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[Depends(Authoriser(AuthType.RoleOnly, role=Role.Administrator))],
)
def delete_user(
    user_id: str,
) -> None:
    return user_controller.delete_user(user_id)
