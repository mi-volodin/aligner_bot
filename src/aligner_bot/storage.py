"""SQLite storage for users, chat memberships, and phrases."""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS users (
    user_id INTEGER PRIMARY KEY,
    username TEXT,
    first_name TEXT,
    last_name TEXT,
    is_bot INTEGER NOT NULL DEFAULT 0,
    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS chat_members (
    chat_id INTEGER NOT NULL,
    user_id INTEGER NOT NULL,
    added_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (chat_id, user_id),
    FOREIGN KEY (user_id) REFERENCES users(user_id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS phrases (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    num_users INTEGER NOT NULL,
    template TEXT NOT NULL UNIQUE,
    added_by INTEGER,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS idx_chat_members_chat_id ON chat_members(chat_id);
CREATE INDEX IF NOT EXISTS idx_phrases_num_users ON phrases(num_users);
"""


def _format_user_display(
    username: str | None,
    first_name: str | None,
    last_name: str | None,
) -> str:
    if username and len(username) > 1:
        return f"@{username}"
    parts = [p for p in (first_name, last_name) if p]
    return " ".join(parts) if parts else "Unknown"


def _looks_like_bot(username: str | None) -> bool:
    return bool(username and username.lower().endswith("bot"))


class Database:
    """SQLite-backed store for bot state."""

    def __init__(self, db_path: Path | str) -> None:
        self.db_path = Path(db_path)
        if str(self.db_path) != ":memory:":
            self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(self.db_path)
        self._conn.row_factory = sqlite3.Row
        self._conn.execute("PRAGMA foreign_keys = ON")
        self._conn.execute("PRAGMA journal_mode = WAL")
        self._conn.executescript(SCHEMA_SQL)
        self._conn.commit()

    def close(self) -> None:
        self._conn.close()

    def __enter__(self) -> Database:
        return self

    def __exit__(self, exc_type: object, exc_val: object, exc_tb: object) -> None:
        self.close()

    # --- Users ---

    def upsert_user(
        self,
        user_id: int,
        username: str | None,
        first_name: str | None,
        last_name: str | None,
        *,
        is_bot: bool = False,
    ) -> None:
        self._conn.execute(
            """
            INSERT INTO users (user_id, username, first_name, last_name, is_bot, updated_at)
            VALUES (?, ?, ?, ?, ?, CURRENT_TIMESTAMP)
            ON CONFLICT(user_id) DO UPDATE SET
                username = excluded.username,
                first_name = excluded.first_name,
                last_name = excluded.last_name,
                is_bot = excluded.is_bot,
                updated_at = CURRENT_TIMESTAMP
            """,
            (user_id, username, first_name, last_name, int(is_bot)),
        )
        self._conn.commit()

    def has_user(self, user_id: int) -> bool:
        row = self._conn.execute(
            "SELECT 1 FROM users WHERE user_id = ?",
            (user_id,),
        ).fetchone()
        return row is not None

    def get_all_user_ids(self, *, include_bots: bool = False) -> list[int]:
        if include_bots:
            rows = self._conn.execute("SELECT user_id FROM users").fetchall()
        else:
            rows = self._conn.execute(
                "SELECT user_id FROM users WHERE is_bot = 0"
            ).fetchall()
        return [int(row["user_id"]) for row in rows]

    def list_users(self, *, include_bots: bool = False) -> list[str]:
        if include_bots:
            rows = self._conn.execute(
                "SELECT username, first_name, last_name FROM users ORDER BY user_id"
            ).fetchall()
        else:
            rows = self._conn.execute(
                "SELECT username, first_name, last_name FROM users "
                "WHERE is_bot = 0 ORDER BY user_id"
            ).fetchall()
        return [
            _format_user_display(r["username"], r["first_name"], r["last_name"])
            for r in rows
        ]

    # --- Chat membership ---

    def has_chat(self, chat_id: int) -> bool:
        row = self._conn.execute(
            "SELECT 1 FROM chat_members WHERE chat_id = ? LIMIT 1",
            (chat_id,),
        ).fetchone()
        return row is not None

    def add_chat_member(self, chat_id: int, user_id: int) -> None:
        self._conn.execute(
            """
            INSERT OR IGNORE INTO chat_members (chat_id, user_id)
            VALUES (?, ?)
            """,
            (chat_id, user_id),
        )
        self._conn.commit()

    def add_chat_members(self, chat_id: int, user_ids: list[int]) -> None:
        self._conn.executemany(
            """
            INSERT OR IGNORE INTO chat_members (chat_id, user_id)
            VALUES (?, ?)
            """,
            [(chat_id, uid) for uid in user_ids],
        )
        self._conn.commit()

    def remove_chat_member(self, chat_id: int, user_id: int) -> None:
        self._conn.execute(
            "DELETE FROM chat_members WHERE chat_id = ? AND user_id = ?",
            (chat_id, user_id),
        )
        self._conn.commit()

    def get_chat_member_ids(
        self,
        chat_id: int,
        *,
        exclude_user_id: int | None = None,
    ) -> list[int]:
        if exclude_user_id is None:
            rows = self._conn.execute(
                """
                SELECT cm.user_id
                FROM chat_members cm
                JOIN users u ON u.user_id = cm.user_id
                WHERE cm.chat_id = ? AND u.is_bot = 0
                """,
                (chat_id,),
            ).fetchall()
        else:
            rows = self._conn.execute(
                """
                SELECT cm.user_id
                FROM chat_members cm
                JOIN users u ON u.user_id = cm.user_id
                WHERE cm.chat_id = ? AND u.is_bot = 0 AND cm.user_id != ?
                """,
                (chat_id, exclude_user_id),
            ).fetchall()
        return [int(row["user_id"]) for row in rows]

    def list_chat_members(self, chat_id: int) -> list[str]:
        rows = self._conn.execute(
            """
            SELECT u.username, u.first_name, u.last_name
            FROM chat_members cm
            JOIN users u ON u.user_id = cm.user_id
            WHERE cm.chat_id = ? AND u.is_bot = 0
            ORDER BY u.user_id
            """,
            (chat_id,),
        ).fetchall()
        return [
            _format_user_display(r["username"], r["first_name"], r["last_name"])
            for r in rows
        ]

    # --- Phrases ---

    def add_phrase(
        self,
        num_users: int,
        template: str,
        *,
        added_by: int | None = None,
    ) -> bool:
        """Insert a phrase template. Returns True if inserted, False if duplicate."""
        cursor = self._conn.execute(
            """
            INSERT OR IGNORE INTO phrases (num_users, template, added_by)
            VALUES (?, ?, ?)
            """,
            (num_users, template, added_by),
        )
        self._conn.commit()
        return cursor.rowcount > 0

    def get_random_phrase(self, num_users: int) -> str | None:
        row = self._conn.execute(
            """
            SELECT template FROM phrases
            WHERE num_users = ?
            ORDER BY RANDOM()
            LIMIT 1
            """,
            (num_users,),
        ).fetchone()
        return str(row["template"]) if row else None

    def count_phrases(self, num_users: int | None = None) -> int:
        if num_users is None:
            row = self._conn.execute("SELECT COUNT(*) AS cnt FROM phrases").fetchone()
        else:
            row = self._conn.execute(
                "SELECT COUNT(*) AS cnt FROM phrases WHERE num_users = ?",
                (num_users,),
            ).fetchone()
        return int(row["cnt"])

    # --- Seeding / Migration ---

    def import_users_json(self, json_path: Path | str) -> int:
        """Import legacy users.json into the users table."""
        path = Path(json_path)
        with path.open("r", encoding="utf-8") as f:
            raw: dict[str, dict[str, str | None]] = json.load(f)

        count = 0
        for raw_id, info in raw.items():
            username = info.get("username")
            self._conn.execute(
                """
                INSERT INTO users (user_id, username, first_name, last_name, is_bot)
                VALUES (?, ?, ?, ?, ?)
                ON CONFLICT(user_id) DO UPDATE SET
                    username = excluded.username,
                    first_name = excluded.first_name,
                    last_name = excluded.last_name,
                    is_bot = excluded.is_bot,
                    updated_at = CURRENT_TIMESTAMP
                """,
                (
                    int(raw_id),
                    username,
                    info.get("first_name"),
                    info.get("last_name"),
                    int(_looks_like_bot(username)),
                ),
            )
            count += 1
        self._conn.commit()
        return count

    def seed_default_phrases(self, phrases_by_count: dict[int, list[str]]) -> int:
        """Seed phrases from a mapping of {num_users: [templates]}."""
        inserted = 0
        for num_users, templates in phrases_by_count.items():
            for template in templates:
                if self.add_phrase(num_users, template):
                    inserted += 1
        return inserted
