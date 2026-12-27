FROM node:24-slim AS web
WORKDIR /src
COPY web/angular/package.json web/angular/package-lock.json web/angular/
RUN cd web/angular && npm ci --no-audit --no-fund
COPY web ./web
COPY server/static ./server/static
RUN cd web/angular && NG_CLI_ANALYTICS=false npm run build

FROM python:3.12-slim
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
WORKDIR /app
COPY requirements.txt requirements-server.txt ./
RUN pip install --no-cache-dir -r requirements-server.txt
COPY geo_agent ./geo_agent
COPY server ./server
COPY --from=web /src/server/static/ng ./server/static/ng
RUN useradd --system app
USER app
EXPOSE 8080
CMD ["sh", "-c", "uvicorn server.app:app --host 0.0.0.0 --port ${PORT:-8080}"]
