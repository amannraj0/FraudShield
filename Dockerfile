# syntax=docker/dockerfile:1.7
# ---- 1. build the website -------------------------------------------------
FROM node:22-alpine AS web
WORKDIR /web
COPY web/package.json web/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY web/ ./
RUN npm run build

# ---- 2. scoring API -------------------------------------------------------
FROM python:3.12-slim AS serve
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1 \
    PYTHONPATH=/app/src FRAUDSHIELD_ROUTING=shadow PORT=8000
# LightGBM needs the OpenMP runtime
RUN apt-get update && apt-get install -y --no-install-recommends libgomp1 && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY requirements/serve.txt requirements/serve.txt
RUN pip install -r requirements/serve.txt
COPY src/ src/
COPY serving_model/ serving_model/
COPY reports/drift/*.html reports/drift/
COPY --from=web /web/dist web/dist
RUN useradd --uid 10001 --create-home app && chown -R app /app
USER app
EXPOSE 8000
HEALTHCHECK --interval=15s --timeout=3s --start-period=10s CMD python -c "import urllib.request,os;urllib.request.urlopen(f'http://127.0.0.1:{os.environ[\"PORT\"]}/healthz',timeout=2)"
CMD ["sh", "-c", "exec uvicorn fraudshield.serving.app:app --host 0.0.0.0 --port ${PORT} --no-access-log --proxy-headers"]
