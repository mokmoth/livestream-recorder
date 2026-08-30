#!/bin/bash

set -euo pipefail

PROJECT_ROOT="$(cd "$(dirname "$0")/.." && pwd)"
FFMPEG_SOURCE="${FFMPEG_SRC:-$(command -v ffmpeg || true)}"

if [ -z "$FFMPEG_SOURCE" ]; then
  echo "FFmpeg is required to run this packaging test" >&2
  exit 1
fi

TEST_DIRECTORY=$(mktemp -d "${TMPDIR:-/tmp}/livestream-recorder-ffmpeg.XXXXXX")
trap 'rm -rf "$TEST_DIRECTORY"' EXIT

BUNDLE_DIRECTORY="$TEST_DIRECTORY/sidecar"
"$PROJECT_ROOT/scripts/bundle-ffmpeg.sh" "$FFMPEG_SOURCE" "$BUNDLE_DIRECTORY"

if [ ! -x "$BUNDLE_DIRECTORY/ffmpeg" ]; then
  echo "Bundled FFmpeg is missing or not executable" >&2
  exit 1
fi

dylib_count=$(find "$BUNDLE_DIRECTORY" -maxdepth 1 -type f -name '*.dylib' | wc -l | tr -d ' ')
if [ "$dylib_count" -eq 0 ]; then
  echo "Expected FFmpeg to have at least one bundled dylib" >&2
  exit 1
fi

"$BUNDLE_DIRECTORY/ffmpeg" -hide_banner -version >/dev/null
echo "FFmpeg packaging test passed with $dylib_count bundled dylibs"
