import ipaddress
import re
from functools import lru_cache
from pathlib import Path
from typing import Literal
from urllib.parse import urlsplit

from pydantic import AliasChoices, Field, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parent.parent.parent
REPO_ROOT = BACKEND_DIR.parent

_FORBIDDEN_SECRET_PATTERNS = ("dev-only", "change_me", "changeme", "default", "secret", "example")
_LOCAL_LLM_HOSTS = frozenset({"127.0.0.1", "::1", "localhost", "ollama", "host.docker.internal"})


TELEGRAM_WEBHOOK_PATH = "/api/v1/webhooks/telegram"


class Settings(BaseSettings):
    """Validated runtime configuration for CivicPulse Bengaluru backend and workers."""

    model_config = SettingsConfigDict(
        hide_input_in_errors=True,
        env_file=(str(REPO_ROOT / ".env"), str(BACKEND_DIR / ".env")),
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
        protected_namespaces=("settings_",),
        populate_by_name=True,
    )

    app_name: str = "CivicPulse Bengaluru"
    app_version: str = "0.2.0"
    app_env: Literal["development", "test", "staging", "production"] = "development"
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "INFO"
    # Hard zero-cost guard: blocks paid LLM endpoints, paid Telegram broadcasts, and Telegram Stars.
    free_only: bool = True
    # Set false on the API container when a dedicated supervised telegram-worker process runs.
    enable_embedded_telegram_worker: bool = True
    alert_webhook_url: str = ""

    api_host: str = "127.0.0.1"
    api_port: int = Field(default=8001, ge=1, le=65535)
    frontend_legacy_port: int = Field(default=5500, ge=1, le=65535)
    citizen_web_port: int = Field(default=3000, ge=1, le=65535)
    gov_web_port: int = Field(default=3001, ge=1, le=65535)

    database_url: str = (
        "postgresql+psycopg://civicpulse:civicpulse_dev_change_me@127.0.0.1:5432/civicpulse"
    )
    allowed_origins: str = (
        "http://127.0.0.1:5500,http://localhost:5500,"
        "http://127.0.0.1:3000,http://localhost:3000,"
        "http://127.0.0.1:3001,http://localhost:3001"
    )

    # Addresses or networks of our own reverse proxies. Only they may report a caller's address.
    trusted_proxies: str = ""

    oidc_mode: Literal["external", "embedded_dev"] = "embedded_dev"
    oidc_issuer_url: str = "http://127.0.0.1:8001/oidc"
    oidc_jwks_uri: str = ""
    oidc_audience: str = "civicpulse-api"
    oidc_client_id_citizen: str = "civicpulse-citizen"
    oidc_client_id_gov: str = "civicpulse-gov"

    auth_secret: str = ""
    mfa_encryption_key: str = ""
    auth_rate_limit_max: int = Field(default=30, ge=3, le=2000)
    auth_rate_limit_window_seconds: int = Field(default=60, ge=5, le=3600)

    seed_demo_data: bool = False
    interop_mode: Literal["dry_run", "disabled"] = "dry_run"

    telegram_bot_token: str = ""
    # One setting, so the two ways of receiving updates can never both be on.
    telegram_mode: Literal["polling", "webhook"] = "polling"
    telegram_webhook_url: str = ""
    telegram_webhook_secret: str = ""
    # Protects stored citizen identities. Changing it disconnects every existing conversation.
    # The old WhatsApp name still works, so existing installations keep their identities.
    messaging_identity_key: str = Field(
        default="", validation_alias=AliasChoices("MESSAGING_IDENTITY_KEY", "WHATSAPP_PHONE_HMAC_SALT"),
    )
    messaging_timeout_seconds: float = Field(default=15.0, ge=1.0, le=60.0)
    telegram_user_rate_limit_max: int = Field(default=30, ge=3, le=500)
    telegram_user_rate_limit_window_seconds: int = Field(default=60, ge=5, le=3600)
    max_image_bytes: int = Field(default=10 * 1024 * 1024, ge=1024, le=20 * 1024 * 1024)
    max_audio_bytes: int = Field(default=16 * 1024 * 1024, ge=1024, le=32 * 1024 * 1024)
    max_video_bytes: int = Field(default=16 * 1024 * 1024, ge=1024, le=32 * 1024 * 1024)

    whisper_enabled: bool = True
    kannada_asr_model_dir: Path | None = None
    kannada_asr_engine: Literal["indicconformer", "shruti"] = "indicconformer"
    whisper_model_name: str = "turbo"
    whisper_cpp_model_path: Path | None = None
    whisper_device: str = "auto"
    whisper_allow_download: bool = False

    # Local AI through Ollama. It is used only when the server is on this machine and has the model.
    local_llm_enabled: bool = True
    local_llm_base_url: str = "http://127.0.0.1:11434"
    local_llm_model: str = "gemma3:4b"
    local_embed_model: str = "qwen3-embedding:0.6b"
    # How long the model stays in memory after use. Short, because this laptop has 16 GB.
    local_llm_keep_alive: str = "5m"
    local_llm_timeout_seconds: float = Field(default=16.0, ge=1.0, le=30.0)
    cloudflare_ai_enabled: bool = False
    cloudflare_account_id: str = ""
    cloudflare_api_token: SecretStr = SecretStr("")

    upload_dir: Path = BACKEND_DIR / "uploads"
    model_path: Path = BACKEND_DIR / "ai" / "models" / "grievance_classifier.joblib"

    @property
    def allowed_origins_list(self) -> list[str]:
        return [origin.strip() for origin in self.allowed_origins.split(",") if origin.strip()]

    @property
    def trusted_proxy_networks(self) -> tuple[ipaddress.IPv4Network | ipaddress.IPv6Network, ...]:
        return tuple(ipaddress.ip_network(item.strip()) for item in self.trusted_proxies.split(",") if item.strip())

    @property
    def is_public(self) -> bool:
        return self.app_env in ("production", "staging")

    @model_validator(mode="after")
    def validate_production_guards(self) -> "Settings":
        if any(network.prefixlen == 0 for network in self.trusted_proxy_networks):
            raise ValueError("TRUSTED_PROXIES must name your own proxies, not every address.")
        if self.is_public:
            if not self.auth_secret or len(self.auth_secret) < 32:
                raise ValueError(
                    "AUTH_SECRET must be at least 32 characters in staging/production."
                )
            lowered_secret = self.auth_secret.lower()
            if any(pat in lowered_secret for pat in _FORBIDDEN_SECRET_PATTERNS):
                raise ValueError(
                    "AUTH_SECRET contains a weak or placeholder string forbidden in staging/production."
                )
            if self.seed_demo_data:
                raise ValueError(
                    "SEED_DEMO_DATA must be false in staging/production (no production demo credentials)."
                )
            if "*" in self.allowed_origins_list:
                raise ValueError(
                    "Wildcard CORS origin '*' is forbidden in staging/production."
                )
            if not self.mfa_encryption_key or len(self.mfa_encryption_key) < 32:
                raise ValueError(
                    "MFA_ENCRYPTION_KEY (>=32 chars) is required in staging/production."
                )
        self.telegram_bot_token = self.telegram_bot_token.strip()
        if self.telegram_bot_token and not re.fullmatch(r"[0-9]{5,16}:[A-Za-z0-9_-]{30,64}", self.telegram_bot_token):
            raise ValueError("TELEGRAM_BOT_TOKEN must be the full token from @BotFather.")
        if self.telegram_bot_token and self.telegram_mode == "webhook":
            # Telegram only calls these ports.
            if not re.fullmatch(
                rf"https://[A-Za-z0-9.-]+(:(443|80|88|8443))?{TELEGRAM_WEBHOOK_PATH}", self.telegram_webhook_url
            ):
                raise ValueError(f"TELEGRAM_WEBHOOK_URL must be a public https address ending in {TELEGRAM_WEBHOOK_PATH}.")
            if not re.fullmatch(r"[A-Za-z0-9_-]{32,256}", self.telegram_webhook_secret):
                raise ValueError("TELEGRAM_WEBHOOK_SECRET must be 32 to 256 letters, digits, _ or -.")
        if self.telegram_bot_token and self.is_public:
            if len(self.messaging_identity_key.strip()) < 32:
                raise ValueError("Telegram needs a dedicated MESSAGING_IDENTITY_KEY of at least 32 characters.")
        if self.free_only:
            llm_origin = urlsplit(self.local_llm_base_url)
            if (
                llm_origin.scheme not in ("http", "https")
                or llm_origin.hostname not in _LOCAL_LLM_HOSTS
                or llm_origin.username
                or llm_origin.password
                or llm_origin.query
                or llm_origin.fragment
            ):
                raise ValueError(
                    "FREE_ONLY=true requires LOCAL_LLM_BASE_URL to point to a local/compose Ollama host."
                )
            for model_name in (self.local_llm_model, self.local_embed_model):
                if model_name.strip().lower().endswith((":cloud", "-cloud")):
                    raise ValueError(
                        "FREE_ONLY=true forbids cloud-hosted Ollama model tags (:cloud / -cloud)."
                    )
        if self.alert_webhook_url.strip():
            alert_origin = urlsplit(self.alert_webhook_url.strip())
            allowed_schemes = ("https",) if self.is_public else ("http", "https")
            if (
                alert_origin.scheme not in allowed_schemes
                or not alert_origin.hostname
                or alert_origin.username
                or alert_origin.password
            ):
                raise ValueError(
                    "ALERT_WEBHOOK_URL must be a valid URL without embedded credentials (HTTPS required in public envs)."
                )
        if self.app_env == "production":
            if self.oidc_mode != "external":
                raise ValueError(
                    "OIDC_MODE must be 'external' (e.g., Keycloak / e-Pramaan) when APP_ENV=production."
                )
            if not self.oidc_issuer_url.startswith("https://"):
                raise ValueError(
                    "OIDC_ISSUER_URL must use HTTPS when APP_ENV=production."
                )
        return self

    @property
    def telegram_bot_id(self) -> int:
        """The number before the colon in the token is the bot's public ID."""
        return int(self.telegram_bot_token.partition(":")[0] or 0)

    def can_message(self, channel: str) -> bool:
        """Only Telegram can reach citizens. Records from retired channels stay readable."""
        return channel == "telegram" and bool(self.telegram_bot_token)

    def effective_identity_key(self) -> str:
        """Return the key for citizen identity digests, with a fixed fallback for local work."""
        if self.messaging_identity_key:
            return self.messaging_identity_key
        if self.app_env in ("development", "test"):
            return "civicpulse-dev-wa-msisdn-salt-2026"
        raise RuntimeError("MESSAGING_IDENTITY_KEY is required outside development/test.")


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached validated Settings instance."""
    return Settings()
