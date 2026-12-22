"""`update_state_by_lars` (Cognitive Complexity 18, SonarQube `python:S3776`) is only
exercised end-to-end by `test_organisation_repo.py::test_organisation_gen_published_nl_algos`
(a real DB "release then publish" flow), which never reaches the retract path, the
"unimplemented action" 500, or the self-service-logging cleanup. Refactored the
action.key -> operation mapping into `_ACTION_KEY_TO_OPERATION` and extracted
`_expire_other_language_versions`/`_trigger_publish_retract_side_effects`.
Repositories are monkeypatched here (patches target this module's own imported names).
"""

from types import SimpleNamespace

import pytest
from fastapi import BackgroundTasks, HTTPException

from app.controllers import action
from app.middleware.authorisation.schemas import State
from app.schemas.action import StateChangeAction
from app.services.keycloak.schemas import KeycloakUser


def _user() -> KeycloakUser:
    return KeycloakUser(groups=[], roles=[], first_name="", last_name="", username="tester", id="1")


def _latest_nld(*, state: State, id: int = 1) -> SimpleNamespace:
    return SimpleNamespace(id=id, state=state)


def _patch_state_change_action(monkeypatch, sca: StateChangeAction):
    monkeypatch.setattr(action, "get_state_change_action", lambda db, as_org, action_key: sca)


