# Aligner Bot

Telegram bot that listens for messages matching `выр[ао]вн` in group chats and replies with a corporate alignment phrase tagging the sender and another active chat member.

## Local Development (`uv`)

```bash
# Install dependencies
uv sync

# Initialize SQLite database from legacy users.json and default phrases
uv run aligner-bot init-db

# Run the bot locally
TELEGRAM_BOT_TOKEN="your-token" uv run aligner-bot

# Run tests and linter
uv run pytest
uv run ruff check src tests
```

---

## Automated Deployment (GitHub Actions + GHCR + Ubuntu)

Secrets (`TELEGRAM_BOT_TOKEN`) and runtime data (`data/aligner.db`) **never** go into the Docker image or GitHub. They live only on your Ubuntu host under a dedicated non-root user.

### 1. Generate a Dedicated Deploy SSH Key (on your Mac)

```bash
ssh-keygen -t ed25519 -f ~/.ssh/aligner_deploy -N "" -C "github-actions-aligner-bot"
```

This creates:
- `~/.ssh/aligner_deploy` — private key (add to GitHub Secrets as `SSH_PRIVATE_KEY`)
- `~/.ssh/aligner_deploy.pub` — public key (paste into the host setup script below)

### 2. Prepare the Ubuntu Host

#### Option A: Interactive Setup Script (Recommended)
Copy `scripts/setup-host.sh` to your Ubuntu server and run it with `sudo`:

```bash
scp scripts/setup-host.sh user@your-server-ip:/tmp/setup-host.sh
ssh -t user@your-server-ip 'sudo bash /tmp/setup-host.sh && rm /tmp/setup-host.sh'
```

The script will interactively prompt you for:
- Non-root username (default: `aligner`)
- `TELEGRAM_BOT_TOKEN`
- `LOG_LEVEL` (default: `INFO`)
- Your `aligner_deploy.pub` public SSH key

It installs Docker if missing, creates the non-root user in the `docker` group, configures `~/.ssh/authorized_keys` (`chmod 600`), and creates `~/aligner_bot/.env` (`chmod 600`), `~/aligner_bot/compose.yaml`, and `~/aligner_bot/data/`.

#### Option B: Manual Setup
```bash
sudo adduser --disabled-password --gecos "" aligner
sudo usermod -aG docker aligner

# Add aligner_deploy.pub to /home/aligner/.ssh/authorized_keys (chmod 600)
# Create /home/aligner/aligner_bot/.env (chmod 600) with TELEGRAM_BOT_TOKEN=...
# Copy compose.yaml to /home/aligner/aligner_bot/compose.yaml
```

### 3. Upload the Initial SQLite Database

```bash
scp -i ~/.ssh/aligner_deploy data/aligner.db aligner@your-server-ip:~/aligner_bot/data/aligner.db
```

### 4. Configure GitHub Repository Settings

1. **Branch protection (`main`):**
   - Go to **Settings → Branches → Add branch protection rule** for `main`.
   - Enable **Require a pull request before merging**.
2. **PR CI approval (`ci` environment):**
   - Go to **Settings → Environments → `ci`** (create if needed) and add yourself under **Required reviewers** so PR builds wait for your approval.
3. **Actions Secrets** (**Settings → Secrets and variables → Actions**):
   - `SSH_HOST` — your Ubuntu server IP or domain
   - `SSH_USER` — non-root username (e.g. `aligner`)
   - `SSH_PRIVATE_KEY` — full contents of `~/.ssh/aligner_deploy`
   - `SSH_PORT` — *(optional)* SSH port, defaults to `22`

### 5. Trigger a Release & Deploy

Releases and deploys only run from commits on `main`:

- **Via release tag:**
  ```bash
  git checkout main && git pull
  git tag v0.3.0
  git push origin v0.3.0
  ```
- **Manually:** Go to **Actions → Release & Deploy → Run workflow** (with branch `main`).

The workflow runs tests, builds the `linux/amd64` image, pushes it to `ghcr.io/mi-volodin/aligner_bot:latest` (pruning old versions to keep the last 5), and SSHes into your Ubuntu host to run `docker compose pull && docker compose up -d`.
