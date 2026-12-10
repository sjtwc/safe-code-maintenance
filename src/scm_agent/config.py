from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

DEFAULT_PROTECTED_PATHS = (
    ".github/",
    "auth/",
    "security/",
    "secrets/",
    "deploy/",
    "Dockerfile",
    "docker-compose.yml",
)


class Settings(BaseSettings):
    """Runtime configuration loaded from the environment and `.env`."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
        populate_by_name=True,
    )

    github_token: str | None = Field(default=None, validation_alias="GITHUB_TOKEN")
    github_bot_login: str | None = Field(default=None, validation_alias="GITHUB_BOT_LOGIN")
    github_api_url: str = Field(default="https://api.github.com", validation_alias="GITHUB_API_URL")

    llm_provider: str = Field(default="openai", validation_alias="LLM_PROVIDER")
    llm_model: str | None = Field(default=None, validation_alias="LLM_MODEL")
    llm_api_key: str | None = Field(default=None, validation_alias="LLM_API_KEY")
    llm_base_url: str | None = Field(default=None, validation_alias="LLM_BASE_URL")

    database_url: str = Field(default="sqlite:///data/scm.db", validation_alias="SCM_DATABASE_URL")
    artifact_dir: Path = Field(default=Path("var/artifacts"), validation_alias="SCM_ARTIFACT_DIR")

    sandbox_image: str = Field(default="scm-agent-sandbox:dev", validation_alias="SANDBOX_IMAGE")
    sandbox_cpus: float = Field(default=2.0, validation_alias="SANDBOX_CPUS")
    sandbox_memory_mb: int = Field(default=2048, validation_alias="SANDBOX_MEMORY_MB")
    sandbox_pids: int = Field(default=512, validation_alias="SANDBOX_PIDS")
    sandbox_timeout_seconds: int = Field(default=600, validation_alias="SANDBOX_TIMEOUT_SECONDS")

    max_files_changed: int = Field(default=10, validation_alias="MAX_FILES_CHANGED")
    max_lines_changed: int = Field(default=300, validation_alias="MAX_LINES_CHANGED")
    max_lockfile_packages: int = Field(
        default=50, gt=0, validation_alias="SCM_MAX_LOCKFILE_PACKAGES"
    )
    max_lockfile_lines: int = Field(default=1000, gt=0, validation_alias="SCM_MAX_LOCKFILE_LINES")
    max_lockfile_size_mb: int = Field(default=5, gt=0, validation_alias="SCM_MAX_LOCKFILE_SIZE_MB")
    dependency_tool_timeout_seconds: int = Field(
        default=300, gt=0, validation_alias="SCM_DEPENDENCY_TOOL_TIMEOUT_SECONDS"
    )
    max_repository_lines: int = Field(
        default=50000, gt=0, validation_alias="SCM_MAX_REPOSITORY_LINES"
    )
    diagnostic_timeout_seconds: int = Field(
        default=120, gt=0, validation_alias="SCM_DIAGNOSTIC_TIMEOUT_SECONDS"
    )
    diagnostic_max_scan_files: int = Field(
        default=2000, gt=0, validation_alias="SCM_DIAGNOSTIC_MAX_SCAN_FILES"
    )
    diagnostic_max_parallel: int = Field(
        default=4, gt=0, validation_alias="SCM_DIAGNOSTIC_MAX_PARALLEL"
    )
    max_repair_attempts: int = Field(default=1, validation_alias="MAX_REPAIR_ATTEMPTS")
    allowed_change_kinds_raw: str = Field(
        default="dependency_upgrade,bug_fix", validation_alias="SCM_ALLOWED_CHANGE_KINDS"
    )
    protected_paths_raw: str = Field(
        default=",".join(DEFAULT_PROTECTED_PATHS), validation_alias="SCM_PROTECTED_PATHS"
    )

    run_timeout_seconds: int = Field(default=900, validation_alias="RUN_TIMEOUT_SECONDS")
    max_concurrent_runs: int = Field(default=4, validation_alias="SCM_MAX_CONCURRENT_RUNS")
    scheduler_poll_seconds: int = Field(default=30, validation_alias="SCM_SCHEDULER_POLL_SECONDS")
    scheduler_lease_ttl_seconds: int = Field(
        default=90, validation_alias="SCM_SCHEDULER_LEASE_TTL_SECONDS"
    )
    schedule_grace_seconds: int = Field(default=3600, validation_alias="SCM_SCHEDULE_GRACE_SECONDS")
    scheduler_catchup_limit: int = Field(default=24, validation_alias="SCM_SCHEDULER_CATCHUP_LIMIT")
    max_repositories_per_batch: int = Field(
        default=50, validation_alias="SCM_MAX_REPOSITORIES_PER_BATCH"
    )
    batch_time_budget_seconds: int = Field(
        default=3600, validation_alias="SCM_BATCH_TIME_BUDGET_SECONDS"
    )
    retention_days: int = Field(default=90, validation_alias="SCM_RETENTION_DAYS")
    artifact_retention_days: int = Field(default=30, validation_alias="SCM_ARTIFACT_RETENTION_DAYS")
    log_level: str = Field(default="INFO", validation_alias="LOG_LEVEL")

    @property
    def allowed_change_kinds(self) -> tuple[str, ...]:
        return tuple(
            item.strip() for item in self.allowed_change_kinds_raw.split(",") if item.strip()
        )

    @property
    def protected_paths(self) -> tuple[str, ...]:
        return tuple(item.strip() for item in self.protected_paths_raw.split(",") if item.strip())

    def require_github(self) -> None:
        if not self.github_token:
            raise ValueError("GITHUB_TOKEN is required")
        if not self.github_bot_login:
            raise ValueError("GITHUB_BOT_LOGIN is required")

    def require_llm(self) -> None:
        if not self.llm_model:
            raise ValueError("LLM_MODEL is required")
        if not self.llm_api_key:
            raise ValueError("LLM_API_KEY is required")


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
