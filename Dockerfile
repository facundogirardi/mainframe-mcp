FROM python:3.13-slim

WORKDIR /app
COPY pyproject.toml README.md ./
COPY src ./src
RUN pip install --no-cache-dir . && useradd --create-home mcp

USER mcp
ENV MAINFRAME_MCP_ROOT=/data
VOLUME ["/data"]

# Transporte stdio: el cliente MCP lanza el contenedor con `docker run -i`.
ENTRYPOINT ["mainframe-mcp"]
