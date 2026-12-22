"""JWT decode/retry logic and the public-key cache in
`app/middleware/keycloak_authenticator.py` were entirely untested (31%).
`jwt.decode` and `KeycloakOpenID` are monkeypatched so no real Keycloak
server or key material is needed -- this is a unit test of the retry state
machine (stale-key-then-retry-once on DecodeError, sleep-then-retry on
ImmatureSignatureError, 401 on ExpiredSignatureError), not of JWT itself.
"""

import time

import jwt as jwt_module
import pytest
from fastapi import HTTPException
from jwt.exceptions import DecodeError, ExpiredSignatureError, ImmatureSignatureError

from app.middleware import keycloak_authenticator as ka


@pytest.fixture(autouse=True)
def _clear_public_key_cache():
    # Module-level `cache = {}` is shared mutable state across every test.
    ka.cache.clear()
    yield
    ka.cache.clear()


class _FakeKeycloakOpenID:
    """Stands in for the real KeycloakOpenID -- `_decode_token` constructs a
    fresh instance itself on every call, so the class is patched rather than
    an instance passed in."""

    calls = 0

    def __init__(self, **kwargs):
        pass  # constructor args (server_url, client_id, ...) are irrelevant to this fake

    def public_key(self):
        _FakeKeycloakOpenID.calls += 1
        return "fake-key"


@pytest.fixture(autouse=True)
def _stub_keycloak_openid(monkeypatch):
    _FakeKeycloakOpenID.calls = 0
    monkeypatch.setattr(ka, "KeycloakOpenID", _FakeKeycloakOpenID)


class TestGetPublicKey:
    def test_fetches_and_caches_on_first_call(self):
        key = ka._get_public_key(_FakeKeycloakOpenID())  # ty:ignore[invalid-argument-type]

        assert key == "fake-key"
        assert _FakeKeycloakOpenID.calls == 1
        assert "keycloak_public_key" in ka.cache

    def test_reuses_the_cached_key_without_refetching(self):
        ka.cache["keycloak_public_key"] = "already-cached"
        ka.cache["keycloak_public_key_updated"] = time.time()

        key = ka._get_public_key(_FakeKeycloakOpenID())  # ty:ignore[invalid-argument-type]

        assert key == "already-cached"
        assert _FakeKeycloakOpenID.calls == 0


class TestUpdatePublicKey:
    def test_does_nothing_when_the_last_update_was_recent(self):
        ka.cache["keycloak_public_key"] = "old"
        ka.cache["keycloak_public_key_updated"] = time.time()

        updated = ka._update_public_key(
            _FakeKeycloakOpenID(),  # ty:ignore[invalid-argument-type]
            update_interval=30,
        )

        assert updated is False
        assert ka.cache["keycloak_public_key"] == "old"

    def test_refetches_when_the_last_update_is_older_than_the_interval(self):
        ka.cache["keycloak_public_key"] = "old"
        ka.cache["keycloak_public_key_updated"] = time.time() - 60

        updated = ka._update_public_key(
            _FakeKeycloakOpenID(),  # ty:ignore[invalid-argument-type]
            update_interval=30,
        )

        assert updated is True
        assert ka.cache["keycloak_public_key"] == "fake-key"


