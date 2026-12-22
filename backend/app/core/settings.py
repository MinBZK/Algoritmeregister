from typing import Literal, Self

from pydantic import Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

LogFormat = Literal["rich", "json", "plain"]

PLACEHOLDER_SENTINEL = "__SET_ME__"


class BaseSettingsConfig(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")


class Settings(BaseSettingsConfig):
    enable_debug: bool = Field(default=False)
    enable_translation: bool = Field(default=False)
    preview_url: str = Field(default="http://localhost:3001")
    selfserviceform_url: str = Field(default="localhost:3001/selfserviceformulier")
    retract_preview_time: int = Field(default=600)
    debugger_logging: bool = Field(default=False)
    # De git-tag van de deploy (Helm zet hem uit de chartversie); leeg bij lokaal draaien.
    app_version: str = Field(default="")

    application_mail_address: str = Field(default="algoritmeregister@example.org")
    default_receiver_email: str = Field(default="devnull@example.org")
    c3po_url: str = Field(default="http://localhost:8500/api")
    use_c3po: bool = Field(default=False)
    send_emails: bool = Field(default=True)
    # Will only work if send_emails is also True
    notify_c3po_errors: bool = Field(default=True)
    mail_relay: str = Field(default="localhost")
    mail_password: SecretStr = Field(default=SecretStr(""))

    # "rich" for dev terminals, "json" for prod (k8s log aggregators)
    LOG_FORMAT: LogFormat = Field(default="rich")

    # Unused by the app (the Dutch stopwords are vendored, see
    # infrastructure/embeddings/preprocessor.py); kept only so existing
    # NLTK_DATA_DIR env vars still parse. Default is empty on purpose: a
    # hard-coded /tmp path is a publicly-writable directory (SonarQube
    # python:S5443) and nothing reads this value anyway.
    nltk_data_dir: str = Field(default="")

    @field_validator("preview_url")
    @classmethod
    def preview_url_with_scheme(cls, value: str) -> str:
        url = value.strip().rstrip("/")
        return url if url.startswith(("http://", "https://")) else f"http://{url}"


class Keycloak(BaseSettingsConfig):
    keycloak_uri: str = Field(default="http://localhost:8080")
    keycloak_realm: str = Field(default="algoritmeregister")
    keycloak_client: str = Field(default="authentication-client")
    enable_auth: bool = Field(default=True)
    keycloak_api_uri: str = Field(default="http://localhost:8080")
    keycloak_api_client: str = Field(default="service-client")
    keycloak_api_secret: SecretStr = Field(default=SecretStr(""))

    @model_validator(mode="after")
    def keycloak_admin_api_config_present(self) -> Self:
        if not self.enable_auth:
            return self

        uri = self.keycloak_api_uri.strip()
        client = self.keycloak_api_client.strip()
        secret = self.keycloak_api_secret.get_secret_value().strip()

        problems: list[str] = []

        if not uri or uri == PLACEHOLDER_SENTINEL:
            problems.append(
                "KEYCLOAK_API_URI is unset — set the Keycloak admin base URL "
                "(e.g. https://your-keycloak.example/auth)."
            )
        elif not uri.startswith(("http://", "https://")):
            problems.append(
                "KEYCLOAK_API_URI must start with http:// or https:// "
                f"(got {uri[:48]!r}{'…' if len(uri) > 48 else ''})."
            )

        if not client or client == PLACEHOLDER_SENTINEL:
            problems.append("KEYCLOAK_API_CLIENT is unset — set the service account client id.")

        if not secret or secret == PLACEHOLDER_SENTINEL:
            problems.append(
                "KEYCLOAK_API_SECRET is unset — set the client secret for the "
                "admin API client (same realm as KEYCLOAK_REALM)."
            )

        if problems:
            raise ValueError(
                "Keycloak Admin API is not configured:\n"
                + "\n".join(f"  • {p}" for p in problems)
                + "\n\nFill KEYCLOAK_API_URI, KEYCLOAK_API_CLIENT, and "
                "KEYCLOAK_API_SECRET in backend/.env (see .env.dummy)."
            )

        return self


class WebSpellChecker(BaseSettingsConfig):
    webspellchecker_api_key: SecretStr = Field(default=SecretStr(""))
    webspellchecker_url: str = Field(default="")


class Bigo(BaseSettingsConfig):
    # Optional service (RAG chatbot): only consumed by request handlers that
    # call the gateway. Empty credentials keep app.main importable in CI/dev.
    bigo_api_url: str = Field(default="")
    bigo_client_id: str = Field(default="")
    bigo_client_secret: SecretStr = Field(default=SecretStr(""))
    # Models the algreg machine client is provisioned for. Changing the
    # embedding model means re-indexing every chunk and, if its dimension
    # differs from 1536, a migration of algoritme_chunk.embedding.
    embedding_model: str = Field(default="text-embedding-3-small")
    llm_model: str = Field(default="gemma-4-26b-charlotte")
    # Kommagescheiden, in volgorde geprobeerd als llm_model faalt.
    llm_fallback_models: str = Field(default="gemma-4-31b-stackit")
    title_model: str = Field(default="gpt-nl-32k-26b-charlotte")


class Rag(BaseSettingsConfig):
    enable_chatbot: bool = Field(default=False)
    top_k: int = Field(default=16)
    candidate_pool: int = Field(default=20)
    # Cosine distance beyond which a chunk never enters de context -- in beide
    # legs, ook de tekstleg. Gemeten op de gouden set (40 vragen, beide legs
    # begrensd): 0.55 houdt hit@k op 1.0 en brengt de buiten-bereik-vragen die
    # toch context kregen terug van 5 naar 1; 0.70 laat er 5 door en 0.45 kost
    # de definitie-klasse. Re-run evals/run_eval.py --sweep-distance voor je dit
    # wijzigt.
    max_distance: float = Field(default=0.55)
    chunk_size: int = Field(default=1000)
    chunk_overlap: int = Field(default=200)
    rag_debug: bool = Field(default=False)
    # Alleen lokaal: een trace bevat de vraag van de bezoeker.
    rag_trace_url: str = Field(default="")
    planner_timeout_s: float = Field(default=5.0)
    entity_top_k: int = Field(default=5)
    entity_max_distance: float = Field(default=0.35)
    entity_ambiguity_gap: float = Field(default=0.05)
    follow_up_timeout_s: float = Field(default=5.0)
    follow_up_count: int = Field(default=3)
    title_timeout_s: float = Field(default=3.0)


class ObjectStorage(BaseSettingsConfig):
    """MinIO/S3 connection for the AK media library."""

    minio_endpoint_url: str = Field(default="")
    minio_access_key: SecretStr = Field(default=SecretStr(""))
    minio_secret_key: SecretStr = Field(default=SecretStr(""))
    minio_bucket: str = Field(default="algreg")
    minio_prefix: str = Field(default="ak")
    minio_region: str = Field(default="us-east-1")

    @property
    def is_configured(self) -> bool:
        return bool(
            self.minio_endpoint_url
            and self.minio_access_key.get_secret_value()
            and self.minio_secret_key.get_secret_value()
            and self.minio_bucket
        )


class MalwareScan(BaseSettingsConfig):
    """ClamAV connection. The scan is fail-closed: an unreachable host rejects
    the file.
    """

    clamav_host: str = Field(default="")
    clamav_port: int = Field(default=3310)
    clamav_timeout_seconds: int = Field(default=30)
    disable_malware_scan: bool = Field(default=False)

    @property
    def is_configured(self) -> bool:
        return bool(self.clamav_host)


class StaticContentSettings(BaseSettingsConfig):
    """Settings for ``GET /api/static-content``. This endpoint used to serve
    the legacy text_loader system's JSON, but that system is fully
    decommissioned (brok 5.3): the ``ar_content_*`` tables are the only
    source now, no PVC, no shared secret.
    """

    get_url: str = Field(default="/api/static-content", env="GET_URL")
    # Bundled fallback used by scripts/import_ar_content.py when no other
    # source is given -- not read by the live endpoint.
    static_content_path_default: str = Field(
        default="app/data/static_content_default.json",
        env="STATIC_CONTENT_PATH_DEFAULT",
    )
