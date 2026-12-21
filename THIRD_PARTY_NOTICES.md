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
   skipped and Adapt logs one warning. The licence of your ffmpeg build
   (LGPL 2.1 or later, or GPL 2 or later, depending on its configuration) is
   between you and that build's provider. Adapt only starts it as a command
   and does not link to it.
3. **ffmpeg inside the opt-in container image.** An image built with
   `--build-arg INSTALL_FFMPEG=true` contains the Debian `ffmpeg` package.
   Debian builds it with `--enable-gpl`, so that binary is licensed under the
   GPL 2 or later. It is a separate program, and Adapt (MIT) is not combined
   with it. Whoever redistributes such an image must meet the GPL duties for
   ffmpeg and the other Debian packages in it.
   - Licence text and copyright notices: `/usr/share/doc/ffmpeg/copyright`
     inside the image.
   - Source: Debian is the provider of the binary packages and of their
     source. Get the source package with `apt-get source ffmpeg` on a Debian
     system of the same release (the base image is Debian 13, "trixie"), or
     from https://tracker.debian.org/pkg/ffmpeg and
     https://sources.debian.org/src/ffmpeg/.
   - Written offer: if you receive an image from the Adapt project that
     contains ffmpeg, you can ask for the matching ffmpeg source by opening an
     issue at https://github.com/McIndi/adapt/issues. We will point you to the
     exact Debian source package for that image.
   - Upstream: https://ffmpeg.org/ and https://ffmpeg.org/legal.html

The default image, built without the argument, does not contain ffmpeg. That
holds for builds made from the current `Dockerfile` only. Earlier image
definitions and earlier published releases installed ffmpeg unconditionally
and, in the Python package, bundled an ffmpeg binary through `imageio-ffmpeg`.
Those earlier artifacts are covered by situation 3 and by the licences of
their own bundled packages.

Review status: the opt-in image redistribution terms and the GCC runtime
exception below have not had a licence review by counsel. They should be
reviewed by the project owner or counsel before relying on them.

## Direct Python dependencies

Checked with `pip-licenses` against the versions installed from `pyproject.toml`
(December 2026). Package licence metadata is the source for the third column.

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

Transitive dependencies are not listed here. CI runs `tools/check_licenses.py`
on the full installed environment and fails if any package is under the GPL or
AGPL. LGPL is allowed, because an LGPL library can be used unmodified and
replaced by the user. A package that offers a choice ("MIT OR GPL-3.0-only")
passes. A package whose metadata joins licences with "AND", or with the
ambiguous legacy slash ("LGPL-2.1-only / GPL-3.0-only"), fails if any part is
GPL. The check reads Python package metadata only. It does not look inside
wheels for bundled binaries and does not see programs such as ffmpeg. To refresh the table:

```bash
python -m pip install . pip-licenses
python -m piplicenses --format=markdown --with-urls
```

## NumPy bundled GCC runtime (reviewed exception)

NumPy wheels for Windows and Linux bundle a statically linked GCC runtime
(libgfortran and libgcc inside `libscipy_openblas`). NumPy's licence text
lists it as `GPL-3.0-or-later WITH GCC-exception-3.1`, the GPL with the GCC
Runtime Library Exception. The exception allows the runtime to be combined
with programs under other licences, so it does not impose the GPL on Adapt.
NumPy's package metadata does not show this, so the metadata check cannot see
it. The exception is recorded in `tools/check_licenses.py`
(`REVIEWED_GCC_EXCEPTION`) so it is explicit. This exception has not had
review by counsel and should be reviewed by the project owner or counsel.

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
