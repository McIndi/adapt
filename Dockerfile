# Official Python slim image. Keep the 3.15 tag for humans. Pin the
# multi-platform index digest (not an amd64-only or arm64-only digest) so
# both publish architectures resolve the same input. Dependabot updates
# the tag and digest together. To refresh by hand, copy the index Digest
# from: docker buildx imagetools inspect python:3.15-slim
FROM python:3.15-slim@sha256:b70a7fb3e60ceaf202ec9643be7d05cfddd334840ec58c54cda64242d743e41d

ARG IMAGE_VERSION="0.5.4"
ARG IMAGE_SOURCE="https://github.com/McIndi/adapt"
ARG IMAGE_REVISION="local"
# Set to "true" to install ffmpeg from Debian for video thumbnails. ffmpeg is
# a separate program under its own licence (LGPL or GPL, see
# THIRD_PARTY_NOTICES.md). The default image does not contain it.
ARG INSTALL_FFMPEG="false"

LABEL org.opencontainers.image.title="Adapt Server" \
    org.opencontainers.image.description="Adaptive file-backed FastAPI server that turns datasets into CRUD APIs and UIs." \
    org.opencontainers.image.licenses="MIT" \
    org.opencontainers.image.version="${IMAGE_VERSION}" \
    org.opencontainers.image.source="${IMAGE_SOURCE}" \
    org.opencontainers.image.revision="${IMAGE_REVISION}"

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app

RUN if [ "$INSTALL_FFMPEG" = "true" ]; then \
        apt-get update \
        && apt-get install -y --no-install-recommends ffmpeg \
        && rm -rf /var/lib/apt/lists/*; \
    fi

COPY pyproject.toml README.md LICENSE THIRD_PARTY_NOTICES.md ./

RUN python -c "import tomllib; print('\\n'.join(tomllib.load(open('pyproject.toml', 'rb'))['project']['dependencies']))" > /tmp/requirements.txt \
    && pip install --no-cache-dir -r /tmp/requirements.txt \
    && rm /tmp/requirements.txt

COPY adapt ./adapt

RUN pip install --no-cache-dir --no-deps .

# Licence files in the standard place for the image.
RUN mkdir -p /usr/share/doc/adapt-server \
    && cp LICENSE THIRD_PARTY_NOTICES.md /usr/share/doc/adapt-server/

RUN groupadd --gid 1000 adapt \
    && useradd --uid 1000 --gid 1000 --create-home --shell /usr/sbin/nologin adapt \
    && mkdir -p /data/.adapt \
    && chown -R adapt:adapt /data

USER adapt

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=30s --retries=3 \
    CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health', timeout=3)"]

CMD ["adapt", "serve", "/data", "--host", "0.0.0.0", "--port", "8000"]
