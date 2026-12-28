#!/usr/bin/env bash
# Sync can hold its tunnel independently of an app-selector-owned OpenCode server.
set -euo pipefail
ROOT=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)
# V2 protects /api/info with Basic auth. V1 has a public JSON health route.
if [[ $(curl -s --max-time 2 -o /dev/null -w '%{http_code}' http://127.0.0.1:4096/api/info) == 401 ]] ||
   curl -fs --max-time 2 http://127.0.0.1:4096/global/health | grep -q '"healthy":true'; then
    echo 'OpenCode already running; keeping Sync tunnel open.'
    exec sleep infinity
fi
# External search is opt-in per host. Only OpenCode inherits this Python environment.
if [[ -f "${XDG_CONFIG_HOME:-$HOME/.config}/llm-sandbox/enable-exa" ]]; then
    export OPENCODE_ENABLE_EXA="${OPENCODE_ENABLE_EXA:-1}"
fi
web_env="${XDG_DATA_HOME:-$HOME/.local/share}/llm-sandbox/opencode-web"
if [[ -x "$web_env/bin/python3" ]]; then
    export VIRTUAL_ENV="$web_env"
    export PATH="$web_env/bin:$PATH"
fi
exec python3 "$ROOT/scripts/opencode-local.py"
