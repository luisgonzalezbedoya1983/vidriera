# Cambios

Todos los cambios importantes de este proyecto se registran aquí.

El formato sigue [Keep a Changelog](https://keepachangelog.com/es-ES/1.1.0/) y el proyecto usa
[versionado semántico](https://semver.org/lang/es/).

## [Sin publicar]

### Seguridad y privacidad

- Datos personales de ejemplo reemplazados por ficticios antes de publicar el código: la firma escaneada
  (semilla y prototipo) pasa a una firma genérica y el nombre y celular del representante pasan a
  "CAROLINA RIOS" / 3000000000. Producción no cambia: sus datos ya están en la base de datos.

## [0.5.0] - 2026-11-24

### Corregido

- Al leer un documento cuyos totales llevan etiqueta (TOTAL VIDRIO TRANSPARENTE, TOTAL CON VIDRIO ESPEJO) se
  conservan todas las etiquetas y se oculta la fila TOTAL, con aviso.

### Cambiado

- **Ítems con cantidad entera y valor unitario.** Las medidas van dentro del detalle y no entran en ningún
  cálculo; el subtotal (cantidad × valor unitario) lo calcula siempre el servidor. La API ya no recibe `valor` ni
  cantidad en texto, y rechaza decimales, textos, booleanos, 0 y negativos.
- **PDF con 4 columnas** (Detalle | Cantidad | Valor unitario | Total) en las dos plantillas, con el encabezado
  "Valor unitario" configurable. Los valores grandes se achican para caber en su columna.
- **Las versiones enviadas antes se descargan idénticas** (3 columnas): el documento lleva su esquema (3) y el
  dibujo anterior quedó congelado en `clasica_v2.js` y `profesional_v2.js`.
- **IVA y descuento de una factura leída** (reemplaza la regla del ADR-024): el TOTAL es el total final que paga
  el cliente y SUBTOTAL, DESCUENTO e IVA son filas antes del TOTAL. Un IVA cuyo valor no se leyó no se inventa.
- **Catálogo:** nunca guarda medidas (al aprender, a mano o desde una lectura); `ultimo_valor` y `precio_base`
  son valores unitarios. Elegir una sugerencia conserva las medidas ya escritas.
- Borrador de factura: detalle con las medidas, cantidad entera y valor unitario; si no cuadra se conserva el
  total leído de la línea, la cantidad leída va al detalle y se avisa.
- Respaldo JSON formato 2. El CSV muestra cantidad × unitario = subtotal y separa las filas antes del TOTAL.
- El detalle admite hasta 6000 caracteres.

### Agregado

- Editor: cantidad, valor unitario y subtotal en vivo; "Sumar m²" lee las medidas del detalle. Aviso cuando los
  totales fijos ya no corresponden a los ítems, con "Volver al total automático".
- `cotizacion_totales.antes_del_total` y `GET /api/export_items.csv` (una fila por ítem).
- Migración 0006 con datos (los totales no cambian y no se pierde texto) y conversión de los borradores guardados
  en el navegador. ADR-025.

### Corregido

- La barra inferior cortaba los totales grandes a 360 px.

## [0.4.0] - 2026-11-24

### Agregado

- **Crear una cotización desde una factura o cotización manual:** se lee la foto o el PDF y se abre un borrador
  lleno en el editor, con avisos e ítems dudosos resaltados. No se guarda solo.
- La lectura reconoce tipo y número de documento, cédula/NIT, ciudad, obra, fecha normalizada, condiciones,
  valor unitario, cantidad numérica, subtotal, IVA, descuento y total. Prompt para letra de mano y talonarios.
- Rastro de origen: `cotizaciones.lectura_id` y `lecturas.cotizacion_id` (migración 0005).
- Pruebas de JavaScript del mapeo (`make test-js`), `make borrador` y ADR-024.

### Cambiado

- Las condiciones leídas van en `condiciones` y ya no en `advertencias`.
- "Crear cotización con estos ítems" usa el mismo mapeo completo.

## [0.3.0] - 2026-11-23

### Agregado

- **Lectura de cotizaciones desde fotos o PDF** con Claude (Claude Haiku 5.5 por defecto): separa detalle y
  medidas, normaliza valores colombianos, marca la confianza de cada ítem y los totales leídos.
- Revisión de la lectura en el celular: ítems editables, "Agregar seleccionados al catálogo" con precio base
  y "Crear cotización con estos ítems".
- API: `GET /api/lecturas/config`, `POST /api/lecturas` (multipart, asíncrono), `GET /api/lecturas/{id}` y
  `POST /api/lecturas/{id}/catalogo`.
- Catálogo: `precio_base`, origen `lectura` y `lectura_id`; las sugerencias muestran precio base o último valor.
- Límite mensual de lecturas por empresa (10 por defecto) ajustable por el superadministrador.
- Migración 0004, `scripts/probar_lectura.py` (una lectura real manual) y ADR-022.

### Cambiado

- El origen "aprendido" del catálogo pasa a llamarse "cotizacion".

### Seguridad y privacidad

- Las fotos y los PDF leídos no se guardan: solo el resultado y el uso de la API.

### Corregido

- Si la cuenta de Anthropic llega a su límite de gasto, la lectura muestra un mensaje claro
  (`lectura_limite_cuenta`) en lugar de "El archivo no se pudo procesar", y no descuenta del límite
  mensual de la empresa.

## [0.2.1] - 2026-11-23

### Corregido

- La máquina de 256 MB se quedaba sin memoria: la CLI por `fly ssh` era terminada por el kernel (OOM)
  y cada inicio de sesión reservaba 64 MiB para argon2. Se agrega `swap_size_mb = 512` en `fly.toml` y
  argon2id pasa a los parámetros recomendados por OWASP (19 MiB, t=2, p=1), configurables (ADR-023).

## [0.2.0] - 2026-11-23

### Agregado

- **Usuarios y empresas (multiempresa).** Cada empresa tiene sus usuarios, cotizaciones, catálogo,
  configuración, consecutivo (empieza en 001), logo y firma, aislados por `empresa_id` en todas las tablas.
- Roles: superadministrador (plataforma), administrador (todo en su empresa) y vendedor (cotizaciones y
  catálogo), aplicados en el backend.
- Inicio de sesión con usuario y contraseña (argon2id), límites de intentos por IP y por usuario,
  contraseña temporal con cambio obligatorio y `POST /api/cuenta/password`.
- `/api/usuarios` (administrador) y `/api/admin/empresas` (superadministrador).
- Logo y firma por empresa (`/api/empresa/logo`, `/api/empresa/firma`), PNG o JPEG de hasta 512 KB.
- CLI de operación: `python -m app.cli crear-empresa | crear-usuario | restablecer-password | listar`
  y sus `make` equivalentes.
- Interfaz: login con usuario, pantalla de cambio de contraseña, empresa y usuario en el encabezado,
  Ajustes según el rol (mi cuenta, logo y firma con vista previa, usuarios, empresas).
- Migración 0003: todos los datos existentes pasan a la empresa "Aluvidrios del Eje".
- ADR-018 a ADR-021.

### Cambiado

- El borrador local se guarda por usuario y empresa.
- Las versiones guardan la referencia (sha256) del logo y la firma usados.
- Empresas nuevas arrancan con textos genéricos, firma desactivada y catálogo vacío.
- La exportación JSON/CSV es solo para administradores.

### Eliminado

- `APP_PASSWORD` (contraseña única del negocio).

### Seguridad

- La firma ya no se sirve como archivo público (`/img/firma.png`).
- Un recurso de otra empresa responde 404.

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

[Sin publicar]: https://example.invalid/compare/v0.4.0...HEAD
[0.4.0]: https://example.invalid/compare/v0.3.0...v0.4.0
[0.3.0]: https://example.invalid/compare/v0.2.0...v0.3.0
[0.2.0]: https://example.invalid/compare/v0.1.1...v0.2.0
[0.1.1]: https://example.invalid/compare/v0.1.0...v0.1.1
[0.1.0]: https://example.invalid/releases/tag/v0.1.0
