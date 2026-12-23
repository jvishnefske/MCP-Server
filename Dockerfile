# syntax=docker/dockerfile:1
# Build stage: resolve the locked dependency set into a virtualenv (hash-checked).
FROM python:3.12-slim@sha256:d348349087e79cfc52b4a3eda389c62ff9cee8f71f01cafb9e0f4e3e7eb70c14 AS build
ENV PIP_NO_CACHE_DIR=1 PIP_DISABLE_PIP_VERSION_CHECK=1
WORKDIR /build
RUN python -m pip install --no-cache-dir --only-binary ':all:' "pipenv==2026.14.3"
COPY Pipfile Pipfile.lock ./
RUN pipenv requirements --hash > requirements.txt \
 && python -m venv /opt/venv \
 && /opt/venv/bin/pip install --no-cache-dir --only-binary ':all:' --require-hashes --no-deps -r requirements.txt

# Runtime stage: no build tools, no secrets, unprivileged user.
FROM python:3.12-slim@sha256:d348349087e79cfc52b4a3eda389c62ff9cee8f71f01cafb9e0f4e3e7eb70c14
RUN groupadd --gid 10001 mcp \
 && useradd --uid 10001 --gid 10001 --no-create-home --home-dir /nonexistent --shell /usr/sbin/nologin mcp \
 && mkdir -p /var/lib/mcp \
 && chown 10001:10001 /var/lib/mcp
COPY --from=build /opt/venv /opt/venv
COPY src/mcp /app/src/mcp
COPY src/run.py /app/src/run.py
COPY migrations /app/migrations
ENV PATH=/opt/venv/bin:$PATH \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    MCP_DATA_DIR=/var/lib/mcp \
    FLASK_APP=run
WORKDIR /app/src
USER 10001:10001
EXPOSE 8000
VOLUME ["/var/lib/mcp"]
# gthread workers keep door-client websockets on their own threads.
CMD ["gunicorn", "--bind", "0.0.0.0:8000", "--worker-class", "gthread", "--workers", "2", "--threads", "16", \
     "--worker-tmp-dir", "/dev/shm", "--access-logfile", "-", "run:app"]
