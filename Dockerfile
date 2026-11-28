# Uma imagem para os dois processos: a API (que também serve o site) e o worker de alertas.

# --- Estágio 1: build do frontend ---
FROM node:24-alpine AS frontend
WORKDIR /frontend
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --no-fund --no-audit
COPY frontend/ ./
RUN npm run build

# --- Estágio 2: aplicação ---
FROM python:3.13-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1 PIP_DISABLE_PIP_VERSION_CHECK=1
WORKDIR /app
RUN useradd --create-home --uid 10001 doseguia
COPY backend/pyproject.toml ./
COPY backend/src ./src
RUN pip install .
COPY backend/alembic.ini ./
COPY backend/migrations ./migrations
COPY --from=frontend /frontend/dist ./static
ENV DOSEGUIA_DIRETORIO_ESTATICO=/app/static
USER doseguia
EXPOSE 8000
