import pytest
from sqlalchemy import Column, Integer, MetaData, String, Table

from app.config import DEFAULT_DATABASE_URL, Settings
from app.db.base import NAMING_CONVENTION


def test_naming_convention_names_primary_key_and_unique() -> None:
    metadata = MetaData(naming_convention=NAMING_CONVENTION)
    table = Table(
        "courses",
        metadata,
        Column("id", Integer, primary_key=True),
        Column("title", String(200), unique=True),
    )
    assert table.primary_key.name == "pk_courses"
    unique_names = [constraint.name for constraint in table.constraints if constraint.name]
    assert "uq_courses_title" in unique_names


def test_settings_have_sqlite_default() -> None:
    settings = Settings()
    assert settings.database_url == DEFAULT_DATABASE_URL
    assert settings.token_ttl_seconds == 900


def test_settings_read_database_url_from_environment(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("DATABASE_URL", "postgresql+psycopg://grader:grader@localhost/grader")
    monkeypatch.setenv("TOKEN_TTL_SECONDS", "60")
    settings = Settings.from_env()
    assert settings.database_url.endswith("/grader")
    assert settings.token_ttl_seconds == 60
