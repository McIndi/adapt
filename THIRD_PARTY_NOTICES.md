# Third-party notices

Adapt is released under the MIT licence (see `LICENSE`). This file lists what
Adapt depends on and what it can call at run time.

## Three licensing situations

1. **Adapt itself** is MIT licensed (see `LICENSE`). The Python package and
   the container images both carry `LICENSE` and this file. In the images they
   are in `/usr/share/doc/adapt-server/` and `/app/`.
2. **ffmpeg installed by you.** Adapt does not contain ffmpeg. The media
   plugin runs the `ffmpeg` program as a separate process to make video
   thumbnails, only if it finds `ffmpeg` on `PATH`. Without it, thumbnails are
   skipped and Adapt logs one warning. The licence of your ffmpeg build is
   between you and its provider. Adapt only starts it as a command and does
   not link to it.
3. **ffmpeg in an image you build yourself.** Adapt does not publish or
   distribute a container image with ffmpeg. The `INSTALL_FFMPEG=true` build
   argument lets you build your own image that installs Debian's `ffmpeg`
   package, and the packages it depends on, from Debian at build time. Debian
   builds `ffmpeg` with `--enable-gpl`. It is a separate program, and Adapt
   (MIT) does not link to it. Each Debian package in such an image has its own
   terms, in its own `/usr/share/doc/<package>/copyright` file (for ffmpeg,
   `/usr/share/doc/ffmpeg/copyright`). Before anyone redistributes an image
   built this way, they must verify the exact matching source for every
   package in it and the distribution process that meets those terms. Debian
   provides source packages (`apt-get source ffmpeg`, or
   https://sources.debian.org/src/ffmpeg/). Upstream:
   https://ffmpeg.org/legal.html

The default images (built without `INSTALL_FFMPEG=true`), including those the
project builds and publishes, do not contain ffmpeg. This applies to builds
from the current `Dockerfile`. Earlier releases may have bundled ffmpeg: older
image definitions installed it unconditionally, and older Python packages
depended on `imageio-ffmpeg`, which ships an ffmpeg binary.

Review status: the wording in this file is not final. Cliff or counsel should
decide the final wording for the exact binaries and images that are
distributed.

## Direct Python dependencies

Checked with `pip-licenses` against the versions installed from `pyproject.toml`
(December 2026). Package licence metadata is the source for the second column.

| Package | Licence |
|---|---|
| fastapi | MIT |
| uvicorn | BSD-3-Clause |
| sqlmodel | MIT |
| pendulum | MIT |
| watchfiles | MIT |
| jinja2 | BSD-3-Clause |
| openpyxl | MIT |
| xlrd | BSD-3-Clause, plus earlier work under a 4-clause BSD style licence (see below) |
| markdown | BSD-3-Clause |
| python-multipart | Apache-2.0 |
| tinytag | MIT |
| python-json-logger | BSD-2-Clause |
| numpy | BSD-3-Clause and others (0BSD, MIT, Zlib, CC0-1.0 for bundled parts) |
| pandas | BSD-3-Clause |
| fastparquet | Apache-2.0 |
| mcp | MIT |
| PyJWT | MIT |
| cryptography | Apache-2.0 or BSD-3-Clause |
| httpx | BSD-3-Clause |
| regex | Apache-2.0 and CNRI-Python |

Transitive dependencies are not listed here. The release attaches a CycloneDX
1.6 SBOM (`adapt-server-<tag>.cdx.json`) that lists every installed package
with its version and declared licence. CI runs `tools/check_licenses.py`
on the full installed environment. It is an allow-list check on each
package's metadata. The License-Expression, a short License field and every
licence classifier are read separately, and each must be exactly a known
permissive licence, or an SPDX expression where every `AND` operand and every
`OR` option is allowed. A dual licence passes without an entry only when all
its options are allowed ("Apache-2.0 OR BSD-3-Clause"). "MIT OR GPL-3.0-or-later"
fails until the package has a `REVIEWED_PACKAGES` entry for that exact version
that names the licence chosen. Anything else fails: GPL or AGPL, `WITH`
exceptions, `LicenseRef-*`, UNKNOWN, semicolons, slashes, unparsable text, and
packages with no usable licence metadata. LGPL and MPL-2.0 are not on the
allow list: a package under either passes only through a `REVIEWED_PACKAGES`
entry. A package reviewed by hand is listed by exact name and version with the
reason. Today that list has one entry, certifi (see below).

The check also reads each installed package's `RECORD` file. If a package
bundles another project's shared libraries (a top-level `*.libs/` folder, or a
`.dylibs/` folder) and its name is not in this file, the check fails. A
package's own compiled extension needs nothing. The check does not read the
libraries or their licences. Each bundled library and its licence is listed in
the sections below and checked in review.

