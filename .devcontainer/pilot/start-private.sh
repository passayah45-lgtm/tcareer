#!/usr/bin/env bash
set -euo pipefail
[[ "${CODESPACES:-}" == true && -n "${CODESPACE_NAME:-}" ]]
[[ "$(git branch --show-current)" == codex/cloud-pilot-acceptance ]]
origin=$(git remote get-url origin)
[[ "${origin%.git}" == https://github.com/passayah45-lgtm/tcareer ]]
cd "$(git rev-parse --show-toplevel)"
[[ -z "$(git status --porcelain -- .github/pilot .devcontainer/pilot)" ]]
exec 9>"$HOME/.tcareer-pilot.lock"
flock -n 9 || exit 0
gh codespace ports visibility 4301:private -c "$CODESPACE_NAME"
bash .github/pilot/assemble.sh preview
