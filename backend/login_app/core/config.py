from functools import lru_cache

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_name: str = "Yeongtoktok Login Service"
    environment: str = "development"
    database_url: str = Field(min_length=1)
    jwt_secret: str = Field(min_length=32)
    jwt_algorithm: str = "HS256"
    jwt_expire_minutes: int = Field(default=60, ge=5, le=1440)
    cors_allow_origins: str = "http://127.0.0.1:3000,http://localhost:3000"
    app_host: str = "127.0.0.1"
    app_port: int = Field(default=8100, ge=1, le=65535)

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    @field_validator("database_url")
    @classmethod
    def validate_postgresql_url(cls, value: str) -> str:
        if not value.startswith(("postgresql://", "postgresql+asyncpg://")):
            raise ValueError("DATABASE_URL은 PostgreSQL 연결 문자열이어야 합니다.")
        if "replace-" in value:
            raise ValueError("DATABASE_URL의 예시 값을 실제 Azure PostgreSQL 값으로 바꿔야 합니다.")
        return value

    @property
    def cors_origins(self) -> list[str]:
        return [origin.strip() for origin in self.cors_allow_origins.split(",") if origin.strip()]


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()