class TestDecodeToken:
    def test_returns_the_decoded_payload_on_success(self, monkeypatch):
        monkeypatch.setattr(
            jwt_module, "decode", lambda *a, **k: {"preferred_username": "jan", "azp": ka.CLIENT}
        )

        assert ka._decode_token("a-token") == {"preferred_username": "jan", "azp": ka.CLIENT}

    def test_expired_signature_raises_401(self, monkeypatch):
        def raise_expired(*a, **k):
            raise ExpiredSignatureError()

        monkeypatch.setattr(jwt_module, "decode", raise_expired)

        with pytest.raises(HTTPException) as ei:
            ka._decode_token("a-token")

        assert ei.value.status_code == 401

    def test_decode_error_retries_once_after_refreshing_a_stale_key(self, monkeypatch):
        # _get_public_key would otherwise populate the cache with a
        # brand-new timestamp on its first call inside this same
        # _decode_token invocation, which would make _update_public_key's
        # "not stale" guard block the retry -- pre-seed an already-cached,
        # stale-by-the-30s-default key so the guard actually allows it.
        ka.cache["keycloak_public_key"] = "stale-key"
        ka.cache["keycloak_public_key_updated"] = time.time() - 60
        calls = {"n": 0}

        def decode(*a, **k):
            calls["n"] += 1
            if calls["n"] == 1:
                raise DecodeError()
            return {"preferred_username": "jan", "azp": ka.CLIENT}

        monkeypatch.setattr(jwt_module, "decode", decode)

        result = ka._decode_token("a-token")

        assert result == {"preferred_username": "jan", "azp": ka.CLIENT}
        assert calls["n"] == 2

    def test_decode_error_does_not_retry_when_the_key_was_recently_updated(self, monkeypatch):
        # A fresh key was already fetched moments ago -- _update_public_key
        # refuses to refetch again, so the retry branch is skipped and this
        # raises straight away instead of looping.
        ka.cache["keycloak_public_key"] = "fake-key"
        ka.cache["keycloak_public_key_updated"] = time.time()

        def raise_decode_error(*a, **k):
            raise DecodeError()

        monkeypatch.setattr(jwt_module, "decode", raise_decode_error)

        with pytest.raises(HTTPException) as ei:
            ka._decode_token("a-token")

        assert ei.value.status_code == 401

    def test_immature_signature_sleeps_then_retries(self, monkeypatch):
        calls = {"n": 0}

        def decode(*a, **k):
            calls["n"] += 1
            if calls["n"] == 1:
                raise ImmatureSignatureError()
            return {"preferred_username": "jan", "azp": ka.CLIENT}

        monkeypatch.setattr(jwt_module, "decode", decode)
        monkeypatch.setattr(ka.time, "sleep", lambda seconds: None)

        result = ka._decode_token("a-token")

        assert result == {"preferred_username": "jan", "azp": ka.CLIENT}
        assert calls["n"] == 2

    def test_immature_signature_gives_up_after_a_bounded_number_of_retries(self, monkeypatch):
        """a far-future nbf/iat used to recurse forever, 0.5 s per step."""
        calls = {"n": 0}

        def decode(*a, **k):
            calls["n"] += 1
            raise ImmatureSignatureError()

        monkeypatch.setattr(jwt_module, "decode", decode)
        monkeypatch.setattr(ka.time, "sleep", lambda seconds: None)

        with pytest.raises(HTTPException) as ei:
            ka._decode_token("a-token")

        assert ei.value.status_code == 401
        assert calls["n"] == ka.IMMATURE_TOKEN_RETRIES + 1

    @pytest.mark.critical
    @pytest.mark.parametrize(
        "payload",
        [
            {"preferred_username": "jan", "azp": "service-client"},
            {"preferred_username": "jan"},
        ],
        ids=["other-client", "no-azp"],
    )
    def test_rejects_a_validly_signed_token_issued_to_another_client(self, monkeypatch, payload):
        """every client in the realm signs with the same key."""
        monkeypatch.setattr(jwt_module, "decode", lambda *a, **k: payload)

        with pytest.raises(HTTPException) as ei:
            ka._decode_token("a-token")

        assert ei.value.status_code == 401


class TestGetCurrentUser:
    def test_raises_401_when_auth_is_enabled_and_no_token_is_given(self, monkeypatch):
        monkeypatch.setattr(ka.settings, "enable_auth", True)

        with pytest.raises(HTTPException) as ei:
            ka.get_current_user(token=None)

        assert ei.value.status_code == 401
        assert ei.value.detail == "TOKEN_NOT_FOUND"

    def test_decodes_and_validates_a_real_token(self, monkeypatch):
        monkeypatch.setattr(ka.settings, "enable_auth", True)
        monkeypatch.setattr(
            ka,
            "_decode_token",
            lambda token: {
                "preferred_username": "jan",
                "sub": "u1",
                "roles": [],
                "groups": [],
            },
        )

        user = ka.get_current_user(token="a-token")

        assert user.username == "jan"
        assert user.id == "u1"


class TestMalformedTokensFailClosed:
    """An `alg: none` or HS256 token raises InvalidAlgorithmError
    (not DecodeError), which used to propagate as a 500. It must now fail
    closed as a 401. jwt.decode runs for real here -- only the public key is
    stubbed (autouse fixtures above) -- so the algorithm check is the real one."""

    def test_an_hs256_token_is_401(self):
        token = jwt_module.encode({"sub": "x"}, "secret", algorithm="HS256")
        with pytest.raises(ka.UserUnauthorizedException):
            ka._decode_token(token)

    def test_an_alg_none_token_is_401(self):
        import base64
        import json as _json

        def _b64(data: dict) -> str:
            return base64.urlsafe_b64encode(_json.dumps(data).encode()).rstrip(b"=").decode()

        unsigned = f"{_b64({'alg': 'none', 'typ': 'JWT'})}.{_b64({'sub': 'x'})}."
        with pytest.raises(ka.UserUnauthorizedException):
            ka._decode_token(unsigned)
