#!/bin/sh
# Punto de entrada del contenedor: prepara /data (volumen de Fly) y ejecuta la app como `app`.
set -eu
if [ "$(id -u)" = "0" ]; then
  mkdir -p /data
  chown app:app /data
  find /data -maxdepth 1 -name 'cotizaciones.db*' -exec chown app:app {} +
  exec setpriv --reuid=app --regid=app --init-groups -- "$@"
fi
exec "$@"
