# Cambios

Todos los cambios importantes de este proyecto se registran aquí.

El formato sigue [Keep a Changelog](https://keepachangelog.com/es-ES/1.1.0/) y el proyecto usa
[versionado semántico](https://semver.org/lang/es/).

## [Sin publicar]

## [0.1.1] - 2026-11-23

### Corregido

- Región de Fly.io cambiada de `bog` (Bogotá, ya no disponible en Fly) a `iad` (Ashburn, Virginia) en
  `fly.toml` y en el README (ADR-017).
- Las pruebas de `/healthz` y `/api/version` leen la versión del proyecto en lugar de un número fijo.

## [0.1.0] - 2026-11-23

### Agregado

- Backend en Python 3.15 con FastAPI, SQLAlchemy 2, Alembic y Pydantic 2, organizado por módulos de
  dominio (auth, cotizaciones, configuración, catálogo, exportación) con capas router → servicio →
  repositorio.
- Base de datos SQLite en `/data/cotizaciones.db` (WAL, claves foráneas, `busy_timeout`), portable a
  PostgreSQL; migraciones versionadas que se aplican solas al arrancar (0001 inicial, 0002 catálogo).
- Cotizaciones con consecutivo atómico, empresa opcional, total automático o manual, totales alternativos
  con interruptor de la fila TOTAL, borrado lógico, búsqueda sin tildes y concurrencia optimista (409).
- Versiones enviadas inmutables con el documento del PDF ya resuelto (textos, plantilla, datos del
  negocio), para volver a descargar exactamente el mismo PDF.
- Plantillas de PDF `clasica` (idéntica al prototipo) y `profesional` (encabezado con datos del negocio,
  número y vigencia, tabla con encabezado repetido, totales a la derecha, pie "Página X de Y").
- Textos del PDF configurables con valores por defecto y sobrescritura por cotización; plantillas de
  condiciones con nombre ("Estándar 15 días", "Rápida 8 días").
- Catálogo de productos que aprende del detalle de los ítems guardados, con sugerencias al escribir,
  favoritos, ocultos, eliminados (ignorados) y semilla inicial.
- Configuración del negocio editable; respaldo en JSON (completo) y CSV para Excel (BOM UTF-8, `;`).
- Inicio de sesión con contraseña única, cookie firmada de 30 días, límite de 5 intentos por minuto,
  CSP estricta, límite de tamaño de las peticiones y verificación de origen.
- Interfaz web para celular basada en el prototipo: pestañas Cotización, Guardadas y Catálogo; Ajustes;
  borrador local; compartir por WhatsApp; PWA con íconos y service worker; modo claro/oscuro.
- Versión expuesta en `/healthz` y `/api/version`.
- Dockerfile (python:3.15-slim, usuario sin privilegios) y `fly.toml` (Bogotá, una máquina, volumen
  `datos`, apagado automático, health check).
- Pruebas (pytest), ruff, mypy estricto, pre-commit, Makefile y archivos de bloqueo de dependencias.

[Sin publicar]: https://example.invalid/compare/v0.1.1...HEAD
[0.1.1]: https://example.invalid/compare/v0.1.0...v0.1.1
[0.1.0]: https://example.invalid/releases/tag/v0.1.0
