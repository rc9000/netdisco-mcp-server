FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1
WORKDIR /app
COPY pyproject.toml README.md ./
COPY netdisco_mcp ./netdisco_mcp
RUN pip install --no-cache-dir .
COPY demo/smoke.py ./demo/smoke.py
USER 10001:0
EXPOSE 8000
CMD ["netdisco-mcp-server"]
