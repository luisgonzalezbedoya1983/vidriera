# Prompt: App de cotizaciones Aluvidrios del Eje en Fly.io

> Pega todo lo que sigue en Claude Code (o tu asistente de código), dentro de una carpeta vacía, y adjunta el archivo `index.html` del prototipo.

---

Quiero que crees un proyecto completo, listo para desplegar en mi cuenta de Fly.io, para una app web de cotizaciones de una vidriería (Aluvidrios del Eje, Pereira, Colombia). Todo el texto de la interfaz va en español de Colombia.

## Contexto

- El negocio tiene un computador muy viejo (2 GB de RAM) donde WhatsApp Web no carga. Por eso la app se usa sobre todo **desde el celular**: se llena la cotización, se genera el PDF y se comparte directo a WhatsApp.
- Adjunto `index.html`, un prototipo que ya funciona. Úsalo como **fuente de verdad** para:
  - La interfaz (pestañas "Cotización" y "Guardadas", tarjetas de ítems, barra inferior fija con total, "Guardar" y "Generar PDF").
  - **El formato exacto del PDF**, que está en la función `makePdf`: tamaño carta, logo arriba a la derecha, ciudad y fecha ("Pereira 14 Nov 2026"), "SEÑOR: …", C.C./NIT opcional, texto de entrada, tabla de 3 columnas (Detalle | Cantidad | Total) con filas que se parten entre páginas, fila TOTAL, condiciones, firma e información del representante legal. No cambies este diseño.
  - El logo y la firma, que vienen embebidos en base64 (constantes `LOGO` y `FIRMA`). Pásalos a archivos en `public/img/`.
  - La librería pdf-lib 1.17.1, que viene embebida. Sírvela como archivo propio (`public/vendor/pdf-lib.min.js`), sin CDN.
- En el prototipo los datos se guardan en `localStorage` o en el almacenamiento de Claude. En este proyecto deben guardarse **en el servidor**.

## Stack

- Node.js 20 LTS + Express (o Hono), sin framework de frontend: HTML, CSS y JS sin compilar en `public/`, partiendo del prototipo.
- SQLite con `better-sqlite3`, archivo en `/data/cotizaciones.db` (volumen de Fly). Usa `journal_mode=WAL`.
- El PDF se sigue generando **en el navegador** con pdf-lib, igual que en el prototipo (así el servidor queda liviano).
- Sin dependencias innecesarias.

## Funcionalidades

1. **Cotizaciones**
   - Campos: cliente (nombre), cédula o NIT, proyecto, ciudad, fecha, texto de entrada, ítems (detalle, cantidad/medidas en texto multilínea, valor en pesos), total manual opcional, condiciones.
   - Número consecutivo (001, 002, …) **asignado por el servidor de forma atómica** al guardar por primera vez.
   - Total automático (suma de ítems) o manual.
   - Botón "Sumar m²" que lee líneas tipo `2.90x3.40=1` y agrega el total en m², como en el prototipo.
   - Valores en formato colombiano: `$23.443.000`.
2. **Guardadas**: lista ordenada por última modificación, con búsqueda por nombre, cédula, proyecto, número o fecha. Por cada una: "Abrir y editar" (se modifica la misma cotización), "Usar como base" (copia con número nuevo) y "Eliminar" (borrado lógico, con confirmación en la página).
3. **Historial de versiones**: cada vez que se genera un PDF, guarda una versión inmutable (copia completa de la cotización, fecha y hora, total). En la cotización abierta muestra "Versiones enviadas" y permite volver a descargar cualquiera.
4. **Compartir**: después de generar el PDF, el botón "Enviar por WhatsApp" usa `navigator.share({ files: [pdf] })` cuando el navegador lo permite. Si no, descarga el archivo. Nombre del archivo: `COTIZACION_<PROYECTO o CLIENTE en mayúsculas, sin tildes>_<NNN>.pdf`.
5. **Datos fijos del negocio** (editables en una sección de ajustes y guardados en el servidor): ciudad por defecto, texto de entrada, condiciones por defecto, cargo, nombre y teléfono del representante, e incluir o no la firma. Valores iniciales: Pereira; "A Continuación, el detallado del servicio solicitado:"; las 4 condiciones del prototipo; REPRESENTANTE LEGAL; MAURICIO GONZALEZ; 3207380648.
6. **Borrador local**: lo que se está escribiendo se guarda en `localStorage` para no perderlo si se cierra el navegador, y se muestra "cambios sin guardar".
7. **PWA**: `manifest.webmanifest` e íconos generados a partir del logo, para instalarla en la pantalla de inicio del celular. Que se vea bien en pantallas de 360 px.
8. **Exportar respaldo**: en ajustes, un botón que descargue todas las cotizaciones en JSON y otro en CSV (para abrir en Excel).

