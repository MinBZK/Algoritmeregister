from app.core.settings import Keycloak
from app.services.keycloak.repository import ConnectionSettings

env_settings = Keycloak()
kc_settings: ConnectionSettings = {
    "realm_name": env_settings.keycloak_realm,
    "server_url": env_settings.keycloak_api_uri,
    "client_id": env_settings.keycloak_api_client,
    "client_secret_key": env_settings.keycloak_api_secret.get_secret_value(),
}
