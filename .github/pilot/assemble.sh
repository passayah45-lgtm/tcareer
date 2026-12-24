#!/usr/bin/env bash
# Disposable index only. Fetch exact published trees, not moving PR refs.
set -euo pipefail
umask 077
root=$(git rev-parse --show-toplevel)
cd "$root"
base=54c26810827fe261f1564bea0ae051e7c4b46458
login=d7dd5fb87e9b6a0d8dd70818b49103428eff692a
founder=f9f3e1fee5ecf02ab8d556a0efc000c653897c6c
pricing=6a4fdc579305fcbf915b701f32a0cb53c6387e27
work=$(mktemp -d)
trap 'rm -rf -- "$work"' EXIT
git fetch --no-tags --depth=1 https://github.com/passayah45-lgtm/tcareer.git "$base" "$login" "$founder" "$pricing"
export GIT_INDEX_FILE="$work/index"
git read-tree "$base"
for head in "$login" "$founder" "$pricing"; do
  git diff --binary "$base" "$head" | git apply --cached --3way
done
tree=$(git write-tree)
unset GIT_INDEX_FILE
echo "Combined review tree: $tree"
if [[ "$1" = backend && "${GITHUB_ACTIONS:-}" = true ]]; then
  git archive "$tree" backend frontend | tar -x -C "$work"
  cd "$work/backend"
  cp "$root/.github/pilot/test_registration_boundary.py" apps/users/tests/
  python -m pip install -q -r requirements/development.txt
  python manage.py makemigrations --check --dry-run
  cd "$work/frontend"
  export NEXT_TELEMETRY_DISABLED=1 NEXT_PUBLIC_SAME_ORIGIN_API=1
  # Synthetic GIS identifier only; Playwright intercepts the Google script and all API calls.
  export NEXT_PUBLIC_GOOGLE_CLIENT_ID="123456789-isolated.apps.googleusercontent.com"
  npm ci --no-audit --no-fund
  npm run build
  cp -R public .next/standalone/
  cp -R .next/static .next/standalone/.next/
  export TEST_LOCAL_ORIGIN=http://127.0.0.1:3518
  HOSTNAME=127.0.0.1 PORT=3518 node .next/standalone/server.js &
  server=$!
  trap 'kill "$server" 2>/dev/null || true; rm -rf -- "$work"' EXIT
  curl --retry 10 --retry-connrefused --retry-delay 1 --max-time 8 -fsS "$TEST_LOCAL_ORIGIN/login" -o /dev/null
  cd "$work/backend"
  TCAREER_GOOGLE_BROWSER=1 python -m pytest -q -rs apps/users/tests/{test_founder_operations,test_google_onboarding,test_registration_boundary}.py
  exit
fi
[[ "$1" = browser || "$1" = preview ]]
# Build from a narrow allowlist. No real login page, credentials, API client or local env files.
auth='frontend/src/app/(auth)'
git archive "$tree" frontend/package{,-lock}.json frontend/{tsconfig.json,tailwind.config.ts,postcss.config.js} \
  frontend/public/brand/tcareer.png frontend/src/app/globals.css \
  frontend/src/components/shared/{Brand.tsx,Brand.module.css,FieldMark.tsx} \
  frontend/src/components/english/CommissionPreview.{tsx,module.css} \
  "$auth"/{RegistrationRoles.tsx,auth.module.css} \
  "$auth"/login/{AnimatedTCareerLogo.tsx,AnimatedTCareerLogo.module.css,GoogleRoleDialog.tsx} | tar -x -C "$work"
cp "$root"/.github/pilot/{layout.tsx,page.tsx} "$work/frontend/src/app/"
cp "$root"/.github/pilot/{next.config.js,check.mjs,serve.py} "$work/frontend/"
mkdir -p "$work/frontend/src/lib/api"
git show "$tree:frontend/src/lib/api/auth.api.ts" | grep -q 'export type GoogleRole'
cp "$root/.github/pilot/roles.d.ts" "$work/frontend/src/lib/api/auth.api.d.ts"
cd "$work/frontend"
export NEXT_TELEMETRY_DISABLED=1
npm ci --ignore-scripts --no-fund --no-audit
./node_modules/.bin/next build
if [[ "$1" = browser ]]; then
  python3 serve.py &
  server=$!
  trap 'kill "$server" 2>/dev/null || true; rm -rf -- "$work"' EXIT
  node check.mjs
else
  [[ "${CODESPACES:-}" == true && -n "${CODESPACE_NAME:-}" ]]
  gh codespace ports visibility 4301:private -c "$CODESPACE_NAME"
  echo "Private preview (30 minutes): https://$CODESPACE_NAME-4301.app.github.dev"
  timeout 1800 python3 serve.py
fi
