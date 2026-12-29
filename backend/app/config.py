from functools import lru_cache
from typing import Literal
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Server-only configuration. Missing required values fail readiness, never fall back."""

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_env: Literal["development", "test", "production"] = "development"
    database_url: str | None = None
    sarvam_api_key: SecretStr | None = None
    app_secret: SecretStr | None = None
    receipt_hmac_key: SecretStr | None = None
    receipt_key_id: str = "k1"  # rotate the key with a new id; old receipts then verify as UNKNOWN
    frontend_url: str | None = None
    allowed_origins: str = ""  # comma-separated exact origins

    db_pool_size: int = 5
    db_max_overflow: int = 2

    # Sarvam (server only). Model ids and limits are configurable; defaults verified against docs.sarvam.ai.
    sarvam_base_url: str = "https://api.sarvam.ai"
    sarvam_stt_model: str = "saaras:v4"
    sarvam_llm_model: str = "sarvam-105b"
    # Off by default: live test (29 Dec) showed reasoning "low" + json_schema returned empty extractions.
    sarvam_llm_reasoning: str | None = None
    sarvam_translate_model: str = "mayura:v1"
    sarvam_tts_model: str = "bulbul:v4-flash"
    sarvam_decision_model: str = "sarvam-prism"
    # language -> Bulbul v4-flash speaker; "numbers"/"customer" personas read amounts clearly.
    sarvam_tts_speakers: dict[str, str] = {
        "en-IN": "ishita_en_numbers",
        "hi-IN": "ishita_hi_numbers",
        "kn-IN": "sahana_kn_customer",
        "bn-IN": "roopa_bn_conversational",
        "te-IN": "bindu_te_customer",
        "gu-IN": "pooja_gu_customer",
    }
    supported_languages: str = "en-IN,hi-IN,kn-IN,bn-IN,te-IN,gu-IN"
    sarvam_connect_timeout_s: float = 5.0
    sarvam_read_timeout_s: float = 45.0
    sarvam_max_concurrency: int = 3
    sarvam_max_retries: int = 2

    # Retention: raw recordings and bill images, then whole transactions.
    retention_media_days: int = 7
    retention_record_days: int = 30

    @property
    def origins(self) -> list[str]:
        return [o.strip().rstrip("/") for o in self.allowed_origins.split(",") if o.strip()]

    @property
    def languages(self) -> list[str]:
        return [lang.strip() for lang in self.supported_languages.split(",") if lang.strip()]

    def missing_required(self) -> list[str]:
        """Names (never values) of absent or unsafe settings."""
        missing = [
            name.upper()
            for name in ("database_url", "sarvam_api_key", "app_secret", "receipt_hmac_key")
            if not _present(getattr(self, name))
        ]
        if (
            self.app_secret
            and self.receipt_hmac_key
            and self.app_secret.get_secret_value() == self.receipt_hmac_key.get_secret_value()
        ):
            missing.append("RECEIPT_HMAC_KEY (must differ from APP_SECRET)")
        if self.app_env == "production":
            if not self.origins:
                missing.append("ALLOWED_ORIGINS")
            if not self.frontend_url:
                missing.append("FRONTEND_URL")
        return missing


def _present(value: str | SecretStr | None) -> bool:
    if isinstance(value, SecretStr):
        value = value.get_secret_value()
    return bool(value and value.strip())


def normalize_database_url(url: str) -> tuple[str, dict]:
    """Map provider postgres:// URLs to the asyncpg driver URL plus connect args.

    asyncpg rejects libpq's `sslmode` query parameter, so it is translated to `ssl`.
    """
    parts = urlsplit(url)
    scheme = parts.scheme
    if scheme in ("postgres", "postgresql"):
        scheme = "postgresql+asyncpg"
    elif scheme != "postgresql+asyncpg":
        raise ValueError("DATABASE_URL must be a PostgreSQL URL")

    query = dict(parse_qsl(parts.query))
    connect_args: dict = {}
    sslmode = query.pop("sslmode", None)
    if sslmode and sslmode != "disable":
        # asyncpg accepts libpq mode names (allow, prefer, require, verify-ca, verify-full) as-is.
        connect_args["ssl"] = sslmode
    return urlunsplit((scheme, parts.netloc, parts.path, urlencode(query), parts.fragment)), connect_args


@lru_cache
def get_settings() -> Settings:
    return Settings()
