from pathlib import Path

from app.core.config import PROJECT_ROOT, Settings


def test_settings_load_environment_file_from_project_root() -> None:
    assert Settings.model_config["env_file"] == PROJECT_ROOT / ".env"


def test_relative_sqlite_url_is_resolved_from_project_root() -> None:
    settings = Settings(DATABASE_URL="sqlite:///./data/local.db")

    assert settings.DATABASE_URL == f"sqlite:///{PROJECT_ROOT / 'data' / 'local.db'}"


def test_sqlite_memory_url_is_preserved() -> None:
    settings = Settings(DATABASE_URL="sqlite:///:memory:")

    assert settings.DATABASE_URL == "sqlite:///:memory:"