## Seguridad

Las cotizaciones contienen nombres y cédulas, así que la app no puede quedar abierta al público:
- Inicio de sesión con una contraseña única del negocio, guardada como secreto de Fly (`APP_PASSWORD`), comparada en tiempo constante.
- Sesión con cookie `httpOnly`, `secure` y `sameSite=lax`, firmada con `SESSION_SECRET`, que dure 30 días.
- Límite de intentos de inicio de sesión (por ejemplo 5 por minuto por IP).
- Todas las rutas `/api/*` exigen sesión. Valida y limita el tamaño de los datos que llegan.
- Cabeceras básicas de seguridad (helmet o equivalente) con una CSP que permita los scripts propios.

## API

- `POST /api/login`, `POST /api/logout`
- `GET /api/cotizaciones?q=` · `GET /api/cotizaciones/:id` · `POST /api/cotizaciones` · `PUT /api/cotizaciones/:id` · `DELETE /api/cotizaciones/:id`
- `POST /api/cotizaciones/:id/versiones` · `GET /api/cotizaciones/:id/versiones`
- `GET /api/config` · `PUT /api/config`
- `GET /api/export.json` · `GET /api/export.csv`
- `GET /healthz` (sin sesión)

Migraciones SQL versionadas que se ejecuten solas al arrancar.

## Fly.io

- `Dockerfile` multi-stage con `node:20-slim` (compila `better-sqlite3`).
- `fly.toml` con:
  - región primaria `bog` (Bogotá),
  - `internal_port = 8080`, `force_https = true`,
  - volumen `datos` montado en `/data`,
  - **una sola máquina** (SQLite no se replica), `auto_stop_machines = "stop"`, `auto_start_machines = true`, `min_machines_running = 0`,
  - health check HTTP en `/healthz`,
  - VM `shared-cpu-1x` con 256 MB.
- `README.md` en español con los comandos exactos, en orden:
  1. `fly launch --no-deploy` (o `fly apps create` si ya hay `fly.toml`)
  2. `fly volumes create datos --size 1 --region bog`
  3. `fly secrets set APP_PASSWORD=... SESSION_SECRET=$(openssl rand -hex 32)`
  4. `fly deploy`
  5. cómo ver logs, hacer respaldo (`fly ssh sftp get /data/cotizaciones.db`), restaurar y cambiar la contraseña.
  6. Que las instantáneas automáticas del volumen dependen de la configuración de Fly y que conviene descargar el respaldo JSON de vez en cuando.

## Calidad

- Pruebas con `node --test` para la API: login, crear, editar, número consecutivo sin duplicados con peticiones simultáneas, versiones, búsqueda, borrado lógico y exportación.
- Un script `npm run dev` que use `./data` local en vez de `/data`.
- Antes de terminar: levanta la app en local, crea la cotización de ejemplo de abajo, genera el PDF y confirma que se ve igual al del prototipo (2 páginas, filas partidas, total, firma).

Cotización de ejemplo (proyecto CAFELIA, cliente "Arq. Diego Hernández", Pereira, 14 Nov 2026):
1. "Cuerpos fijos en ref 1101 tubular ½ x ½ con adaptador y pisa vidrio plano color negro, vidrio laminado 3+3 incoloro, con alfajías y sellos." · medidas 6.85x3.40=1, 6.00x.80=1, 3.20x.80=1, 2.90x3.40=1, 2.90x3.00=1, 3.40x10.00=1, "Total 6 cuerpos fijos", "78.68 m²" · $23.443.000
2. "Puerta ventana ref 7038 cuadrado monumental color negro con chapa, manija, rodamientos en acero, empaques y sellos" · 3.40x3.00=1, "10.00 x 3.00 total", 2, "40.20m²" · $17.357.000
3. "Ventanería en aluminio ref 8025 color negro vidrio laminado 3+3 incoloro con mosquitero" · "18 unidades" y 18 medidas · $33.000.000

Al terminar, dame un resumen de la estructura de archivos y los comandos para desplegar.
