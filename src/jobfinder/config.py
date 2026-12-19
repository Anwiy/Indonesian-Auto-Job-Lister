"""Load and validate config.yaml (preferences) and .env (secrets)."""

from pathlib import Path
from typing import Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field, SecretStr, ValidationError
from pydantic_settings import BaseSettings, SettingsConfigDict

JobType = Literal["full-time", "intern", "contract", "remote"]


class ConfigError(Exception):
    """A config problem, with a message meant to be shown to the user."""


class StrictModel(BaseModel):
    """Rejects unknown keys, so a typo is an error instead of being ignored."""

    model_config = ConfigDict(extra="forbid")


class ProfileConfig(StrictModel):
    cv_path: Path


class PreferencesConfig(StrictModel):
    roles: list[str] = Field(min_length=1)
    include_keywords: list[str] = []
    exclude_keywords: list[str] = []
    locations: list[str] = []
    job_types: list[JobType] = []
    min_salary: int | None = Field(default=None, ge=0)
    currency: str = Field(default="IDR", pattern=r"^[A-Z]{3}$")


class LLMConfig(StrictModel):
    model: str = Field(min_length=1)
    max_jobs_per_run: int = Field(default=100, ge=1)


class SourceConfig(StrictModel):
    enabled: bool = True
    companies: list[str] = []


class TelegramConfig(StrictModel):
    enabled: bool = False
    min_score: int = Field(default=80, ge=0, le=100)


class AlertsConfig(StrictModel):
    telegram: TelegramConfig = TelegramConfig()


class AppConfig(StrictModel):
    profile: ProfileConfig
    preferences: PreferencesConfig
    llm: LLMConfig
    sources: dict[str, SourceConfig]
    freshness_days: int = Field(default=14, ge=1)
    alerts: AlertsConfig = AlertsConfig()


class Secrets(BaseSettings):
    """API keys. SecretStr hides the values if this object is printed or logged."""

    model_config = SettingsConfigDict(
        env_file_encoding="utf-8-sig", env_ignore_empty=True, extra="ignore"
    )

    llm_api_key: SecretStr | None = None
    telegram_bot_token: SecretStr | None = None
    telegram_chat_id: str | None = None


def load_config(path: Path = Path("config.yaml")) -> AppConfig:
    """Read and validate the YAML config, raising ConfigError if it is unusable."""
    if not path.is_file():
        raise ConfigError(f"{path} not found. Copy config.example.yaml to {path} and edit it.")
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8-sig"))
    except UnicodeDecodeError as error:
        raise ConfigError(f"{path} is not a UTF-8 text file. Re-save it as UTF-8.") from error
    except yaml.YAMLError as error:
        raise ConfigError(f"{path} is not valid YAML:\n{error}") from error
    if not isinstance(data, dict):
        raise ConfigError(f"{path} is empty or has no 'key: value' settings.")
    try:
        return AppConfig.model_validate(data)
    except ValidationError as error:
        raise ConfigError(_format_errors(path, error)) from error


def load_secrets(env_file: Path = Path(".env")) -> Secrets:
    """Read secrets from environment variables and, if it exists, the .env file."""
    return Secrets(_env_file=env_file)


def _format_errors(path: Path, error: ValidationError) -> str:
    """Turn pydantic's report into one readable line per problem."""
    lines = [
        f"  - {'.'.join(str(part) for part in item['loc'])}: {item['msg']}"
        for item in error.errors()
    ]
    return "\n".join([f"{path} has {len(lines)} problem(s):", *lines])
