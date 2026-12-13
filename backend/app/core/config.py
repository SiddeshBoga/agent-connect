from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_name: str = "AgentConnect"
    app_env: str = "development"
    debug: bool = True
    database_url: str = "postgresql+asyncpg://agentconnect:agentconnect_dev@localhost:5435/agentconnect"
    redis_url: str = "redis://localhost:6380/0"
    admin_username: str = "admin"
    admin_password_hash: str = "pbkdf2_sha256:310000:tbiE61fd+jmoRHlXFHTelQ==:hp4sjqHIlaUdGoei6elpm7PA2JSbswyKj5XzanaZLmE="
    admin_signing_secret: str = "local-only-change-this-admin-signing-secret"
    routing_threshold: float = 0.20
    webhook_secret: str = "local-webhook-secret-change-me"
    webhook_timeout_seconds: float = 5.0
    webhook_max_attempts: int = 3
    webhook_backoff_seconds: float = 1.0
    use_local_models: bool = False
    local_chat_model: str = "Qwen/Qwen2.5-0.5B-Instruct"
    enable_agent_responses: bool = True
    cors_origins: str = "http://localhost:5173"

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    @property
    def allowed_origins(self) -> list[str]:
        return [
            origin.strip()
            for origin in self.cors_origins.split(",")
            if origin.strip()
        ]


settings = Settings()
