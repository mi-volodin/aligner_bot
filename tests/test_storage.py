"""Tests for SQLite storage layer."""

from __future__ import annotations

import json
from pathlib import Path

from aligner_bot.phrases import DEFAULT_PHRASES
from aligner_bot.storage import Database


def test_upsert_and_list_users() -> None:
    with Database(":memory:") as db:
        db.upsert_user(1, "alice", "Alice", "Smith")
        db.upsert_user(2, None, "Bob", "Jones")
        db.upsert_user(3, "helper_bot", "Helper", None, is_bot=True)

        assert db.has_user(1)
        assert not db.has_user(999)
        assert db.list_users() == ["@alice", "Bob Jones"]
        assert db.get_all_user_ids() == [1, 2]
        assert db.get_all_user_ids(include_bots=True) == [1, 2, 3]

        # Updating username refreshes stored record
        db.upsert_user(1, "alice_new", "Alice", "Smith")
        assert db.list_users() == ["@alice_new", "Bob Jones"]


def test_chat_membership_lifecycle() -> None:
    with Database(":memory:") as db:
        db.upsert_user(1, "alice", "Alice", None)
        db.upsert_user(2, "bob", "Bob", None)
        db.upsert_user(3, "some_bot", "Bot", None, is_bot=True)

        assert not db.has_chat(-100)
        db.add_chat_members(-100, [1, 2, 3])
        assert db.has_chat(-100)
        assert db.get_chat_member_ids(-100) == [1, 2]
        assert db.get_chat_member_ids(-100, exclude_user_id=1) == [2]
        assert db.list_chat_members(-100) == ["@alice", "@bob"]

        db.remove_chat_member(-100, 2)
        assert db.get_chat_member_ids(-100, exclude_user_id=1) == []


def test_phrases_seeding_and_lookup() -> None:
    with Database(":memory:") as db:
        inserted = db.seed_default_phrases(DEFAULT_PHRASES)
        expected = len(DEFAULT_PHRASES[1]) + len(DEFAULT_PHRASES[2])
        assert inserted == expected
        assert db.count_phrases() == expected

        # Idempotent re-seeding
        assert db.seed_default_phrases(DEFAULT_PHRASES) == 0

        assert db.get_random_phrase(2) in DEFAULT_PHRASES[2]
        assert db.get_random_phrase(1) in DEFAULT_PHRASES[1]
        assert db.get_random_phrase(99) is None


def test_import_users_json(tmp_path: Path) -> None:
    legacy = {
        "10": {"username": "alice", "first_name": "Alice", "last_name": "A"},
        "20": {"username": "PollBot", "first_name": "PollBot", "last_name": None},
        "30": {"username": None, "first_name": "Ivan", "last_name": "Petrov"},
    }
    json_file = tmp_path / "users.json"
    json_file.write_text(json.dumps(legacy), encoding="utf-8")

    with Database(tmp_path / "test.db") as db:
        count = db.import_users_json(json_file)
        assert count == 3
        # Bot is detected and excluded from normal listings
        assert db.list_users() == ["@alice", "Ivan Petrov"]
        assert db.get_all_user_ids(include_bots=True) == [10, 20, 30]