A legacy License field over 200 characters is licence prose and is never
accepted on its own. The package then needs a License-Expression or an
allowed classifier that passes, or it fails and must be reviewed by hand.
Prose that mentions GPL or AGPL fails the package. The check does not see
programs such as ffmpeg.

To refresh the table above:

```bash
python -m pip install . pip-licenses
python -m piplicenses --format=markdown --with-urls
```

## certifi (MPL-2.0)

certifi 2026.11.20 is a dependency of httpx and is under the Mozilla Public
License 2.0. Adapt uses it unmodified, as installed from PyPI, for its CA
certificate bundle. Adapt changes none of its files, so there is no MPL source
to publish beyond the upstream project, https://github.com/certifi/python-certifi.
The licence text ships in the certifi wheel. This is the only entry in
`REVIEWED_PACKAGES`. A new certifi version needs a new entry.

## Bundled shared libraries

Checked on 2026-12-23 against the wheels for the versions in this release
(numpy 2.5.5, pandas 3.1.2, cryptography 51.0.1) for Windows, Linux x86-64
(manylinux) and macOS arm64. Wheels for other platforms and other versions can
differ. `tools/check_licenses.py` fails when an installed wheel has a
`*.libs/` or `.dylibs/` folder and its name is missing from this file.

### numpy

The licence file in the NumPy wheel
(`numpy-<version>.dist-info/licenses/LICENSE.txt`) has separate entries for
files in `numpy.libs\libscipy_openblas*.dll`:

- OpenBLAS, under BSD-3-Clause.
- LAPACK, under BSD-3-Clause-Open-MPI.
- A GCC runtime library (libgfortran), statically linked into that library,
  under `GPL-3.0-or-later WITH GCC-exception-3.1` (the GPL with the GCC
  Runtime Library Exception).

OpenBLAS itself is not under the GPL. Only the GCC runtime part is. The
Linux wheel has the same OpenBLAS library in `numpy.libs/libscipy_openblas64_*.so`,
and the macOS wheel has it in `numpy/.dylibs/libscipy_openblas64_*.dylib`.
The Linux and macOS wheels were seen to contain these libraries. Their licence
file entries were not read for this file, so check them against the wheel you
install. The Windows wheel also has `numpy.libs/msvcp140-*.dll`, the
Microsoft Visual C++ runtime (see "Microsoft Visual C++ runtime" below).
NumPy's package metadata does not mention any of this, so
`tools/check_licenses.py` cannot see it and has no exception for it. Cliff or
counsel should approve the wording here for the exact NumPy binaries that
Adapt distributes or installs.

### pandas

The Windows pandas wheel has one bundled library, `pandas.libs/msvcp140-*.dll`,
the Microsoft Visual C++ runtime (see below). The Linux and macOS pandas wheels
have no bundled library folder. pandas's own compiled extensions need no entry.

### cryptography

cryptography wheels have no `*.libs/` or `.dylibs/` folder. They link OpenSSL
into the compiled extension. The Windows wheel checked reports OpenSSL 4.1.1.
OpenSSL 3.0 and later is under Apache-2.0, so that is the licence listed here.
The wheel does not carry a separate OpenSSL licence file. Its own licence files
are `LICENSE.APACHE` and `LICENSE.BSD` in `dist-info/licenses`. Check the OpenSSL
version and licence for the wheel you install with:

```bash
python -c "from cryptography.hazmat.backends.openssl.backend import backend; print(backend.openssl_version_text())"
```

### Microsoft Visual C++ runtime

`msvcp140-*.dll` in the Windows numpy and pandas wheels is Microsoft's Visual
C++ runtime, copied in by the wheel build (delvewheel). It is not under an open
source licence. Microsoft licenses it for redistribution with applications under
the Visual C++ Redistributable terms. That licence is not on the allow list.
Open question for Grant: whether numpy and pandas need `REVIEWED_PACKAGES`
entries for the Windows wheels. No entry has been added. The Linux images and
Linux installs do not contain this file.

## xlrd licence text

xlrd's own licence file lists two licences. Their text follows, as required by
their redistribution terms.

