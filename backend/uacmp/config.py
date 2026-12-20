import base64, hashlib, os, warnings

warnings.filterwarnings("ignore", message=".*does \\*not\\* support Decimal.*")


def _bool(name: str, default: bool) -> bool:
    v = os.getenv(name)
    return default if v is None else v.strip().lower() in ("1", "true", "yes", "on")


class Settings:
    """All configuration comes from environment variables (see README)."""

    def __init__(self) -> None:
        self.database_url = os.getenv("UACMP_DATABASE_URL", "sqlite:///./uacmp.db")
        self.jwt_secret = os.getenv("UACMP_JWT_SECRET", "dev-only-secret-change-me-please-0123456789")
        self.jwt_hours = int(os.getenv("UACMP_JWT_HOURS", "8"))
        master = os.getenv("UACMP_MASTER_KEY")
        if master:
            self.master_key = base64.b64decode(master)
            if len(self.master_key) != 32:
                raise ValueError("UACMP_MASTER_KEY must be 32 bytes, base64 encoded")
            self.dev_master_key = False
        else:  # development only: derive a fixed key so a local database stays readable
            self.master_key = hashlib.sha256(b"uacmp-dev-master-key").digest()
            self.dev_master_key = True
        self.allowed_origins = [o.strip() for o in os.getenv(
            "UACMP_ALLOWED_ORIGIN", "http://localhost:5173,http://localhost:8080,http://127.0.0.1:5173").split(",") if o.strip()]
        self.mock_providers = _bool("UACMP_MOCK_PROVIDERS", False)
        self.scheduler_enabled = _bool("UACMP_SCHEDULER", True)
        self.provider_timeout_s = float(os.getenv("UACMP_PROVIDER_TIMEOUT_S", "60"))
        self.default_rate_limit = int(os.getenv("UACMP_DEFAULT_RATE_LIMIT", "60"))
        self.spool_dir = os.getenv("UACMP_SPOOL_DIR", "./spool")
        self.smtp_host = os.getenv("UACMP_SMTP_HOST", "")
        self.smtp_port = int(os.getenv("UACMP_SMTP_PORT", "587"))
        self.smtp_user = os.getenv("UACMP_SMTP_USER", "")
        self.smtp_password = os.getenv("UACMP_SMTP_PASSWORD", "")
        self.smtp_from = os.getenv("UACMP_SMTP_FROM", "uacmp@localhost")
        self.public_url = os.getenv("UACMP_PUBLIC_URL", "http://localhost:5173")
        self.login_max_failures = 5
        self.login_lock_minutes = 15
        self.reset_token_minutes = 30
        self.log_level = os.getenv("UACMP_LOG_LEVEL", "info")


settings = Settings()
