#!/bin/bash
# Build script for LiveStream Recorder
# Produces: .app, .dmg, and .zip

set -e
cd "$(dirname "$0")/.."
PROJECT_ROOT=$(pwd)

echo "=== Building LiveStream Recorder ==="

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

# Step 2: Add FFmpeg to the bundle
echo "[2/5] Bundling FFmpeg..."
cp /opt/homebrew/bin/ffmpeg src-tauri/binaries/sidecar-build/sidecar/ffmpeg
chmod +x src-tauri/binaries/sidecar-build/sidecar/ffmpeg

# Step 3: Add Whisper base model
echo "[3/5] Bundling Whisper base model..."
mkdir -p src-tauri/binaries/sidecar-build/sidecar/whisper-models
if [ -d ~/.cache/huggingface/hub/models--Systran--faster-whisper-base ]; then
  rsync -a ~/.cache/huggingface/hub/models--Systran--faster-whisper-base/ \
    src-tauri/binaries/sidecar-build/sidecar/whisper-models/models--Systran--faster-whisper-base/
fi

# Step 4: Create the wrapper that Tauri calls
echo "[4/5] Creating sidecar wrapper..."
rm -f src-tauri/binaries/sidecar-aarch64-apple-darwin
rm -f src-tauri/binaries/sidecar-bundle  # Remove dev symlink

cat > src-tauri/binaries/sidecar-aarch64-apple-darwin << 'WRAPPER'
#!/bin/bash
DIR="$(cd "$(dirname "$0")" && pwd)"
BUNDLE="$DIR/sidecar-build/sidecar"
export PATH="$BUNDLE:$PATH"
export HF_HUB_CACHE="$BUNDLE/whisper-models"
exec "$BUNDLE/sidecar" "$@"
WRAPPER
chmod +x src-tauri/binaries/sidecar-aarch64-apple-darwin

# Step 5: Build Tauri app
echo "[5/5] Building Tauri app..."
pnpm tauri build 2>&1 | tail -5

# Results
APP_PATH="src-tauri/target/release/bundle/macos/livestream-recorder.app"
DMG_PATH="src-tauri/target/release/bundle/dmg/livestream-recorder_0.1.0_aarch64.dmg"

# Copy sidecar bundle into .app (Tauri only copies the wrapper)
echo "Copying sidecar bundle into .app..."
cp -a src-tauri/binaries/sidecar-build "$APP_PATH/Contents/MacOS/sidecar-build"

# Re-create .dmg with the complete .app
echo "Re-creating .dmg..."
hdiutil create -volname "LiveStream Recorder" -srcfolder "$APP_PATH" \
  -ov -format UDZO "$DMG_PATH" > /dev/null 2>&1

# Create .zip
echo "Creating .zip..."
ZIP_PATH="src-tauri/target/release/bundle/livestream-recorder_0.1.0_aarch64.zip"
cd "$(dirname "$APP_PATH")"
zip -r -y "$PROJECT_ROOT/$ZIP_PATH" "$(basename "$APP_PATH")" > /dev/null 2>&1
cd "$PROJECT_ROOT"

echo ""
echo "=== Build Complete ==="
echo "  .app: $APP_PATH"
echo "  .dmg: $DMG_PATH"
echo "  .zip: $ZIP_PATH"
echo ""
ls -lh "$DMG_PATH" "$ZIP_PATH" 2>/dev/null
