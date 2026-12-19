"""Async Telegram handlers for Aligner Bot."""

from __future__ import annotations

import logging
import random
import re
from pathlib import Path

from telegram import Bot, Update, User
from telegram.constants import ChatMemberStatus, ChatType
from telegram.error import BadRequest, TelegramError
from telegram.ext import ContextTypes

from aligner_bot.phrases import format_phrase
from aligner_bot.storage import Database

logger = logging.getLogger(__name__)

ALIGN_PATTERN = re.compile(r"выр[ао]вн", re.IGNORECASE)

INACTIVE_MEMBER_STATUSES = {
    ChatMemberStatus.LEFT,
    ChatMemberStatus.BANNED,
}


def get_db(context: ContextTypes.DEFAULT_TYPE) -> Database:
    return context.bot_data["db"]


def get_mention(user: User) -> str:
    if user.username:
        return user.mention_html(name=f"@{user.username}")
    return user.mention_html()


def _record_user(db: Database, user: User, chat_id: int | None = None) -> None:
    db.upsert_user(
        user_id=user.id,
        username=user.username,
        first_name=user.first_name,
        last_name=user.last_name,
        is_bot=user.is_bot,
    )
    if chat_id is not None and not user.is_bot:
        db.add_chat_member(chat_id, user.id)


async def scan_chat(bot: Bot, db: Database, chat_id: int) -> list[int]:
    """Check known users against a chat and persist active members."""
    active_ids: list[int] = []
    for user_id in db.get_all_user_ids():
        try:
            member = await bot.get_chat_member(chat_id, user_id)
            if member.status not in INACTIVE_MEMBER_STATUSES:
                active_ids.append(user_id)
        except TelegramError:
            continue
    if active_ids:
        db.add_chat_members(chat_id, active_ids)
    return active_ids


async def pick_active_chat_member(
    bot: Bot,
    db: Database,
    chat_id: int,
    exclude_user_id: int,
) -> User | None:
    """Pick a random user who is verified to still be in the chat.

    Prunes any candidate who has left or been banned.
    """
    candidates = db.get_chat_member_ids(chat_id, exclude_user_id=exclude_user_id)
    random.shuffle(candidates)

    for candidate_id in candidates:
        try:
            member = await bot.get_chat_member(chat_id, candidate_id)
        except BadRequest:
            logger.info("Removing unreachable user %s from chat %s", candidate_id, chat_id)
            db.remove_chat_member(chat_id, candidate_id)
            continue
        except TelegramError as exc:
            logger.warning("Failed to verify member %s in chat %s: %s", candidate_id, chat_id, exc)
            continue

        if member.status in INACTIVE_MEMBER_STATUSES or member.user.is_bot:
            logger.info(
                "Removing inactive/bot user %s (status=%s) from chat %s",
                candidate_id,
                member.status,
                chat_id,
            )
            db.remove_chat_member(chat_id, candidate_id)
            continue

        _record_user(db, member.user, chat_id=chat_id)
        return member.user

    return None


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not update.effective_message:
        return
    await update.effective_message.reply_text("Заступаю на дежурство!")


async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not update.effective_message:
        return
    await update.effective_message.reply_text(
        "Да всё просто.\n"
        "Если вдруг увижу, что кто-то хочет ВЫРАВНиваться"
        " или что-то подобное - я сразу реагирую и помогаю"
        " достичь этой цели.\n"
    )


async def align_message(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    message = update.effective_message
    user = update.effective_user
    chat = update.effective_chat
    if not message or not user or not chat:
        return

    db = get_db(context)

    if chat.type == ChatType.PRIVATE:
        _record_user(db, user)
        await message.reply_text(
            "Прости, братан, я умею выравнивать только в группах.\n"
            "Добавь меня, если хочешь куда-нибудь."
        )
        return

    if not db.has_chat(chat.id):
        await scan_chat(context.bot, db, chat.id)

    _record_user(db, user, chat_id=chat.id)
    user_mention = get_mention(user)

    partner = await pick_active_chat_member(context.bot, db, chat.id, exclude_user_id=user.id)
    if partner is None:
        template = db.get_random_phrase(1)
        await message.reply_html(format_phrase(template, user_mention))
        return

    partner_mention = get_mention(partner)
    template = db.get_random_phrase(2)
    await message.reply_html(format_phrase(template, user_mention, partner_mention))


async def list_users(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    message = update.effective_message
    user = update.effective_user
    if not message or not user:
        return

    db = get_db(context)
    if db.has_user(user.id):
        users = db.list_users()
        await message.reply_text(
            "Я сейчас умею выравнивать вот этих людей\n" + "\n".join(users)
        )
    else:
        await message.reply_text("Братан, я тебя ещё не знаю. Попроси повыравниваться.")


async def list_chat_users(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    message = update.effective_message
    user = update.effective_user
    chat = update.effective_chat
    if not message or not user or not chat:
        return

    db = get_db(context)
    if not db.has_user(user.id):
        await message.reply_text("Братан, я тебя ещё не знаю. Попроси повыравниваться.")
        return

    if not db.has_chat(chat.id):
        await scan_chat(context.bot, db, chat.id)

    members = db.list_chat_members(chat.id)
    await message.reply_text(
        "Я сейчас умею выравнивать вот этих людей в этом чате\n" + "\n".join(members)
    )


async def whatsnew(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    message = update.effective_message
    if not message:
        return

    changelog_path: Path = context.bot_data.get("changelog_path", Path("changelog.txt"))
    if not changelog_path.exists():
        await message.reply_text("Список изменений пока пуст.")
        return

    log = changelog_path.read_text(encoding="utf-8")
    await message.reply_html(log)


async def on_new_chat_members(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    message = update.effective_message
    chat = update.effective_chat
    if not message or not chat or not message.new_chat_members:
        return

    db = get_db(context)
    for member in message.new_chat_members:
        _record_user(db, member, chat_id=chat.id)


async def on_left_chat_member(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    message = update.effective_message
    chat = update.effective_chat
    if not message or not chat or not message.left_chat_member:
        return

    db = get_db(context)
    db.remove_chat_member(chat.id, message.left_chat_member.id)


async def on_chat_member_update(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    chat_member = update.chat_member
    if not chat_member:
        return

    db = get_db(context)
    chat_id = chat_member.chat.id
    new_member = chat_member.new_chat_member
    user = new_member.user

    if new_member.status in INACTIVE_MEMBER_STATUSES:
        db.remove_chat_member(chat_id, user.id)
    else:
        _record_user(db, user, chat_id=chat_id)


async def error_handler(update: object, context: ContextTypes.DEFAULT_TYPE) -> None:
    logger.error("Update %s caused error: %s", update, context.error, exc_info=context.error)