Portions copyright (c) 2005-2009, Stephen John Machin, Lingfo Pty Ltd.
All rights reserved.

Redistribution and use in source and binary forms, with or without
modification, are permitted provided that the following conditions are met:

1. Redistributions of source code must retain the above copyright notice,
   this list of conditions and the following disclaimer.

2. Redistributions in binary form must reproduce the above copyright notice,
   this list of conditions and the following disclaimer in the documentation
   and/or other materials provided with the distribution.

3. None of the names of Stephen John Machin, Lingfo Pty Ltd and any
   contributors may be used to endorse or promote products derived from this
   software without specific prior written permission.

THIS SOFTWARE IS PROVIDED BY THE COPYRIGHT HOLDERS AND CONTRIBUTORS "AS IS"
AND ANY EXPRESS OR IMPLIED WARRANTIES, INCLUDING, BUT NOT LIMITED TO,
THE IMPLIED WARRANTIES OF MERCHANTABILITY AND FITNESS FOR A PARTICULAR
PURPOSE ARE DISCLAIMED. IN NO EVENT SHALL THE COPYRIGHT OWNER OR CONTRIBUTORS
BE LIABLE FOR ANY DIRECT, INDIRECT, INCIDENTAL, SPECIAL, EXEMPLARY, OR
CONSEQUENTIAL DAMAGES (INCLUDING, BUT NOT LIMITED TO, PROCUREMENT OF
SUBSTITUTE GOODS OR SERVICES; LOSS OF USE, DATA, OR PROFITS; OR BUSINESS
INTERRUPTION) HOWEVER CAUSED AND ON ANY THEORY OF LIABILITY, WHETHER IN
CONTRACT, STRICT LIABILITY, OR TORT (INCLUDING NEGLIGENCE OR OTHERWISE)
ARISING IN ANY WAY OUT OF THE USE OF THIS SOFTWARE, EVEN IF ADVISED OF
THE POSSIBILITY OF SUCH DAMAGE.

The second licence covers some earlier work:

```
/*-
 * Copyright (c) 2001 David Giffin.
 * All rights reserved.
 *
 * Based on the the Java version: Andrew Khan Copyright (c) 2000.
 *
 *
 * Redistribution and use in source and binary forms, with or without
 * modification, are permitted provided that the following conditions
 * are met:
 *
 * 1. Redistributions of source code must retain the above copyright
 *    notice, this list of conditions and the following disclaimer.
 *
 * 2. Redistributions in binary form must reproduce the above copyright
 *    notice, this list of conditions and the following disclaimer in
 *    the documentation and/or other materials provided with the
 *    distribution.
 *
 * 3. All advertising materials mentioning features or use of this
 *    software must display the following acknowledgment:
 *    "This product includes software developed by
 *     David Giffin <david@giffin.org>."
 *
 * 4. Redistributions of any form whatsoever must retain the following
 *    acknowledgment:
 *    "This product includes software developed by
 *     David Giffin <david@giffin.org>."
 *
 * THIS SOFTWARE IS PROVIDED BY DAVID GIFFIN ``AS IS'' AND ANY
 * EXPRESSED OR IMPLIED WARRANTIES, INCLUDING, BUT NOT LIMITED TO, THE
 * IMPLIED WARRANTIES OF MERCHANTABILITY AND FITNESS FOR A PARTICULAR
 * PURPOSE ARE DISCLAIMED.  IN NO EVENT SHALL DAVID GIFFIN OR
 * ITS CONTRIBUTORS BE LIABLE FOR ANY DIRECT, INDIRECT, INCIDENTAL,
 * SPECIAL, EXEMPLARY, OR CONSEQUENTIAL DAMAGES (INCLUDING, BUT
 * NOT LIMITED TO, PROCUREMENT OF SUBSTITUTE GOODS OR SERVICES;
 * LOSS OF USE, DATA, OR PROFITS; OR BUSINESS INTERRUPTION)
 * HOWEVER CAUSED AND ON ANY THEORY OF LIABILITY, WHETHER IN CONTRACT,
 * STRICT LIABILITY, OR TORT (INCLUDING NEGLIGENCE OR OTHERWISE)
 * ARISING IN ANY WAY OUT OF THE USE OF THIS SOFTWARE, EVEN IF ADVISED
 * OF THE POSSIBILITY OF SUCH DAMAGE.
 */
```

Advertising acknowledgment (clauses 3 and 4 above): this product includes
software developed by David Giffin <david@giffin.org>.
