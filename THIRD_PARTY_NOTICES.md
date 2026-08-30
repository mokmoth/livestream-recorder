# Third-Party Notices

The macOS application bundle includes an FFmpeg executable and the complete
non-system dynamic-library closure needed by that executable. These components
remain the property of their respective copyright holders and are provided
under the licenses listed below. They are separate programs and libraries; no
ownership of them is claimed by Livestream Recorder.

The packaged Python sidecar also contains native libraries supplied by Python
wheels. Their upstream license and notice files are preserved under
`sidecar-build/sidecar/third-party-licenses/python/`; see
`docs/macos-dylib-audit.md` for the complete audit result and unresolved release
blockers.

## Packaged FFmpeg closure

| Packaged files | Component and version | License | License copy |
| --- | --- | --- | --- |
| `ffmpeg`, `libavcodec.62.dylib`, `libavdevice.62.dylib`, `libavfilter.11.dylib`, `libavformat.62.dylib`, `libavutil.60.dylib`, `libswresample.6.dylib`, `libswscale.9.dylib` | FFmpeg 8.1 | GPL-3.0-or-later | `LICENSES/FFmpeg-GPL-3.0.txt` |
| `libx264.165.dylib` | x264 r3222 (`b35605ace3ddf7c1a5d67a2eb553f034aef41d55`) | GPL-2.0-or-later | `LICENSES/x264-GPL-2.0.txt` |
| `libx265.215.dylib` | x265 4.1 | GPL-2.0-or-later | `LICENSES/x265-GPL-2.0.txt` |
| `libmp3lame.0.dylib` | LAME 3.100 | LGPL-2.0-or-later | `LICENSES/LAME-LGPL-2.0.txt` |
| `libvpx.12.dylib` | libvpx 1.16.0 | BSD-3-Clause | `LICENSES/libvpx-BSD-3-Clause.txt` |
| `libSvtAv1Enc.4.dylib` | SVT-AV1 4.1.0 | BSD-3-Clause-Clear | `LICENSES/SVT-AV1-BSD-3-Clause-Clear.txt` |
| `libdav1d.7.dylib` | dav1d 1.5.3 | BSD-2-Clause | `LICENSES/dav1d-BSD-2-Clause.txt` |
| `libopus.0.dylib` | Opus 1.6.1 | BSD-3-Clause | `LICENSES/Opus-BSD-3-Clause.txt` |
| `libcrypto.3.dylib`, `libssl.3.dylib` | OpenSSL 3.6.2 | Apache-2.0 | `LICENSES/OpenSSL-Apache-2.0.txt` |

The packaged FFmpeg was built by Homebrew with both `--enable-gpl` and
`--enable-version3`, so the resulting FFmpeg executable and FFmpeg libraries
are distributed under GPL-3.0-or-later. The complete configure line can be
inspected with `ffmpeg -version`; the build recipe used for the installed
FFmpeg 8.1 bottle is preserved in Homebrew/core at commit
[`47ddeaf53eac5125f53aa7a1bb6e303d1d121ac6`](https://github.com/Homebrew/homebrew-core/blob/47ddeaf53eac5125f53aa7a1bb6e303d1d121ac6/Formula/f/ffmpeg.rb).
Livestream Recorder copies the executable and libraries, rewrites their Mach-O
load paths to `@loader_path`, and ad-hoc signs them. The complete transformation
is in `scripts/bundle-ffmpeg.sh`.

## Corresponding source

Exact upstream source for every component in the packaged FFmpeg closure is
available from the following locations:

- [FFmpeg 8.1](https://ffmpeg.org/releases/ffmpeg-8.1.tar.xz), SHA-256
  `b072aed6871998cce9b36e7774033105ca29e33632be5b6347f3206898e0756a`
- [x264 at `b35605ace3ddf7c1a5d67a2eb553f034aef41d55`](https://code.videolan.org/videolan/x264/-/archive/b35605ace3ddf7c1a5d67a2eb553f034aef41d55/x264-b35605ace3ddf7c1a5d67a2eb553f034aef41d55.tar.gz)
- [x265 4.1](https://bitbucket.org/multicoreware/x265_git/downloads/x265_4.1.tar.gz), SHA-256
  `a31699c6a89806b74b0151e5e6a7df65de4b49050482fe5ebf8a4379d7af8f29`;
  Homebrew's exact build recipe and two applied patches are recorded at
  [`ea07757ef4bcf86b5c31e7684f1e0c42b01691a2`](https://github.com/Homebrew/homebrew-core/blob/ea07757ef4bcf86b5c31e7684f1e0c42b01691a2/Formula/x/x265.rb)
- [LAME 3.100](https://downloads.sourceforge.net/project/lame/lame/3.100/lame-3.100.tar.gz), SHA-256
  `ddfe36cab873794038ae2c1210557ad34857a4b6bdc515785d1da9e175b1da1e`
- [libvpx 1.16.0](https://github.com/webmproject/libvpx/archive/refs/tags/v1.16.0.tar.gz)
- [SVT-AV1 4.1.0](https://gitlab.com/AOMediaCodec/SVT-AV1/-/archive/v4.1.0/SVT-AV1-v4.1.0.tar.bz2)
- [dav1d 1.5.3](https://code.videolan.org/videolan/dav1d/-/archive/1.5.3/dav1d-1.5.3.tar.bz2)
- [Opus 1.6.1](https://ftp.osuosl.org/pub/xiph/releases/opus/opus-1.6.1.tar.gz)
- [OpenSSL 3.6.2](https://github.com/openssl/openssl/releases/download/openssl-3.6.2/openssl-3.6.2.tar.gz)

Anyone distributing the application must make the exact corresponding source,
including the Homebrew recipes/patches and `scripts/bundle-ffmpeg.sh`, available
from the same download location as the application binaries. An upstream URL
alone is not a durable substitute for a release-owned source archive. Do not
publish an application release until that source archive is prepared and its
checksum is recorded beside the binary downloads.

## Distribution review required

The copyright licenses above are mutually compatible with the GPLv3 terms
selected for this FFmpeg build. They do not grant patent rights for H.264/AVC,
H.265/HEVC, MP3, or other codec implementations. Before public distribution,
the project owner must obtain jurisdiction-appropriate legal review of patent
and commercial-distribution obligations, publish the corresponding-source
archive described above, and preserve these notices and license texts in every
`.app`, DMG, and zip artifact.

In addition, the PyAV and opencv-python-headless wheel findings in
`docs/macos-dylib-audit.md` must be resolved. Until then, the macOS artifacts
are test candidates only and must not be released or otherwise distributed.

This notice records technical provenance and license metadata; it is not legal
advice.
