# Third-party notices

Adapt is released under the MIT licence (see `LICENSE`). This file lists what
Adapt depends on and what it can call at run time.

## ffmpeg (optional, not included)

Adapt does not contain or ship ffmpeg. The media plugin runs the `ffmpeg`
program as a separate process to make video thumbnails, and only if it finds
`ffmpeg` on `PATH`. Without it, thumbnails are skipped and Adapt logs one
warning.

You install ffmpeg yourself, or build the container image with
`--build-arg INSTALL_FFMPEG=true`, which installs the Debian `ffmpeg` package.
ffmpeg is licensed under the LGPL 2.1 or later, or under the GPL 2 or later,
depending on how that build was configured. Debian builds enable GPL parts, so
treat the Debian package as GPL. Check the licence of the ffmpeg build you use.
If you distribute an image built with ffmpeg, you take on the source offer and
notice duties of that licence. The published Adapt images are built without
ffmpeg. Adapt only starts ffmpeg as a command and does not link to it.

Project: https://ffmpeg.org/ , licence details: https://ffmpeg.org/legal.html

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
| xlrd | BSD-3-Clause |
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
replaced by the user. To refresh the table:

```bash
python -m pip install . pip-licenses
python -m piplicenses --format=markdown --with-urls
```
