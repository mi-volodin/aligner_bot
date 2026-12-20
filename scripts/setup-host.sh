#!/usr/bin/env bash
set -euo pipefail

# Interactive host setup script for Aligner Bot on Ubuntu.
# Run as root or with sudo: sudo bash scripts/setup-host.sh

if [[ "${EUID}" -ne 0 ]]; then
  echo "Please run this script with sudo: sudo bash $0"
  exit 1
fi

echo "=== Aligner Bot Ubuntu Host Setup ==="
echo

read -r -p "Non-root username to run the bot [aligner]: " BOT_USER
BOT_USER="${BOT_USER:-aligner}"

read -r -s -p "Telegram Bot Token (from @BotFather): " TELEGRAM_BOT_TOKEN
echo
if [[ -z "${TELEGRAM_BOT_TOKEN}" ]]; then
  echo "Error: TELEGRAM_BOT_TOKEN cannot be empty."
  exit 1
fi

read -r -p "Log level [INFO]: " LOG_LEVEL
LOG_LEVEL="${LOG_LEVEL:-INFO}"

read -r -p "GitHub repository (owner/repo) [mi-volodin/aligner_bot]: " GH_REPO
GH_REPO="${GH_REPO:-mi-volodin/aligner_bot}"
GH_REPO_LOWER="$(echo "${GH_REPO}" | tr '[:upper:]' '[:lower:]')"

echo "Paste the PUBLIC SSH key (aligner_deploy.pub) for GitHub Actions deploy:"
read -r SSH_PUB_KEY
if [[ -z "${SSH_PUB_KEY}" ]]; then
  echo "Error: Public SSH key cannot be empty."
  exit 1
fi

# 1. Ensure Docker is installed
if ! command -v docker >/dev/null 2>&1; then
  echo
  echo "Docker not found. Installing Docker..."
  curl -fsSL https://get.docker.com | sh
fi

# 2. Create non-root user and add to docker group
if ! id -u "${BOT_USER}" >/dev/null 2>&1; then
  echo "Creating user '${BOT_USER}'..."
  adduser --disabled-password --gecos "" "${BOT_USER}"
fi
usermod -aG docker "${BOT_USER}"

HOME_DIR="$(eval echo "~${BOT_USER}")"
APP_DIR="${HOME_DIR}/aligner_bot"

# 3. Configure SSH authorized_keys
install -d -m 700 -o "${BOT_USER}" -g "${BOT_USER}" "${HOME_DIR}/.ssh"
AUTH_KEYS="${HOME_DIR}/.ssh/authorized_keys"
touch "${AUTH_KEYS}"
if ! grep -qxF "${SSH_PUB_KEY}" "${AUTH_KEYS}"; then
  echo "${SSH_PUB_KEY}" >> "${AUTH_KEYS}"
fi
chown "${BOT_USER}:${BOT_USER}" "${AUTH_KEYS}"
chmod 600 "${AUTH_KEYS}"

# 4. Create app directory, .env, and compose.yaml
install -d -m 750 -o "${BOT_USER}" -g "${BOT_USER}" "${APP_DIR}" "${APP_DIR}/data"

cat > "${APP_DIR}/.env" <<EOF
TELEGRAM_BOT_TOKEN=${TELEGRAM_BOT_TOKEN}
DB_PATH=/app/data/aligner.db
CHANGELOG_PATH=/app/changelog.txt
LOG_LEVEL=${LOG_LEVEL}
EOF
chown "${BOT_USER}:${BOT_USER}" "${APP_DIR}/.env"
chmod 600 "${APP_DIR}/.env"

cat > "${APP_DIR}/compose.yaml" <<EOF
services:
  aligner-bot:
    image: ghcr.io/${GH_REPO_LOWER}:latest
    container_name: aligner-bot
    restart: unless-stopped
    env_file:
      - .env
    volumes:
      - ./data:/app/data
EOF
chown "${BOT_USER}:${BOT_USER}" "${APP_DIR}/compose.yaml"
chmod 644 "${APP_DIR}/compose.yaml"

echo
echo "=== Setup complete! ==="
echo "App directory : ${APP_DIR}"
echo "Env file      : ${APP_DIR}/.env (mode 600, owned by ${BOT_USER})"
echo "Data directory: ${APP_DIR}/data"
echo
echo "Next steps:"
echo "  1. Copy your initialized SQLite DB from your local machine:"
echo "     scp data/aligner.db ${BOT_USER}@<your-server-ip>:${APP_DIR}/data/aligner.db"
echo "  2. Trigger a release tag (e.g. git tag v0.3.0 && git push origin v0.3.0) or run 'Release & Deploy' in GitHub Actions."
