#!/usr/bin/env bash
#
# One-command installer + launcher for the Pocket Options Telegram bot.
#
#   bash bootstrap.sh <TOKEN>
#
# Clone/pull, create a virtualenv, install dependencies, save the token,
# capture your Telegram ID, then start the bot. Works from any directory.
#
set -euo pipefail

REPO_URL="https://github.com/EliahMadziba-glitch/Olymptrade.git"
BRANCH="arena/9ef63907-olymptrade"
DIR="${OLYMPTRADE_DIR:-$HOME/Olymptrade}"
CHECK_ONLY=0

TOKEN=""
for arg in "$@"; do
  case "$arg" in
    --check) CHECK_ONLY=1 ;;
    *) TOKEN="$arg" ;;
  esac
done

info()  { printf '\033[1;36m▸ %s\033[0m\n' "$*"; }
ok()    { printf '\033[1;32m✅ %s\033[0m\n' "$*"; }
warn()  { printf '\033[1;33m⚠️  %s\033[0m\n' "$*"; }
die()   { printf '\033[1;31m❌ %s\033[0m\n' "$*" >&2; exit 1; }

if [ "$CHECK_ONLY" -eq 0 ] && [ -z "$TOKEN" ]; then
  read -rp "Paste your bot token from @BotFather: " TOKEN
fi

# --- 1. Get the code ---------------------------------------------------------
if [ -f bot.py ] && [ -f requirements.txt ]; then
  info "Using the existing checkout at $(pwd)"
elif [ -d "$DIR/.git" ]; then
  info "Updating existing install in $DIR"
  cd "$DIR"
  git fetch --quiet origin "$BRANCH" && git reset --hard --quiet "origin/$BRANCH"
else
  command -v git >/dev/null || die "git is not installed. Install git and retry."
  info "Cloning into $DIR"
  git clone --quiet --branch "$BRANCH" "$REPO_URL" "$DIR"
  cd "$DIR"
fi

# --- 2. Python environment ---------------------------------------------------
command -v python3 >/dev/null || die "python3 is not installed."
if [ ! -d .venv ]; then
  info "Creating virtual environment"
  python3 -m venv .venv
fi
# shellcheck disable=SC1091
source .venv/bin/activate

info "Installing dependencies (about 30s)"
python -m pip install --quiet --upgrade pip
python -m pip install --quiet -r requirements.txt
ok "Dependencies installed"

if [ "$CHECK_ONLY" -eq 1 ]; then
  ok "Check finished — everything needed is installed."
  echo "   Run: bash bootstrap.sh <TOKEN>"
  exit 0
fi

# --- 3. Configure + capture Telegram ID --------------------------------------
python setup_bot.py --token "$TOKEN"

# --- 4. Launch ---------------------------------------------------------------
echo
ok "Starting the bot — leave this window open."
echo "   In Telegram: /connect  →  /run  →  /status"
echo "   Press Ctrl+C to stop."
echo
exec python bot.py
