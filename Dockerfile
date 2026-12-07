FROM python:3.12-slim
WORKDIR /app
COPY pyproject.toml README.md ./
COPY netdisco_mcp ./netdisco_mcp
RUN pip install --no-cache-dir . && useradd --system --uid 10001 mcp
COPY demo/smoke.py ./demo/smoke.py
USER mcp
EXPOSE 8000
CMD ["netdisco-mcp-server"]
