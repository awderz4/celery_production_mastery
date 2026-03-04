FROM ghcr.io/astral-sh/uv:python3.12-bookworm-slim

ENV PYTHONUNBUFFERED=1
ENV PYTHONDONTWRITEBYTECODE=1

WORKDIR /app

# Ensure uv binaries are in PATH
ENV PATH="/root/.cargo/bin:$PATH"

COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-install-project

COPY . /app
RUN uv sync --frozen

COPY docker/entrypoint.sh /usr/local/bin/entrypoint.sh
RUN chmod +x /usr/local/bin/entrypoint.sh

# Provide a default command if none specified
CMD ["uv", "run", "manage.py", "runserver", "0.0.0.0:8000"]
