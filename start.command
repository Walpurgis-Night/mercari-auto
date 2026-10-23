#!/bin/zsh
cd "$(dirname "$0")"
export PATH="/opt/homebrew/bin:$PATH"
pause() { read -k1 "?${1:-何かキーを押すと閉じます}"; echo; }
# メルカリ自動出品を起動（Windows の start.bat の代わり）
# APIキーは PC 全体には入れず、このフォルダの .env（ANTHROPIC_API_KEY=...）から、このアプリにだけ渡す
if [ -f .env ]; then set -a; source ./.env; set +a; fi
.venv/bin/python -m mercari_auto || pause
