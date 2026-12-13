# Falcon Follow-up, Django version, as one container: Daphne serves the API, the chat WebSocket and the built page.
# Built for the public online demo (DEMO_MODE=1, made-up data only). See DEPLOY.md.

# ---- 1. Build the page (Vite) ----
FROM node:22-slim AS page
WORKDIR /app/frontend
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY frontend/ ./
# 1 = the demo page: demo buttons, banner and credit, no calls, no support emails, no university logo.
ARG VITE_DEMO_MODE=1
ENV VITE_DEMO_MODE=${VITE_DEMO_MODE}
RUN npm run build \
 && if [ "$VITE_DEMO_MODE" = "1" ]; then rm -f dist/assets/bgsu-falcon.png dist/assets/login-stadium-photo.jpg dist/assets/README.md; fi

# ---- 2. The server ----
FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1 \
    COACH_ENV_FILE=/nonexistent.env DEMO_RESET_ALLOWED=1 \
    FRONTEND_DIST=/app/frontend/dist \
    COACH_FILM_DIR=/app/runtime/film NOTE_FILES_DIR=/app/runtime/note-files
WORKDIR /app
COPY backend_django/requirements.txt backend_django/requirements-postgres.txt backend_django/
RUN pip install -r backend_django/requirements.txt -r backend_django/requirements-postgres.txt
COPY backend/ backend/
COPY backend_django/ backend_django/
COPY data/demo.json data/categories.json data/
COPY data/synthetic/ data/synthetic/
COPY --from=page /app/frontend/dist /app/frontend/dist
COPY start.sh /app/start.sh
RUN chmod +x /app/start.sh && useradd --create-home app && mkdir -p /app/runtime && chown -R app /app
USER app
WORKDIR /app/backend_django
# collectstatic needs a key to import settings; the real key comes from the host at run time.
RUN DJANGO_SECRET_KEY=build-only python manage.py collectstatic --noinput -v0
EXPOSE 10000
CMD ["/app/start.sh"]
