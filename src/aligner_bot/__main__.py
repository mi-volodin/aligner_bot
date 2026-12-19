"""CLI entrypoint for aligner-bot."""

from __future__ import annotations

import argparse
from pathlib import Path

from aligner_bot.bot import run_bot
from aligner_bot.config import Config
from aligner_bot.phrases import DEFAULT_PHRASES
from aligner_bot.storage import Database


def _cmd_init_db(db_path: Path, users_json: Path | None) -> None:
    with Database(db_path) as db:
        users_imported = 0
        if users_json and users_json.exists():
            users_imported = db.import_users_json(users_json)
        phrases_seeded = db.seed_default_phrases(DEFAULT_PHRASES)
        print(
            f"Initialized {db_path}: "
            f"{users_imported} users imported, {phrases_seeded} phrases added "
            f"({db.count_phrases()} total phrases)."
        )


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="aligner-bot", description="Aligner Telegram bot")
    subparsers = parser.add_subparsers(dest="command")

    init_parser = subparsers.add_parser(
        "init-db",
        help="Initialize SQLite database from users.json and default phrases",
    )
    init_parser.add_argument(
        "--db",
        type=Path,
        default=Path("data/aligner.db"),
        help="Path to SQLite database (default: data/aligner.db)",
    )
    init_parser.add_argument(
        "--users-json",
        type=Path,
        default=Path("users.json"),
        help="Path to legacy users.json file (default: users.json)",
    )

    args = parser.parse_args(argv)
    if args.command == "init-db":
        _cmd_init_db(args.db, args.users_json)
        return

    config = Config.from_env()
    run_bot(config)


if __name__ == "__main__":
    main()
