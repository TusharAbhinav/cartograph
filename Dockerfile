# syntax=docker/dockerfile:1

# ---- build the frontend ----
FROM node:20-alpine AS web-build
WORKDIR /web
COPY web/package.json web/package-lock.json ./
RUN npm ci
COPY web/ ./
# Same origin as the API in the single-container image below, so the
# frontend calls bare paths ("/status", "/wiki", ...) with no "/api" prefix
# and no proxy or CORS setup is needed. See web/src/lib/api.ts.
ENV VITE_API_BASE=""
RUN npm run build

# ---- backend, serving the built frontend ----
FROM python:3.11-slim
WORKDIR /app

# git: ingest/remote.py shells out to it to clone/fetch a repo given a URL.
RUN apt-get update && apt-get install -y --no-install-recommends git \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY __init__.py ./
COPY src ./src
COPY --from=web-build /web/dist ./web/dist

ENV PYTHONUNBUFFERED=1
EXPOSE 8000
CMD ["uvicorn", "src.cartograph.api.server:app", "--host", "0.0.0.0", "--port", "8000"]
