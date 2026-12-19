# Aligner Bot

Telegram bot that listens for messages matching `выр[ао]вн` in group chats and replies with a corporate alignment phrase tagging the sender and another active chat member.

## Local Development (`uv`)

```bash
# Install dependencies
uv sync

# Initialize SQLite database from legacy users.json and default phrases
uv run aligner-bot init-db

# Run the bot
TELEGRAM_BOT_TOKEN="your-token" uv run aligner-bot

# Run tests and linter
uv run pytest
uv run ruff check .
```

## Running on Ubuntu with Docker

1. Copy `.env.example` to `.env` and set `TELEGRAM_BOT_TOKEN`.
2. Make sure `data/aligner.db` is initialized (`uv run aligner-bot init-db` or copy it to `./data/aligner.db`).
3. Start with Docker Compose (auto-restarts on crash/reboot):

```bash
docker compose up -d --build
```

Or without Compose:

```bash
docker build -t aligner-bot .
docker run -d \
  --name aligner-bot \
  --restart unless-stopped \
  --env-file .env \
  -v "$(pwd)/data:/app/data" \
  aligner-bot
```
