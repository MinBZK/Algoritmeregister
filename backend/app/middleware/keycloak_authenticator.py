import time
from typing import Annotated

import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2AuthorizationCodeBearer
from jwt.exceptions import ExpiredSignatureError
from keycloak import KeycloakOpenID

from app.core.settings import Keycloak
from app.middleware.authorisation.schemas import Role
from app.services.keycloak import KeycloakUser
from app.services.keycloak.data_validator import KeycloakValidator
from app.utils.logger import get_logger

logger = get_logger(__name__)

settings = Keycloak()
URI = settings.keycloak_uri
CLIENT = settings.keycloak_client
REALM = settings.keycloak_realm

oauth2_scheme = OAuth2AuthorizationCodeBearer(
    authorizationUrl=f"{URI}/realms/{REALM}/protocol/openid-connect/auth",
    tokenUrl=f"{URI}/realms/{REALM}/protocol/openid-connect/token",
    auto_error=False,
)

cache = {}

CACHE_KEY_PUBLIC_KEY = "keycloak_public_key"
CACHE_KEY_PUBLIC_KEY_UPDATED = "keycloak_public_key_updated"

logger.debug("%s/realms/%s/protocol/openid-connect/auth", URI, REALM)


class UserUnauthorizedException(HTTPException):
    def __init__(self):
        super().__init__(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Inloggegevens konden niet succesvol worden gevalideerd.",
            headers={"WWW-Authenticate": "Bearer"},
        )


def _update_public_key(keycloak_openid: KeycloakOpenID, update_interval=30):
    """
    Update cache by fetching a new public key
    Returns false if last update is less than <update_interval> seconds ago to prevent overusage and infinite loops
    """
    if time.time() - cache[CACHE_KEY_PUBLIC_KEY_UPDATED] > update_interval:
        cache[CACHE_KEY_PUBLIC_KEY] = keycloak_openid.public_key()
        cache[CACHE_KEY_PUBLIC_KEY_UPDATED] = time.time()
        return True
    return False


def _get_public_key(keycloak_openid: KeycloakOpenID):
    if CACHE_KEY_PUBLIC_KEY not in cache:
        logger.debug("fetching public key")
        cache[CACHE_KEY_PUBLIC_KEY] = keycloak_openid.public_key()
        cache[CACHE_KEY_PUBLIC_KEY_UPDATED] = time.time()
    return cache[CACHE_KEY_PUBLIC_KEY]


# A token whose iat/nbf is slightly ahead of our clock (clock skew with Keycloak)
# is retried every 0.5 s, at most this many times.
IMMATURE_TOKEN_RETRIES = 4


def _decode_token(token: str, immature_retries: int = IMMATURE_TOKEN_RETRIES):
    """
    Fetch the public key from Keycloak and decode the token from the frontend.
    Note: Data in the token is NOT encrypted. the public key is only to validate.
    """
    logger.debug("authorizing")
    # public access type
    keycloak_openid = KeycloakOpenID(
        server_url=settings.keycloak_api_uri,
        client_id=CLIENT,
        realm_name=REALM,
    )

    public_key = _get_public_key(keycloak_openid)
    KEYCLOAK_PUBLIC_KEY = "-----BEGIN PUBLIC KEY-----\n" + public_key + "\n-----END PUBLIC KEY-----"
    try:
        decoded = jwt.decode(
            token,
            key=KEYCLOAK_PUBLIC_KEY,
            options={"verify_signature": True, "verify_aud": False, "verify_exp": True},
            algorithms=["RS256"],
        )
    except ExpiredSignatureError:
        logger.debug("session expired")
        raise UserUnauthorizedException()

    except jwt.exceptions.DecodeError:
        if _update_public_key(keycloak_openid):
            logger.debug("Could not decode token. Updating public key and retry once")
            return _decode_token(token, immature_retries)
        logger.debug("Could not decode token")
        raise UserUnauthorizedException()

    except jwt.exceptions.ImmatureSignatureError:
        if immature_retries <= 0:
            logger.debug("token still not valid after retrying")
            raise UserUnauthorizedException()
        logger.debug("token not yet valid, retrying")
        time.sleep(0.5)
        return _decode_token(token, immature_retries - 1)

    # Any other malformed token -- notably `alg: none` or an HS256 token, which
    # raise InvalidAlgorithmError, not DecodeError -- fails closed as a 401
    # instead of an unhandled 500. InvalidTokenError is the base of every PyJWT
    # error, so this stays last, after the specific handlers above.
    except jwt.exceptions.InvalidTokenError:
        logger.debug("token rejected")
        raise UserUnauthorizedException()

    # Every client in the realm signs with the same key, so the signature alone
    # does not say the token was meant for this API. Only accept tokens issued
    # to our own client.
    if decoded.get("azp") != CLIENT:
        logger.warning("token rejected: issued to client %r", decoded.get("azp"))
        raise UserUnauthorizedException()
    logger.debug("session for %s still active", decoded["preferred_username"])
    return decoded


def get_current_user(
    token: Annotated[str | None, Depends(oauth2_scheme)],
) -> KeycloakUser:
    if not settings.enable_auth:
        return KeycloakUser(
            username="local admin",
            roles=[Role.Administrator, Role.AllGroups],
            groups=[],
            id="00000000-0000-0000-0000-000000000000",
            first_name="",
            last_name="",
        )
    elif token is None:
        raise HTTPException(401, "TOKEN_NOT_FOUND")

    user = _decode_token(token)
    user_schema = KeycloakValidator().user_from_token(user)
    logger.debug("received token for %s", user_schema.username)
    return user_schema
