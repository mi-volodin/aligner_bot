"""Tests for async Telegram handlers."""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock

from telegram import Chat, User
from telegram.constants import ChatMemberStatus, ChatType
from telegram.error import BadRequest

from aligner_bot.handlers import (
    ALIGN_PATTERN,
    align_message,
    help_command,
    list_chat_users,
    list_users,
    on_chat_member_update,
    on_left_chat_member,
    on_new_chat_members,
    start,
    whatsnew,
)
from aligner_bot.phrases import DEFAULT_PHRASES
from aligner_bot.storage import Database


def _make_context(db: Database, bot: AsyncMock | None = None, changelog: Path | None = None):
    bot_data: dict[str, object] = {"db": db}
    if changelog is not None:
        bot_data["changelog_path"] = changelog
    return SimpleNamespace(bot=bot or AsyncMock(), bot_data=bot_data)


def _make_update(user: User, chat: Chat, *, text: str = ""):
    message = AsyncMock()
    message.text = text
    message.new_chat_members = []
    message.left_chat_member = None
    return SimpleNamespace(
        effective_message=message,
        effective_user=user,
        effective_chat=chat,
        chat_member=None,
    )


def test_align_regex_matches_variants() -> None:
    assert ALIGN_PATTERN.search("хочу выравниться")
    assert ALIGN_PATTERN.search("Давайте ВЫРОВНЯЕМСЯ")
    assert not ALIGN_PATTERN.search("привет коллеги")


async def test_start_and_help() -> None:
    with Database(":memory:") as db:
        user = User(id=1, first_name="Alice", is_bot=False, username="alice")
        chat = Chat(id=1, type=ChatType.PRIVATE)
        update = _make_update(user, chat)
        ctx = _make_context(db)

        await start(update, ctx)
        update.effective_message.reply_text.assert_awaited_once_with("Заступаю на дежурство!")

        update.effective_message.reply_text.reset_mock()
        await help_command(update, ctx)
        assert "ВЫРАВНиваться" in update.effective_message.reply_text.call_args.args[0]


async def test_align_message_in_private_chat() -> None:
    with Database(":memory:") as db:
        user = User(id=1, first_name="Alice", is_bot=False, username="alice")
        chat = Chat(id=1, type=ChatType.PRIVATE)
        update = _make_update(user, chat, text="выравниться")
        ctx = _make_context(db)

        await align_message(update, ctx)
        assert db.has_user(1)
        assert "только в группах" in update.effective_message.reply_text.call_args.args[0]


async def test_align_message_prunes_left_user_and_picks_active() -> None:
    with Database(":memory:") as db:
        db.seed_default_phrases(DEFAULT_PHRASES)
        alice = User(id=1, first_name="Alice", is_bot=False, username="alice")
        left_user = User(id=2, first_name="Gone", is_bot=False, username="gone")
        bob = User(id=3, first_name="Bob", is_bot=False, username="bob")

        for u in (alice, left_user, bob):
            db.upsert_user(u.id, u.username, u.first_name, u.last_name)
        db.add_chat_members(-100, [1, 2, 3])

        bot = AsyncMock()

        async def fake_get_chat_member(chat_id: int, user_id: int):
            if user_id == 2:
                return SimpleNamespace(status=ChatMemberStatus.LEFT, user=left_user)
            return SimpleNamespace(status=ChatMemberStatus.MEMBER, user=bob)

        bot.get_chat_member.side_effect = fake_get_chat_member

        chat = Chat(id=-100, type=ChatType.SUPERGROUP)
        update = _make_update(alice, chat, text="надо выравниться")
        ctx = _make_context(db, bot=bot)

        await align_message(update, ctx)

        reply = update.effective_message.reply_html.call_args.args[0]
        assert "@alice" in reply
        assert "@bob" in reply
        assert "@gone" not in reply


