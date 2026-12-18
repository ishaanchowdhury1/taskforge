# TaskForge API service container.
#
# Security notice: TaskForge's Python runner is NOT a kernel sandbox.
# Always deploy this container with no network access, no secret env vars,
# and a read-only root filesystem (with /tmp mounted as a small tmpfs):
#   docker run --rm --network=none --read-only --tmpfs /tmp:rw,noexec,nosuid,size=64m -p 127.0.0.1:8000:8000 taskforge-api

FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

RUN useradd --create-home --uid 10001 --shell /usr/sbin/nologin taskforge

WORKDIR /app
COPY pyproject.toml README.md ./
COPY src ./src

RUN pip install --no-cache-dir ".[api]"

USER taskforge

EXPOSE 8000

CMD ["uvicorn", "taskforge.api:app", "--host", "0.0.0.0", "--port", "8000"]
