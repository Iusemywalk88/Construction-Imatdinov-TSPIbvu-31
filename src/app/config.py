import os
from dataclasses import dataclass
from typing import Self

DEFAULT_DATABASE_URL = "sqlite:///./app.db"
DEFAULT_TOKEN_TTL_SECONDS = 900
DEFAULT_SECRET_KEY = "local-development-secret-key-for-tests-only"


@dataclass(frozen=True, slots=True)
class Settings:
    database_url: str = DEFAULT_DATABASE_URL
    token_ttl_seconds: int = DEFAULT_TOKEN_TTL_SECONDS
    secret_key: str = DEFAULT_SECRET_KEY

    @classmethod
    def from_env(cls) -> Self:
        return cls(
            database_url=os.environ.get("DATABASE_URL", DEFAULT_DATABASE_URL),
            token_ttl_seconds=int(os.environ.get("TOKEN_TTL_SECONDS", DEFAULT_TOKEN_TTL_SECONDS)),
            secret_key=os.environ.get("SECRET_KEY", DEFAULT_SECRET_KEY),
        )
