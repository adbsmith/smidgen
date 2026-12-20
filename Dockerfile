# The front end, built into plain files
FROM node:24-slim AS frontend
WORKDIR /build
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY frontend/ ./
RUN npm run build

# The server, which also hands out those files. The tag isn't pinned to a patch
# release, so rebuilding with --pull brings in security fixes.
FROM python:3.13-slim
WORKDIR /app

# Runs as an ordinary user. 1000 is the usual ID of the first one on Linux,
# which makes a folder on the host easy to use in place of the volume.
RUN groupadd --gid 1000 app && useradd --uid 1000 --gid app --create-home app

COPY backend/requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt

COPY backend/ ./
COPY --from=frontend /build/dist ./app/static

# Everything worth keeping goes here: the database, and copies of it from before updates
RUN mkdir /data && chown app:app /data
# Only .github/workflows/release.yml sets this, so that the app can tell a
# release from what someone built from the code
ARG RELEASED=false
ENV DATA_DIR=/data PYTHONUNBUFFERED=1 RELEASED=$RELEASED
LABEL org.opencontainers.image.title="Smidgen" \
  org.opencontainers.image.description="A self-hosted food diary that counts vitamins and minerals, not just calories" \
  org.opencontainers.image.source="https://github.com/adbsmith/smidgen" \
  org.opencontainers.image.licenses="MIT"
USER app
EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=10s --start-period=40s --retries=3 \
  CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health', timeout=5)"]

# One process: the limits on wrong passwords and Mealie's pictures are kept in
# memory, so several would each have their own. By default, it closes a
# connection after 5 seconds without a request. When an iPhone sends something
# just then, it gives up and says that the server can't be reached.
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--timeout-keep-alive", "75"]
