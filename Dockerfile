# Faved + faved-mcp in one container.
# The upstream app is untouched: Apache keeps serving PHP, the MCP server runs beside it.
ARG BASE_IMAGE=denho/faved:2.10.1
FROM ${BASE_IMAGE}

USER root

RUN apt-get update \
    && apt-get install -y --no-install-recommends python3 python3-venv python3-pip supervisor \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /opt/faved-mcp
COPY pyproject.toml README.md LICENSE ./
COPY src ./src

RUN python3 -m venv /opt/faved-mcp/venv \
    && /opt/faved-mcp/venv/bin/pip install --no-cache-dir --upgrade pip \
    && /opt/faved-mcp/venv/bin/pip install --no-cache-dir .

COPY docker/supervisord.conf /etc/supervisor/conf.d/faved-mcp.conf

ENV FAVED_URL=http://127.0.0.1 \
    FAVED_MCP_TRANSPORT=http \
    FAVED_MCP_HOST=0.0.0.0 \
    FAVED_MCP_PORT=8090

EXPOSE 8090

CMD ["supervisord", "-n", "-c", "/etc/supervisor/supervisord.conf"]
