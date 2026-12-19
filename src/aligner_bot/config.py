"""Application configuration loaded from environment variables."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True, slots=True)
class Config:
    token: str
    db_path: Path = Path("data/aligner.db")
    changelog_path: Path = Path("changelog.txt")
    log_level: str = "INFO"

    @classmethod
    def from_env(cls) -> Config:
        token = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
        if not token:
            raise RuntimeError(
                "TELEGRAM_BOT_TOKEN environment variable is required."
            )
        return cls(
            token=token,
            db_path=Path(os.environ.get("DB_PATH", "data/aligner.db")),
            changelog_path=Path(os.environ.get("CHANGELOG_PATH", "changelog.txt")),
            log_level=os.environ.get("LOG_LEVEL", "INFO").upper(),
        )
