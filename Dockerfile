# syntax=docker/dockerfile:1
# ---------- etapa 1: dependencias (desde el lock de producción) ----------
FROM python:3.15-slim AS dependencias
ENV PIP_NO_CACHE_DIR=1 PIP_DISABLE_PIP_VERSION_CHECK=1
RUN python -m venv /opt/venv
COPY requirements.lock /tmp/requirements.lock
RUN /opt/venv/bin/pip install --no-cache-dir -r /tmp/requirements.lock

# ---------- etapa 2: imagen final ----------
FROM python:3.15-slim
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PATH="/opt/venv/bin:$PATH" \
    PYTHONPATH="/app" \
    DATABASE_URL="sqlite:////data/cotizaciones.db"

# PYTHONPATH=/app permite `fly ssh console -C "python -m app.cli listar"` desde cualquier carpeta.
# Usuario sin privilegios. El volumen de Fly se monta como root: el script de arranque
# le da /data al usuario `app` y baja privilegios antes de iniciar uvicorn.
RUN groupadd --system --gid 1000 app \
 && useradd --system --uid 1000 --gid app --no-create-home --shell /usr/sbin/nologin app \
 && mkdir -p /data && chown app:app /data

WORKDIR /app
COPY --from=dependencias /opt/venv /opt/venv
COPY pyproject.toml alembic.ini ./
COPY app ./app
COPY migrations ./migrations
COPY public ./public
COPY scripts/arranque.sh /usr/local/bin/arranque
RUN chmod 0755 /usr/local/bin/arranque && python -m compileall -q app migrations

EXPOSE 8080
ENTRYPOINT ["/usr/local/bin/arranque"]
# Un solo worker: SQLite tiene un único escritor y Fly corre una sola máquina.
CMD ["uvicorn", "--factory", "app.main:create_app", "--host", "0.0.0.0", "--port", "8080", "--workers", "1", "--no-server-header"]
