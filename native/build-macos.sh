#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")"
ROOT_DIR="$(cd .. && pwd)"

if [ "$(uname -s)" != "Darwin" ]; then
  echo "build-macos.sh must run on macOS (Darwin)."
  exit 1
fi

if command -v node >/dev/null 2>&1; then
  if [ ! -d "frontend/node_modules" ]; then
    (cd ../zeroscript-extension/ui && npm install --no-save esbuild react react-dom motion "@tauri-apps/api")
    export ZS_NODE_MODULES="$(cd ../zeroscript-extension/ui/node_modules && pwd)"
  fi
  node build-original-ui.mjs
fi

cargo tauri build --config tauri.macos.conf.json "$@"

APP_SRC="$(find target/release/bundle/macos -maxdepth 1 -name '*.app' | head -n1 || true)"
if [ -n "$APP_SRC" ]; then
  rm -rf "$ROOT_DIR/ZeroScript.app"
  cp -R "$APP_SRC" "$ROOT_DIR/ZeroScript.app"
  echo "Updated native macOS app: $ROOT_DIR/ZeroScript.app"
fi