async def test_align_message_falls_back_to_single_user_when_all_others_left() -> None:
    with Database(":memory:") as db:
        db.seed_default_phrases(DEFAULT_PHRASES)
        alice = User(id=1, first_name="Alice", is_bot=False, username="alice")
        db.upsert_user(1, "alice", "Alice", None)
        db.upsert_user(2, "gone", "Gone", None)
        db.add_chat_members(-100, [1, 2])

        bot = AsyncMock()
        bot.get_chat_member.side_effect = BadRequest("User not found")

        chat = Chat(id=-100, type=ChatType.GROUP)
        update = _make_update(alice, chat, text="выравниться")
        ctx = _make_context(db, bot=bot)

        await align_message(update, ctx)

        reply = update.effective_message.reply_html.call_args.args[0]
        assert "@alice" in reply
        assert "{}" not in reply
        assert db.get_chat_member_ids(-100) == [1]


async def test_list_and_list_chat_commands() -> None:
    with Database(":memory:") as db:
        alice = User(id=1, first_name="Alice", is_bot=False, username="alice")
        bob = User(id=2, first_name="Bob", is_bot=False, username="bob")
        chat = Chat(id=-100, type=ChatType.GROUP)

        # Unknown user gets rejected
        update = _make_update(alice, chat)
        ctx = _make_context(db)
        await list_users(update, ctx)
        assert "ещё не знаю" in update.effective_message.reply_text.call_args.args[0]

        db.upsert_user(alice.id, alice.username, alice.first_name, alice.last_name)
        db.upsert_user(bob.id, bob.username, bob.first_name, bob.last_name)
        db.add_chat_members(-100, [1, 2])

        update.effective_message.reply_text.reset_mock()
        await list_users(update, ctx)
        text = update.effective_message.reply_text.call_args.args[0]
        assert "@alice" in text and "@bob" in text

        update.effective_message.reply_text.reset_mock()
        await list_chat_users(update, ctx)
        text = update.effective_message.reply_text.call_args.args[0]
        assert "@alice" in text and "@bob" in text


async def test_member_join_leave_and_chat_member_updates() -> None:
    with Database(":memory:") as db:
        alice = User(id=1, first_name="Alice", is_bot=False, username="alice")
        chat = Chat(id=-100, type=ChatType.SUPERGROUP)
        ctx = _make_context(db)

        join_update = _make_update(alice, chat)
        join_update.effective_message.new_chat_members = [alice]
        await on_new_chat_members(join_update, ctx)
        assert db.get_chat_member_ids(-100) == [1]

        leave_update = _make_update(alice, chat)
        leave_update.effective_message.left_chat_member = alice
        await on_left_chat_member(leave_update, ctx)
        assert db.get_chat_member_ids(-100) == []

        # ChatMemberHandler update: joined then banned
        cm_join: Any = SimpleNamespace(
            chat_member=SimpleNamespace(
                chat=chat,
                new_chat_member=SimpleNamespace(status=ChatMemberStatus.MEMBER, user=alice),
            )
        )
        await on_chat_member_update(cm_join, ctx)
        assert db.get_chat_member_ids(-100) == [1]

        cm_ban: Any = SimpleNamespace(
            chat_member=SimpleNamespace(
                chat=chat,
                new_chat_member=SimpleNamespace(status=ChatMemberStatus.BANNED, user=alice),
            )
        )
        await on_chat_member_update(cm_ban, ctx)
        assert db.get_chat_member_ids(-100) == []


async def test_whatsnew(tmp_path: Path) -> None:
    changelog = tmp_path / "changelog.txt"
    changelog.write_text("<b>0.3</b>\nNew release", encoding="utf-8")

    with Database(":memory:") as db:
        user = User(id=1, first_name="Alice", is_bot=False, username="alice")
        chat = Chat(id=1, type=ChatType.PRIVATE)
        update = _make_update(user, chat)
        ctx = _make_context(db, changelog=changelog)

        await whatsnew(update, ctx)
        update.effective_message.reply_html.assert_awaited_once_with("<b>0.3</b>\nNew release")
