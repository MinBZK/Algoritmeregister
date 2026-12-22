from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.crud import SelfServiceLoggingRepository
from app.schemas.action import StateChangeAction
from app.schemas.user import User

from .config._base import Flow, load_flow_configurations
from .schemas import Permission, Role


class UserConfiguration:
    """
    Provides helper methods to translate user and flow configuration
    to useful statements about permissions, rights.
    """

    def __init__(self, user: User, db: Session) -> None:
        self.user = user
        self.db = db
        all_configs = load_flow_configurations()
        self.flows = {org.org_id: all_configs[org.flow] for org in user.organisations}

    def has_permission(self, org_context: str, permission: Permission) -> bool:
        return permission in self._permissions(org_context)

    def check_state_change_permission(
        self, org_context: str, action_key: str, alg_version_id: int | None = None
    ) -> bool:
        """
        Returns true if any of the available actions match the requested state change.
        """
        permissions = self._state_change_permissions(org_context, alg_version_id)
        return any(a for a in permissions if a.key == action_key)

    def _permissions(self, org_context: str) -> list[Permission]:
        # Only permissions within the context (of the given organisation) is checked.
        context = self.flows.get(org_context, None)
        if context is None:
            return []

        permission_mapping = context["role_permission_mapping"]
        # Collects all permissions given by the roles of the user.
        permissions: list[Permission] = []
        for role in self.user.roles:
            permissions.extend(permission_mapping.get(role, []))
        return list(set(permissions))

    def _effective_roles_for_org(self, org, alg_version_id: int | None) -> list[Role]:
        """Determine which roles a non-admin user effectively acts under for `org`.

        SELF_PUBLISH_TWO assigns roles dynamically per algorithm version: whoever
        requested the release (has a self-service-logging row) acts as the
        requester (ROLE_1); everyone else in that flow acts as the approver
        (ROLE_2). Every other flow just uses the user's own roles.
        """
        if org.flow is not Flow.SELF_PUBLISH_TWO:
            return list(set(self.user.roles))

        if not alg_version_id:
            raise HTTPException(400, "ALG_VERSION_ID_MISSING FOR SELF_PUBLISH_TWO FLOW")
        self_service_logging_repo = SelfServiceLoggingRepository(self.db)
        row = self_service_logging_repo.get_by_algorithm_version_id_and_user(
            alg_version_id, self.user.username
        )
        return [Role.ROLE_1] if row else [Role.ROLE_2]

    def _state_change_permissions(
        self, org_context: str, alg_version_id: int | None = None
    ) -> list[StateChangeAction]:
        """
        Collects all allowed state change actions strictly per organisation context.
        """
        context = self.flows.get(org_context, None)
        if context is None:
            return []
        state_change_mapping = context["role_state_change_actions_mapping"]

        if Role.Administrator in self.user.roles:
            # Give all permissions to admin. The comprehension unfolds list of lists.
            all_permissions = [x for xs in state_change_mapping.values() for x in xs]
        else:
            # Find the organisation in the user's organisations object corresponding to the context.
            org = next((o for o in self.user.organisations if o.org_id == org_context), None)
            if not org:
                return []
            effective_roles = self._effective_roles_for_org(org, alg_version_id)
            # Give only the permissions you have the role for.
            all_permissions = []
            for role in effective_roles:
                all_permissions.extend(state_change_mapping.get(role, []))
        ordered_actions = [
            a for a in context["state_change_actions"].values() if a in all_permissions
        ]
        return [StateChangeAction(**a.model_dump()) for a in ordered_actions]
