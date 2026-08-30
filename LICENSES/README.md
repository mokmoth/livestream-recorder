# License file provenance

These files are verbatim copies from the named upstream projects at the exact
version used by the macOS FFmpeg bundle. `scripts/validate-license-files.py`
checks every file in this directory and fails closed on HTML/bot challenge
pages, binary content, invalid UTF-8, truncated files, and content without
recognizable license markers.

- `FFmpeg-GPL-3.0.txt`: FFmpeg `n8.1`, `COPYING.GPLv3`
- `x264-GPL-2.0.txt`: `/opt/homebrew/Cellar/x264/r3222/COPYING` from the exact
  installed x264 r3222 used by the build; SHA-256
  `32b1062f7da84967e7019d01ab805935caa7ab7321a7ced0e30ebe75e5df1670`.
  The same bytes were independently verified against the `mirror/x264`
  read-only GitHub mirror at commit
  `b35605ace3ddf7c1a5d67a2eb553f034aef41d55`.
- `x265-GPL-2.0.txt`: the VideoLAN x265 mirror, `COPYING` (the GPLv2 text used
  by x265 4.1)
- `LAME-LGPL-2.0.txt`: LAME 3.100 source, `COPYING`
- `libvpx-BSD-3-Clause.txt`: libvpx `v1.16.0`, `LICENSE`
- `SVT-AV1-BSD-3-Clause-Clear.txt`: SVT-AV1 `v4.1.0`, `LICENSE.md`
- `dav1d-BSD-2-Clause.txt`: `/opt/homebrew/Cellar/dav1d/1.5.3/COPYING` from the
  exact installed dav1d 1.5.3 used by the build; SHA-256
  `dd92c3c2247c5651606fc23a5e2d6a1ebc5ace9a3e49cbde0e12f05ad1cb1ee5`.
  The same bytes were independently verified against the VideoLAN GitHub
  mirror's `1.5.3` tag (`0664c109d1b85503bc32bf89920f951cacf5702e`).
- `Opus-BSD-3-Clause.txt`: Opus `v1.6.1`, `COPYING`
- `OpenSSL-Apache-2.0.txt`: OpenSSL `openssl-3.6.2`, `LICENSE.txt`

See `THIRD_PARTY_NOTICES.md` for component/file mapping, source locations, and
the distribution gate.
