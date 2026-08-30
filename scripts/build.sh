#!/bin/bash
# Build script for LiveStream Recorder
# Produces: .app, .dmg, and .zip

set -euo pipefail
PROJECT_ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$PROJECT_ROOT"

echo "=== Building LiveStream Recorder ==="

# Fail before packaging if a downloaded challenge page or other invalid content
# has been committed in place of a third-party license.
echo "[preflight] Validating third-party license files..."
python3 scripts/validate-license-files.py LICENSES

# Step 1: Build sidecar with PyInstaller
echo "[1/5] Building sidecar binary..."
cd sidecar
python3.11 -m PyInstaller main.py \
  --name sidecar \
  --noconfirm --clean \
  --hidden-import uvicorn.logging \
  --hidden-import uvicorn.loops.auto \
  --hidden-import uvicorn.protocols.http.auto \
  --hidden-import uvicorn.protocols.websockets.auto \
  --hidden-import uvicorn.lifespan.on \
  --distpath "$PROJECT_ROOT/src-tauri/binaries/sidecar-build" \
  --workpath /tmp/pyinstaller-build \
  --specpath /tmp \
  > /dev/null 2>&1
cd "$PROJECT_ROOT"

# Preserve the license and notice files supplied by every installed Python
# distribution. PyInstaller does not reliably copy dist-info license metadata.
python3.11 scripts/collect-python-licenses.py \
  src-tauri/binaries/sidecar-build/sidecar/third-party-licenses/python

# Step 2: Add FFmpeg and its non-system dylibs to the bundle
echo "[2/5] Bundling FFmpeg..."
FFMPEG_SRC="${FFMPEG_SRC:-/opt/homebrew/bin/ffmpeg}"
SIDECAR_DIR="src-tauri/binaries/sidecar-build/sidecar"
"$PROJECT_ROOT/scripts/bundle-ffmpeg.sh" "$FFMPEG_SRC" "$SIDECAR_DIR"

# Step 3: Add Whisper base model
echo "[3/5] Bundling Whisper base model..."
mkdir -p src-tauri/binaries/sidecar-build/sidecar/whisper-models
if [ -d ~/.cache/huggingface/hub/models--Systran--faster-whisper-base ]; then
  rsync -a ~/.cache/huggingface/hub/models--Systran--faster-whisper-base/ \
    src-tauri/binaries/sidecar-build/sidecar/whisper-models/models--Systran--faster-whisper-base/
fi

# Step 4: Validate the tracked wrapper that Tauri calls. It supports both the
# development symlink and the packaged sidecar-build directory, so a build does
# not need to modify tracked files.
echo "[4/5] Validating sidecar wrapper..."
test -x src-tauri/binaries/sidecar-aarch64-apple-darwin

# Step 5: Build Tauri app
echo "[5/5] Building Tauri app..."
pnpm tauri build --bundles app 2>&1 | tail -5

# Results
APP_PATH="src-tauri/target/release/bundle/macos/livestream-recorder.app"
DMG_PATH="src-tauri/target/release/bundle/dmg/livestream-recorder_0.1.0_aarch64.dmg"

# Copy sidecar bundle into .app (Tauri only copies the wrapper)
echo "Copying sidecar bundle into .app..."
rm -rf "$APP_PATH/Contents/MacOS/sidecar-build"
rm -rf "$APP_PATH/Contents/Resources/sidecar-build"
cp -a src-tauri/binaries/sidecar-build "$APP_PATH/Contents/Resources/sidecar-build"
cp THIRD_PARTY_NOTICES.md "$APP_PATH/Contents/Resources/THIRD_PARTY_NOTICES.md"
cp -a LICENSES "$APP_PATH/Contents/Resources/LICENSES"
"$PROJECT_ROOT/scripts/sign-macos-app.sh" "$APP_PATH"

# Re-create .dmg with the complete .app
echo "Re-creating .dmg..."
hdiutil create -volname "LiveStream Recorder" -srcfolder "$APP_PATH" \
  -ov -format UDZO "$DMG_PATH" > /dev/null 2>&1

# Create .zip
echo "Creating .zip..."
ZIP_PATH="src-tauri/target/release/bundle/livestream-recorder_0.1.0_aarch64.zip"
rm -f "$ZIP_PATH"
ditto -c -k --sequesterRsrc --keepParent "$APP_PATH" "$ZIP_PATH"

ZIP_VERIFY_DIRECTORY=$(mktemp -d "${TMPDIR:-/tmp}/livestream-recorder-zip.XXXXXX")
trap 'rm -rf "$ZIP_VERIFY_DIRECTORY"' EXIT
ditto -x -k "$ZIP_PATH" "$ZIP_VERIFY_DIRECTORY"
codesign --verify --strict "$ZIP_VERIFY_DIRECTORY/$(basename "$APP_PATH")"
rm -rf "$ZIP_VERIFY_DIRECTORY"
trap - EXIT

echo ""
echo "=== Build Complete ==="
echo "  .app: $APP_PATH"
echo "  .dmg: $DMG_PATH"
echo "  .zip: $ZIP_PATH"
echo ""
ls -lh "$DMG_PATH" "$ZIP_PATH" 2>/dev/null
