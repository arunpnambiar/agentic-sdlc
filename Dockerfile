# syntax=docker/dockerfile:1.7
# Worker image: stateless orchestrator replica. Remote MCP servers are reached over Streamable HTTP;
# heavy local servers (Playwright, Chrome DevTools) run as sidecars - see deploy/k8s/worker.yaml.
FROM python:3.13-slim-bookworm AS build
COPY --from=ghcr.io/astral-sh/uv:latest /uv /usr/local/bin/uv
WORKDIR /app
COPY pyproject.toml README.md ./
COPY src ./src
RUN uv venv /opt/venv && VIRTUAL_ENV=/opt/venv uv pip install --no-cache ".[anthropic,otlp]"

FROM python:3.13-slim-bookworm
RUN apt-get update && apt-get install -y --no-install-recommends git ca-certificates tini \
    && rm -rf /var/lib/apt/lists/* \
    && useradd --create-home --uid 10001 factory
COPY --from=build /opt/venv /opt/venv
WORKDIR /app
COPY --chown=factory:factory config ./config
COPY --chown=factory:factory skills ./skills
COPY --chown=factory:factory conventions ./conventions
ENV PATH="/opt/venv/bin:$PATH" PYTHONUNBUFFERED=1 FACTORY_HOME=/app
USER factory
ENTRYPOINT ["/usr/bin/tini", "--", "sdlc-factory", "--home", "/app"]
CMD ["validate"]
