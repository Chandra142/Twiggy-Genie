from pathlib import Path
from pydantic_settings import BaseSettings, SettingsConfigDict


BACKEND_DIR = Path(__file__).resolve().parent.parent
ROOT_DIR = BACKEND_DIR.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(str(ROOT_DIR / ".env"), str(BACKEND_DIR / ".env")),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # Database
    database_url: str = f"sqlite:///{(BACKEND_DIR / 'twiggy_genie.db').as_posix()}"

    # Security / JWT
    jwt_secret: str = "dev-only-change-this-secret-key-before-deployment"
    jwt_algorithm: str = "HS256"
    jwt_expire_minutes: int = 1440

    # CORS
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"

    # Server & MCP URLs
    backend_base_url: str = "http://127.0.0.1:8000"
    mcp_server_url: str = ""
    mcp_transport_security_disable_dns_rebinding: bool = False
    mcp_allowed_hosts: str = ""

    # LLM (Groq OpenAI-compatible API by default)
    groq_api_key: str = ""
    groq_model: str = "openai/gpt-oss-120b"
    llm_base_url: str = "https://api.groq.com/openai/v1"
    llm_api_key: str = ""
    llm_model: str = ""
    llm_max_tool_iterations: int = 6
    llm_timeout_seconds: float = 45.0
    llm_input_cost_per_1m: str = ""
    llm_output_cost_per_1m: str = ""

    # Commerce & Guardrails
    confirmation_ttl_seconds: int = 600
    high_value_threshold_inr: int = 2000
    delivery_fee_inr: int = 25
    free_delivery_threshold_inr: int = 299
    gst_rate_percent: int = 5
    order_stage_time_scale: float = 1.0

    # Dataset & Demo User
    dataset_dir: str = str(ROOT_DIR / "data" / "twiggy_genie_v1")
    demo_user_email: str = "demo@twiggygenie.local"
    demo_user_password: str = "DemoUser@123"
    seed_on_startup: bool = False

    # Environment
    environment: str = "development"

    @property
    def normalized_database_url(self) -> str:
        url = self.database_url.strip()
        if url.startswith("postgres://"):
            url = "postgresql://" + url[len("postgres://") :]
        elif url.startswith("sqlite:///./"):
            rel = url[len("sqlite:///./") :]
            target = (ROOT_DIR / rel).resolve()
            url = f"sqlite:///{target.as_posix()}"
        return url

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def effective_mcp_url(self) -> str:
        if self.mcp_server_url.strip():
            return self.mcp_server_url.strip().rstrip("/")
        return f"{self.backend_base_url.strip().rstrip('/')}/mcp"

    @property
    def effective_llm_api_key(self) -> str:
        return (self.llm_api_key or self.groq_api_key).strip()

    @property
    def effective_llm_model(self) -> str:
        return (self.llm_model or self.groq_model).strip()

    @property
    def resolved_dataset_dir(self) -> Path:
        p = Path(self.dataset_dir)
        if p.is_absolute():
            return p
        candidate_backend = (BACKEND_DIR / p).resolve()
        if candidate_backend.exists():
            return candidate_backend
        return (ROOT_DIR / p).resolve()

    @property
    def input_cost_per_1m(self) -> float | None:
        raw = self.llm_input_cost_per_1m.strip()
        if not raw:
            return None
        try:
            return float(raw)
        except ValueError:
            return None

    @property
    def output_cost_per_1m(self) -> float | None:
        raw = self.llm_output_cost_per_1m.strip()
        if not raw:
            return None
        try:
            return float(raw)
        except ValueError:
            return None


settings = Settings()
