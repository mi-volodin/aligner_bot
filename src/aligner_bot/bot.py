"""Telegram Application setup and runner."""

from __future__ import annotations

import logging

from telegram import Update
from telegram.ext import (
    Application,
    ApplicationBuilder,
    ChatMemberHandler,
    CommandHandler,
    MessageHandler,
    filters,
)

from aligner_bot.config import Config
from aligner_bot.handlers import (
    ALIGN_PATTERN,
    align_message,
    error_handler,
    help_command,
    list_chat_users,
    list_users,
    on_chat_member_update,
    on_left_chat_member,
    on_new_chat_members,
    start,
    whatsnew,
)
from aligner_bot.storage import Database

logger = logging.getLogger(__name__)


def build_application(config: Config, db: Database) -> Application:
    application = ApplicationBuilder().token(config.token).build()
    application.bot_data["db"] = db
    application.bot_data["changelog_path"] = config.changelog_path

    application.add_handler(CommandHandler("start", start))
    application.add_handler(CommandHandler("help", help_command))
    application.add_handler(CommandHandler("list", list_users))
    application.add_handler(CommandHandler("listchat", list_chat_users))
    application.add_handler(CommandHandler("whatsnew", whatsnew))

    application.add_handler(
        MessageHandler(
            filters.TEXT & ~filters.COMMAND & filters.Regex(ALIGN_PATTERN),
            align_message,
        )
    )
    application.add_handler(
        MessageHandler(filters.StatusUpdate.NEW_CHAT_MEMBERS, on_new_chat_members)
    )
    application.add_handler(
        MessageHandler(filters.StatusUpdate.LEFT_CHAT_MEMBER, on_left_chat_member)
    )
    application.add_handler(
        ChatMemberHandler(on_chat_member_update, ChatMemberHandler.CHAT_MEMBER)
    )

    application.add_error_handler(error_handler)
    return application


def run_bot(config: Config) -> None:
    logging.basicConfig(
        format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
        level=getattr(logging, config.log_level, logging.INFO),
    )
    with Database(config.db_path) as db:
        logger.info("Starting Aligner Bot with database at %s", config.db_path)
        application = build_application(config, db)
        application.run_polling(allowed_updates=Update.ALL_TYPES)