class TestUpdateStateByLars:
    def test_raises_500_for_an_action_key_with_no_known_operation(self, monkeypatch):
        _patch_state_change_action(
            monkeypatch,
            StateChangeAction(
                label="x", key="unknown_key", origin_state=State.STATE_1, target_state=State.STATE_1
            ),
        )
        monkeypatch.setattr(
            action.AlgoritmeVersionRepository,
            "get_latest_by_lars_by_lang",
            lambda self, lars, lang: _latest_nld(state=State.STATE_1),
        )
        monkeypatch.setattr(
            action.AlgoritmeVersionRepository, "update_state_by_id", lambda self, id, state: None
        )

        with pytest.raises(HTTPException) as exc_info:
            action.update_state_by_lars(
                SimpleNamespace(commit=lambda: None),  # ty:ignore[invalid-argument-type]
                _user(),
                "00000001",
                "test-org-id",
                "unknown_key",
                BackgroundTasks(),
            )
        assert exc_info.value.status_code == 500

    def test_raises_404_when_the_lars_has_no_nld_version(self, monkeypatch):
        _patch_state_change_action(
            monkeypatch,
            StateChangeAction(
                label="x", key="publish", origin_state=State.STATE_1, target_state=State.PUBLISHED
            ),
        )
        monkeypatch.setattr(
            action.AlgoritmeVersionRepository,
            "get_latest_by_lars_by_lang",
            lambda self, lars, lang: None,
        )

        with pytest.raises(HTTPException) as exc_info:
            action.update_state_by_lars(
                SimpleNamespace(commit=lambda: None),  # ty:ignore[invalid-argument-type]
                _user(),
                "00000001",
                "test-org-id",
                "publish",
                BackgroundTasks(),
            )
        assert exc_info.value.status_code == 404

    def test_raises_400_when_the_current_state_does_not_match_the_origin_state(self, monkeypatch):
        _patch_state_change_action(
            monkeypatch,
            StateChangeAction(
                label="x", key="publish", origin_state=State.STATE_2, target_state=State.PUBLISHED
            ),
        )
        monkeypatch.setattr(
            action.AlgoritmeVersionRepository,
            "get_latest_by_lars_by_lang",
            lambda self, lars, lang: _latest_nld(state=State.STATE_1),
        )

        with pytest.raises(HTTPException) as exc_info:
            action.update_state_by_lars(
                SimpleNamespace(commit=lambda: None),  # ty:ignore[invalid-argument-type]
                _user(),
                "00000001",
                "test-org-id",
                "publish",
                BackgroundTasks(),
            )
        assert exc_info.value.status_code == 400

    def test_retract_expires_other_language_versions_and_recalculates_hierarchy_stats(
        self, monkeypatch
    ):
        _patch_state_change_action(
            monkeypatch,
            StateChangeAction(
                label="x", key="retract", origin_state=State.PUBLISHED, target_state=State.STATE_1
            ),
        )
        monkeypatch.setattr(
            action.AlgoritmeVersionRepository,
            "get_latest_by_lars_by_lang",
            lambda self, lars, lang: _latest_nld(state=State.PUBLISHED, id=1),
        )
        other_lang_algo = _latest_nld(state=State.PUBLISHED, id=2)
        monkeypatch.setattr(
            action.AlgoritmeVersionRepository,
            "get_published_by_lars",
            lambda self, lars: [other_lang_algo],
        )
        expired_ids = []
        monkeypatch.setattr(
            action.AlgoritmeVersionRepository,
            "update_state_by_id",
            lambda self, id, state: expired_ids.append((id, state)),
        )
        history_entries = []
        monkeypatch.setattr(
            action.ActionHistoryRepository,
            "add",
            lambda self, entry: history_entries.append(entry),
        )
        monkeypatch.setattr(
            action.SelfServiceLoggingRepository,
            "clean_up_by_algorithm_version_id",
            lambda self, id: pytest.fail("should not run: target_state is not PUBLISHED"),
        )
        recalculated = []
        monkeypatch.setattr(
            action.OrganisationRepository,
            "recalculate_hierarchy_stats",
            lambda self: recalculated.append(True),
        )

        db = SimpleNamespace(commit=lambda: None)
        action.update_state_by_lars(
            db,  # ty:ignore[invalid-argument-type]
            _user(),
            "00000001",
            "test-org-id",
            "retract",
            BackgroundTasks(),
        )

        # The other-language version (id=2) is expired and logged as retracted;
        # the NLD version itself (id=1) is updated to the action's target_state.
        assert (2, State.EXPIRED) in expired_ids
        assert (1, State.STATE_1) in expired_ids
        assert recalculated == [True]
        assert len(history_entries) == 2

    def test_publish_cleans_up_self_service_logging_of_the_published_version(self, monkeypatch):
        _patch_state_change_action(
            monkeypatch,
            StateChangeAction(
                label="x", key="publish", origin_state=State.STATE_2, target_state=State.PUBLISHED
            ),
        )
        monkeypatch.setattr(
            action.AlgoritmeVersionRepository,
            "get_latest_by_lars_by_lang",
            lambda self, lars, lang: _latest_nld(state=State.STATE_2, id=11),
        )
        monkeypatch.setattr(
            action.AlgoritmeVersionRepository,
            "get_published_by_lars",
            lambda self, lars: [],
        )
        monkeypatch.setattr(
            action.AlgoritmeVersionRepository, "update_state_by_id", lambda self, id, state: None
        )
        monkeypatch.setattr(action.ActionHistoryRepository, "add", lambda self, entry: None)
        monkeypatch.setattr(
            action.OrganisationRepository, "recalculate_hierarchy_stats", lambda self: None
        )

        cleaned_up = []
        monkeypatch.setattr(
            action.SelfServiceLoggingRepository,
            "clean_up_by_algorithm_version_id",
            lambda self, id: cleaned_up.append(id),
        )

        action.update_state_by_lars(
            SimpleNamespace(commit=lambda: None),  # ty:ignore[invalid-argument-type]
            _user(),
            "00000001",
            "test-org-id",
            "publish",
            BackgroundTasks(),
        )

        # keyed on the version the request publishes (the path LARS's
        # latest NLD version), never on a client-supplied id.
        assert cleaned_up == [11]

    def test_retract_is_refused_when_the_latest_version_is_not_published(self, monkeypatch):
        # Retract (origin PUBLISHED) used to skip the state check, so it
        # could rewrite a released (STATE_2) version and cancel a pending review.
        _patch_state_change_action(
            monkeypatch,
            StateChangeAction(
                label="x", key="retract", origin_state=State.PUBLISHED, target_state=State.STATE_1
            ),
        )
        monkeypatch.setattr(
            action.AlgoritmeVersionRepository,
            "get_latest_by_lars_by_lang",
            lambda self, lars, lang: _latest_nld(state=State.STATE_2),
        )

        with pytest.raises(HTTPException) as exc_info:
            action.update_state_by_lars(
                SimpleNamespace(commit=lambda: None),  # ty:ignore[invalid-argument-type]
                _user(),
                "00000001",
                "test-org-id",
                "retract",
                BackgroundTasks(),
            )
        assert exc_info.value.status_code == 400
