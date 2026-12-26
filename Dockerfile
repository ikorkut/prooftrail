# ProofTrail image (K-38, K-120). Build: docker build -t prooftrail:0.1.0.dev0 .
# Python 3.14.7 as in the local environment (K-20), pinned by digest.
ARG PYTHON_IMAGE=python:3.14.7-slim@sha256:51dafde81dbdb6ebde285137a295cf18a47ca95234fe388a343719cb97305b3d

# --- builder: wheels of the package and its runtime dependencies only -----------------------
FROM ${PYTHON_IMAGE} AS builder
WORKDIR /src
COPY pyproject.toml constraints.txt ./
COPY src ./src
RUN pip wheel --no-cache-dir --wheel-dir /wheels -c constraints.txt .

# --- runtime ------------------------------------------------------------------------------
FROM ${PYTHON_IMAGE}
# SQLITE_TMPDIR: if SQLite ever needs a temporary file (large sort), it goes to the volume,
# not to the read-only root (K-120). The app's own clean-up deletes only upload-*.tmp (K-53).
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    SQLITE_TMPDIR=/data/tmp
RUN --mount=type=bind,from=builder,source=/wheels,target=/wheels \
    pip install --no-cache-dir --no-index --find-links /wheels prooftrail \
    && groupadd --gid 10001 prooftrail \
    && useradd --uid 10001 --gid 10001 --no-create-home --home-dir /nonexistent \
       --shell /usr/sbin/nologin prooftrail \
    && mkdir /data && chown 10001:10001 /data && chmod 700 /data
COPY docker/config.toml /app/config.toml
USER 10001:10001
WORKDIR /data
VOLUME ["/data"]
EXPOSE 8000
STOPSIGNAL SIGTERM
HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
    CMD ["python", "-c", "import sys, urllib.request; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8000/api/v1/health', timeout=4).status == 200 else 1)"]
ENTRYPOINT ["python", "-m", "prooftrail", "--config", "/app/config.toml"]
