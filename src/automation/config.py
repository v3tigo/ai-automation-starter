"""Typed runtime configuration loaded from environment variables."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path


def _env_bool(name: str, default: bool = False) -> bool:
    val = os.getenv(name)
    if val is None or val.strip() == "":
        return default
    return val.strip().lower() in {"1", "true", "yes", "on"}


@dataclass(frozen=True)
class Config:
    llm_api_key: str = ""
    llm_base_url: str = "https://api.openai.com/v1"
    llm_model: str = "gpt-4o-mini"
    llm_timeout_seconds: int = 30
    llm_max_retries: int = 3
    confidence_threshold: float = 0.75
    slack_webhook_url: str = ""
    callback_webhook_url: str = ""
    callback_signing_secret: str = ""
    state_file: Path = Path(".automation_state.json")
    state_ttl_days: int = 30
    output_file: Path = Path("output/result.json")
    dry_run: bool = False
    log_level: str = "INFO"

    @classmethod
    def from_env(cls) -> Config:
        api_key = os.getenv("LLM_API_KEY", "").strip()
        explicit_dry_run = _env_bool("DRY_RUN", default=False)
        return cls(
            llm_api_key=api_key,
            llm_base_url=os.getenv("LLM_BASE_URL", "https://api.openai.com/v1").strip().rstrip("/"),
            llm_model=os.getenv("LLM_MODEL", "gpt-4o-mini").strip(),
            llm_timeout_seconds=int(os.getenv("LLM_TIMEOUT_SECONDS", "30")),
            llm_max_retries=int(os.getenv("LLM_MAX_RETRIES", "3")),
            confidence_threshold=float(os.getenv("CONFIDENCE_THRESHOLD", "0.75")),
            slack_webhook_url=os.getenv("SLACK_WEBHOOK_URL", "").strip(),
            callback_webhook_url=os.getenv("CALLBACK_WEBHOOK_URL", "").strip(),
            callback_signing_secret=os.getenv("CALLBACK_SIGNING_SECRET", "").strip(),
            state_file=Path(os.getenv("STATE_FILE", ".automation_state.json")),
            state_ttl_days=int(os.getenv("STATE_TTL_DAYS", "30")),
            output_file=Path(os.getenv("OUTPUT_FILE", "output/result.json")),
            dry_run=explicit_dry_run or not bool(api_key),
            log_level=os.getenv("LOG_LEVEL", "INFO").strip().upper(),
        )
