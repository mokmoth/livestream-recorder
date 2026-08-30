# macOS dylib redistribution audit

This audit covers the 0.1.0 macOS candidate built on 2026-08-30 from RAL-88.
It is a technical inventory, not legal advice.

## Result

**Public distribution is blocked.** The complete `.app` contains 156 dylibs.
The build now preserves every license/notice file published by the installed
Python distributions, and the separately bundled Homebrew FFmpeg closure has a
component-level license/source record in `THIRD_PARTY_NOTICES.md`. Two wheel
closures remain unsuitable for release without further provenance work:

1. PyAV 17.0.0 contributes 24 dylibs. Its wheel metadata licenses the PyAV
   wrapper under BSD-3-Clause, but the actual wheel includes FFmpeg libraries
   that link to `libx264.165.dylib` and `libx265.215.dylib`. The installed wheel
   does not supply the corresponding FFmpeg source/build recipe or a license
   notice for that GPL-enabled FFmpeg build.
2. opencv-python-headless 4.13.0.92 contributes 93 dylibs. Its
   `LICENSE-3RD-PARTY.txt` says the wheel's FFmpeg libraries are LGPL, while the
   actual `libavcodec.61.19.101.dylib` links to `libx264.164.dylib` and
   `libx265.215.dylib`, both GPL-2.0-or-later components. The inconsistency must
   be reconciled with the wheel producer or eliminated by a controlled rebuild.

The project must either rebuild these wheels from audited source with a known
redistributable codec configuration, or archive and publish the exact
corresponding source and build recipes for the binaries actually shipped. The
codec patent review required by `THIRD_PARTY_NOTICES.md` remains a separate
gate.

## Dylib inventory by origin

| Packaged origin | Count | Primary distribution/provenance | Notice status |
| --- | ---: | --- | --- |
| `PIL/.dylibs` | 18 | Pillow 12.1.1 | Wheel's combined license file preserved |
| `av/.dylibs` | 24 | PyAV 17.0.0 | **Blocked:** FFmpeg/GPL corresponding source and build recipe absent |
| `ctranslate2/.dylibs` | 1 | CTranslate2 4.7.1 | MIT license metadata preserved |
| `cv2/.dylibs` | 93 | opencv-python-headless 4.13.0.92 | **Blocked:** LGPL notice conflicts with observed GPL linkage |
| `onnxruntime/...` | 1 | ONNX Runtime 1.24.4 | MIT license and third-party notices preserved |
| Python runtime | 3 | Python 3.11.15 | PSF license preserved |
| Top-level FFmpeg closure | 16 | Homebrew FFmpeg 8.1 and dependencies | Audited in `THIRD_PARTY_NOTICES.md` |
| **Total** | **156** |  |  |

## Verification method

- Enumerate the final app with `find <app> -type f -name '*.dylib'`.
- Inspect every dylib's Mach-O linkage with `otool -L` and group files by their
  PyInstaller wheel directory.
- Compare wheel names/versions and declared licenses with
  `importlib.metadata` and the installed dist-info metadata.
- Generate CycloneDX SBOMs with Syft for the Git tree and the independently
  scanned `.app`, mounted DMG, and expanded zip payloads.
- Preserve wheel-supplied license material with
  `scripts/collect-python-licenses.py`; the packaged `MANIFEST.tsv` records each
  copied file and its distribution/version.
