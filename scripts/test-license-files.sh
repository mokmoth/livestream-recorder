#!/bin/bash

set -euo pipefail

PROJECT_ROOT="$(cd "$(dirname "$0")/.." && pwd)"
VALIDATOR="$PROJECT_ROOT/scripts/validate-license-files.py"

python3 "$VALIDATOR" "$PROJECT_ROOT/LICENSES" >/dev/null

TEST_DIRECTORY=$(mktemp -d "${TMPDIR:-/tmp}/livestream-recorder-licenses.XXXXXX")
trap 'rm -rf "$TEST_DIRECTORY"' EXIT
cp "$PROJECT_ROOT/LICENSES/dav1d-BSD-2-Clause.txt" "$TEST_DIRECTORY/good-license.txt"
printf '%s\n' '<!doctype html><html><head><title>Making sure you are not a bot!</title></head><body>Anubis challenge</body></html>' > "$TEST_DIRECTORY/fake-license.txt"

if python3 "$VALIDATOR" "$TEST_DIRECTORY" >/dev/null 2>&1; then
  echo "Expected HTML challenge content to fail license validation" >&2
  exit 1
fi

echo "License validation test passed"
