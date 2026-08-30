#!/bin/bash
# Copy FFmpeg and the complete transitive closure of its non-system dylibs.
# Rewrites install names so the bundle can run without Homebrew.

set -euo pipefail

if [ "$#" -ne 2 ]; then
  echo "Usage: $0 <ffmpeg-binary> <sidecar-directory>" >&2
  exit 2
fi

FFMPEG_SOURCE="$1"
SIDECAR_DIRECTORY="$2"

run_quietly() {
  local command_output
  if ! command_output=$("$@" 2>&1); then
    echo "$command_output" >&2
    return 1
  fi
}

for required_command in otool install_name_tool codesign; do
  if ! command -v "$required_command" >/dev/null 2>&1; then
    echo "Required command not found: $required_command" >&2
    exit 1
  fi
done

if [ ! -x "$FFMPEG_SOURCE" ]; then
  echo "FFmpeg binary is not executable: $FFMPEG_SOURCE" >&2
  exit 1
fi

mkdir -p "$SIDECAR_DIRECTORY"
cp "$FFMPEG_SOURCE" "$SIDECAR_DIRECTORY/ffmpeg"
chmod 755 "$SIDECAR_DIRECTORY/ffmpeg"

source_files=("$FFMPEG_SOURCE")
bundle_files=("$SIDECAR_DIRECTORY/ffmpeg")
queue_index=0

list_dependencies() {
  LC_ALL=C otool -L "$1" | awk 'NR > 1 { print $1 }'
}

while [ "$queue_index" -lt "${#source_files[@]}" ]; do
  source_file="${source_files[$queue_index]}"
  bundle_file="${bundle_files[$queue_index]}"
  bundle_name="${bundle_file##*/}"

  if [[ "$bundle_name" == *.dylib ]]; then
    run_quietly install_name_tool -id "@loader_path/$bundle_name" "$bundle_file"
  fi

  while IFS= read -r dependency; do
    case "$dependency" in
      /usr/lib/*|/System/Library/*)
        continue
        ;;
      /*.dylib)
        dependency_name="${dependency##*/}"
        dependency_target="$SIDECAR_DIRECTORY/$dependency_name"
        existing_index=-1

        for ((candidate_index = 0; candidate_index < ${#bundle_files[@]}; candidate_index++)); do
          if [ "${bundle_files[$candidate_index]##*/}" = "$dependency_name" ]; then
            existing_index="$candidate_index"
            break
          fi
        done

        if [ "$existing_index" -ge 0 ]; then
          if ! cmp -s "${source_files[$existing_index]}" "$dependency"; then
            echo "Dylib basename collision: $dependency_name" >&2
            echo "  ${source_files[$existing_index]}" >&2
            echo "  $dependency" >&2
            exit 1
          fi
        else
          cp "$dependency" "$dependency_target"
          chmod 644 "$dependency_target"
          source_files+=("$dependency")
          bundle_files+=("$dependency_target")
        fi

        run_quietly install_name_tool -change "$dependency" "@loader_path/$dependency_name" "$bundle_file"
        ;;
      /*)
        echo "Unsupported non-system FFmpeg dependency: $dependency" >&2
        exit 1
        ;;
      @*)
        echo "Unsupported relocatable FFmpeg dependency: $dependency" >&2
        exit 1
        ;;
    esac
  done < <(list_dependencies "$source_file")

  queue_index=$((queue_index + 1))
done

for bundle_file in "${bundle_files[@]}"; do
  run_quietly codesign --force --sign - "$bundle_file"
done

for bundle_file in "${bundle_files[@]}"; do
  while IFS= read -r dependency; do
    case "$dependency" in
      /usr/lib/*|/System/Library/*)
        ;;
      @loader_path/*)
        dependency_name="${dependency##*/}"
        if [ ! -f "$SIDECAR_DIRECTORY/$dependency_name" ]; then
          echo "Unresolved @loader_path dependency in ${bundle_file##*/}: $dependency" >&2
          exit 1
        fi
        ;;
      /*|@*)
        echo "Unresolved dependency in ${bundle_file##*/}: $dependency" >&2
        exit 1
        ;;
    esac
  done < <(list_dependencies "$bundle_file")

  run_quietly codesign --verify --strict "$bundle_file"
done

dylib_count=$(find "$SIDECAR_DIRECTORY" -maxdepth 1 -type f -name '*.dylib' | wc -l | tr -d ' ')
echo "  Bundled and signed $dylib_count FFmpeg dylibs"
