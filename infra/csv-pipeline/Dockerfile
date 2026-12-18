# syntax=docker/dockerfile:1@sha256:572cebbc2b15e6f84c077742952674889cb63cd5e9b80abdffcbe587b6f19183
# Official multi-platform manifests verified against registry.docker.io.
FROM node:24.21.0-bookworm-slim@sha256:d6aa754f16b3197301076f047b5def2f02ea1dbbc2ca920407d46d7ec7f87b20 AS web
WORKDIR /build/web
COPY web/package.json web/package-lock.json ./
RUN node --version && npm ci --ignore-scripts
COPY web/tsconfig.json web/vite.config.ts web/index.html ./
COPY web/src ./src
COPY web/public ./public
RUN npm run build

FROM python:3.14.10-slim-bookworm@sha256:e60ad028afdcdd14772a3d46decf0eaf616720f9102aeb4397a2045ff6718c3d AS dependencies
ENV UV_PYTHON_DOWNLOADS=never UV_PROJECT_ENVIRONMENT=/opt/venv UV_COMPILE_BYTECODE=1
WORKDIR /app
COPY pyproject.toml uv.lock ./
RUN python -c "import platform; assert platform.python_version() == '3.14.10'" \
    && python -m pip install --no-cache-dir uv==0.13.8 \
    && uv sync --locked --no-dev --group ml --group investigation --no-install-project

FROM python:3.14.10-slim-bookworm@sha256:e60ad028afdcdd14772a3d46decf0eaf616720f9102aeb4397a2045ff6718c3d AS runtime
RUN apt-get update \
    && apt-get install -y --no-install-recommends --only-upgrade \
        bsdutils=1:2.38.1-5+deb12u4 \
        libblkid1=2.38.1-5+deb12u4 \
        libmount1=2.38.1-5+deb12u4 \
        libsmartcols1=2.38.1-5+deb12u4 \
        libuuid1=2.38.1-5+deb12u4 \
        mount=2.38.1-5+deb12u4 \
        util-linux=2.38.1-5+deb12u4 \
        util-linux-extra=2.38.1-5+deb12u4 \
        libc-bin=2.36-9+deb12u15 \
        libc6=2.36-9+deb12u15 \
        libpam0g=1.5.2-6+deb12u3 \
        libpam-modules=1.5.2-6+deb12u3 \
        libpam-modules-bin=1.5.2-6+deb12u3 \
        libpam-runtime=1.5.2-6+deb12u3 \
        libzstd1=1.5.4+dfsg2-5+deb12u1 \
        login=1:4.13.1+dfsg1-0+deb12u1 \
        passwd=1:4.13.1+dfsg1-0+deb12u1 \
        zlib1g=1:1.2.13.dfsg-1+deb12u1 \
    && apt-get install -y --no-install-recommends libgomp1=12.2.0-14+deb12u1 \
    && printf '%s\n' \
        'pip==26.3.1 --hash=sha256:5a08f47025d7d2502ca1434017098ba9ad26ab253cbfde8065aa4accc0d22afb' \
        'setuptools==78.1.1 --hash=sha256:c3a9c4211ff4c309edb8b8c4f1cbfa7ae324c4ba9f91ff254e3d305b9fd54561' \
        > /tmp/runtime-build-tools.txt \
    && python -m pip install --no-cache-dir --require-hashes --no-deps --only-binary=:all: --upgrade -r /tmp/runtime-build-tools.txt \
    && rm /tmp/runtime-build-tools.txt \
    && python -m pip uninstall -y setuptools \
    && rm -rf /usr/local/lib/python3.14/site-packages/pip* /usr/local/lib/python3.14/ensurepip /usr/local/bin/pip* \
    && python -c "import importlib.util; assert importlib.util.find_spec('pip') is None; assert importlib.util.find_spec('setuptools') is None" \
    && rm -rf /var/lib/apt/lists/* \
    && groupadd --gid 10001 fraudlens \
    && useradd --uid 10001 --gid 10001 --no-create-home fraudlens \
    && mkdir -p /var/lib/fraudlens/db /var/lib/fraudlens/blobs \
    && chown -R 10001:10001 /var/lib/fraudlens
WORKDIR /app
ENV PATH=/opt/venv/bin:$PATH PYTHONPATH=/app/backend/src PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 HOME=/tmp APP_MODE=fixture \
    CSV_PIPELINE_ENABLED=true CSV_PIPELINE_WEB_ROOT=/app/web/dist \
    CSV_PIPELINE_DATABASE=/var/lib/fraudlens/db/pipeline.sqlite \
    CSV_PIPELINE_STORAGE_ROOT=/var/lib/fraudlens/blobs
COPY --from=dependencies /opt/venv /opt/venv
COPY pyproject.toml uv.lock ./
COPY web/package-lock.json ./web/package-lock.json
COPY backend/src ./backend/src
COPY backend/migrations/csv_pipeline ./backend/migrations/csv_pipeline
COPY specs/001-project-foundation/contracts/schemas.json ./specs/001-project-foundation/contracts/schemas.json
COPY specs/003-ai-investigation/contracts/ ./specs/003-ai-investigation/contracts/
COPY data/fixtures/cases.json ./data/fixtures/cases.json
COPY data/fixtures/simulation/ ./data/fixtures/simulation/
COPY --from=web /build/web/dist ./web/dist
USER 10001:10001
EXPOSE 8000
CMD ["python", "-m", "uvicorn", "fraudlens.main:app", "--host", "0.0.0.0", "--port", "8000", "--no-access-log"]
