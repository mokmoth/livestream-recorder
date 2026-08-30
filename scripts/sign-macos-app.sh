#!/bin/bash
# Sign Mach-O files explicitly before sealing the app. codesign --deep treats
# some PyInstaller metadata directories as nested bundles and fails on them.

set -euo pipefail

if [ "$#" -ne 1 ]; then
  echo "Usage: $0 <application.app>" >&2
  exit 2
fi

APP_BUNDLE="$1"
SIGNING_IDENTITY="${CODESIGN_IDENTITY:--}"
SIDECAR_BUILD="$APP_BUNDLE/Contents/Resources/sidecar-build"
SIDECAR_WRAPPER="$APP_BUNDLE/Contents/MacOS/sidecar"

run_codesign() {
  local codesign_output
  if ! codesign_output=$(codesign "$@" 2>&1); then
    echo "$codesign_output" >&2
    return 1
  fi
}

if [ ! -d "$APP_BUNDLE/Contents" ]; then
  echo "Application bundle not found: $APP_BUNDLE" >&2
  exit 1
fi

if [ ! -d "$SIDECAR_BUILD" ]; then
  echo "Packaged sidecar directory not found: $SIDECAR_BUILD" >&2
  exit 1
fi

if [ ! -x "$SIDECAR_WRAPPER" ]; then
  echo "Tauri sidecar wrapper not found: $SIDECAR_WRAPPER" >&2
  exit 1
fi

signed_count=0
while IFS= read -r -d '' nested_file; do
  if [[ "$(file -b "$nested_file")" == *Mach-O* ]]; then
    run_codesign --force --sign "$SIGNING_IDENTITY" "$nested_file"
    signed_count=$((signed_count + 1))
  fi
done < <(find "$SIDECAR_BUILD" -type f -print0)

run_codesign --force --sign "$SIGNING_IDENTITY" "$SIDECAR_WRAPPER"
run_codesign --force --sign "$SIGNING_IDENTITY" "$APP_BUNDLE"

while IFS= read -r -d '' nested_file; do
  if [[ "$(file -b "$nested_file")" == *Mach-O* ]]; then
    run_codesign --verify --strict "$nested_file"
  fi
done < <(find "$SIDECAR_BUILD" -type f -print0)

run_codesign --verify --strict "$SIDECAR_WRAPPER"
run_codesign --verify --strict "$APP_BUNDLE"
echo "  Signed and verified the wrapper plus $signed_count packaged Mach-O files"
