#!/usr/bin/env bash
# Tüm kontroller: backend pytest + frontend tsc + vitest + vite build.  Kullanım: ./scripts/check.sh
set -euo pipefail
root="$(cd "$(dirname "$0")/.." && pwd)"
echo "== backend: pytest";     (cd "$root/backend"  && python -m pytest -q)
echo "== frontend: tsc";       (cd "$root/frontend" && npm run typecheck)
echo "== frontend: vitest";    (cd "$root/frontend" && npm test)
echo "== frontend: vite build"; (cd "$root/frontend" && npm run build)
echo "Tüm kontroller geçti."
