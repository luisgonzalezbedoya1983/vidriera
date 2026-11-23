# Arquitectura y decisiones (ADR)

Registro corto de las decisiones de diseño. Cada ADR dice el contexto, la decisión y sus consecuencias.

## Vista general

```
Navegador (celular)                         Servidor (Fly.io, 1 máquina)
──────────────────                          ─────────────────────────────────────────────
public/index.html + js/*.js  ── JSON ──▶    FastAPI
  editor, lista, catálogo, ajustes            middlewares: cabeceras/CSP · límite de cuerpo · origen
  pdf/ (clásica, profesional) ◀─ snapshot ─   /api/*  → requerir_sesion → router → servicio → repositorio
  pdf-lib (vendor)                            SQLAlchemy 2 ─▶ SQLite /data/cotizaciones.db (WAL)
  service worker (solo estáticos)             Alembic al arrancar
```

Capas del backend, por módulo de dominio (`app/modules/<dominio>/`):

- **router**: HTTP delgado (validación con Pydantic, inyección de dependencias). No tiene lógica.
- **service**: reglas de negocio y límites de transacción (`commit`). Lanza errores de dominio
  (`NoEncontrado`, `Conflicto`, `DatosInvalidos`…), nunca respuestas HTTP.
- **repository**: consultas SQLAlchemy. No conoce HTTP ni reglas de negocio.
- **models / schemas**: tablas y contratos de entrada/salida.

Un módulo usa a otro **a través de su servicio** (cotizaciones → catálogo, cotizaciones → configuración),
nunca de su repositorio.

---

## ADR-001 · Python 3.15 + FastAPI en lugar de Node/Express

- **Contexto:** la especificación original pedía Node 20 + Express + better-sqlite3. El negocio decidió Python.
- **Decisión:** FastAPI + Uvicorn (1 worker), SQLAlchemy 2 con tipos `Mapped[]`, Pydantic 2 para validar.
  Python 3.15 en local y en la imagen (`python:3.15-slim`) para que lo probado sea lo que corre.
- **Consecuencias:** las pruebas usan pytest + TestClient en lugar de `node --test`. El frontend no cambia
  de tecnología: HTML/CSS/JS sin compilar.

## ADR-002 · SQLite hoy, PostgreSQL posible mañana

- **Decisión:** todo el acceso pasa por SQLAlchemy sin SQL propio de SQLite. Lo único específico
  (PRAGMAs `journal_mode=WAL`, `foreign_keys=ON`, `busy_timeout`, `synchronous=NORMAL` y `BEGIN IMMEDIATE`)
  se registra en `core/db.py` **solo si el dialecto es sqlite**. Fechas con zona (`FechaHoraUTC`),
  JSON portable (`JSON` → `JSONB` en PG), nombres de restricciones estables (convención de nombres).
- **Consecuencias:** para pasar a PG: `DATABASE_URL=postgresql+psycopg://…`, agregar `psycopg[binary]` a
  `pyproject.toml` y `make lock`; las migraciones ya son portables (Alembic en modo batch solo en SQLite).

## ADR-003 · Consecutivo atómico con tabla `secuencias`

- **Decisión:** `UPDATE secuencias SET valor = valor + 1 WHERE nombre = 'cotizaciones' RETURNING valor`
  dentro de la misma transacción que inserta la cotización. En SQLite las peticiones que escriben abren
  la transacción con `BEGIN IMMEDIATE` (la dependencia `obtener_db` lo decide por el método HTTP), así
  no hay "database is locked" al pasar de lectura a escritura. `numero` además es `UNIQUE`.
- **Consecuencias:** sin números repetidos (probado con 40 peticiones HTTP simultáneas contra un servidor
  real y con dos motores/hilos sobre el mismo archivo). Los números de cotizaciones eliminadas no se
  reutilizan (puede haber huecos, como en un talonario). El número de versión de un PDF usa el mismo
  patrón sobre `cotizaciones.envios`.

## ADR-004 · Dinero como enteros

- **Decisión:** pesos colombianos como `BIGINT`; Pydantic con `int` estricto (rechaza `12.5` y `"1000"`),
  `0 ≤ valor ≤ 999.999.999.999`. El formato `$23.443.000` se hace solo al mostrar (JS `money`, Python
  `formatear_pesos`).

## ADR-005 · Concurrencia optimista en `PUT /api/cotizaciones/{id}`

- **Decisión:** columna `version` con `version_id_col` del ORM. El cliente envía la `version` que editó;
  si no coincide (otro celular guardó antes) responde **409** con
  `codigo = "version_desactualizada"` y un mensaje en español. La comprobación se repite en el `UPDATE`
  (`WHERE version = :v`), así que no hay carrera entre leer y escribir.
- **Consecuencias:** nadie pisa cambios ajenos sin saberlo. La interfaz sugiere abrir de nuevo la
  cotización o "Usar como base" para no perder lo escrito. Generar un PDF no cambia `version`.

## ADR-006 · Versiones inmutables con el documento ya resuelto

- **Decisión:** `POST /api/cotizaciones/{id}/versiones` congela un **documento**: datos de la cotización +
  textos resueltos (configuración + sobrescrituras de la cotización) + plantilla + datos del negocio +
  firma + fecha "Válida hasta" calculada. El navegador dibuja el PDF **desde ese documento**, tanto al
  generarlo como al volver a descargarlo.
- **Consecuencias:** volver a descargar una versión da exactamente el mismo PDF aunque después cambien la
  cotización, la plantilla por defecto o los textos (hay prueba). No hay rutas para editar ni borrar
  versiones y el ORM lo impide (`before_update`/`before_delete` lanzan `VersionInmutable`).
  El PDF no se guarda en el servidor (se regenera, pesa ~80 KB y el servidor queda liviano).

## ADR-007 · Preparado para clientes (`cliente_id` futuro)

- **Decisión:** por ahora `cliente`, `empresa` y `cedula` son texto en la cotización. Cuando exista el
  módulo `clientes`, una migración agrega `cotizaciones.cliente_id` (FK opcional, `ON DELETE SET NULL`).
  Los textos se conservan como "lo que se imprimió" (si el cliente cambia de nombre, las cotizaciones
  viejas no cambian). Ver README → "Cómo agregar un módulo nuevo".

## ADR-008 · Totales alternativos en tabla propia

- **Contexto:** cotizaciones reales con dos totales ("TOTAL VIDRIO TRANSPARENTE" / "TOTAL CON VIDRIO ESPEJO").
- **Decisión:** tabla `cotizacion_totales (cotizacion_id, orden, etiqueta, valor)`, igual que los ítems, y un
  interruptor `mostrar_total` (por defecto activo) para la fila TOTAL principal. Si se oculta, debe haber al
  menos un total alternativo (validación). En la lista se muestra el TOTAL o, si está oculto, el primer
  alternativo.
- **Por qué tabla y no JSON:** valores enteros validados por la base, mismo patrón que los ítems, se
  pueden consultar y exportar sin parsear JSON, y migra limpio a PG.

## ADR-009 · Búsqueda sin tildes con columna normalizada

- **Decisión:** columna `busqueda` = texto normalizado (NFD sin marcas, `casefold`, espacios colapsados) con
  nombre, empresa, cédula, proyecto, número (`001` y `1`) y fecha (`2026-11-14`, `14 nov 2026`,
  `14/11/2026`). Cada término de la consulta se busca con `LIKE` (comodines escapados); todos deben
  coincidir. Portable (no depende de extensiones como `unaccent`).

## ADR-010 · Catálogo de productos que se alimenta solo

- **Decisión:** módulo `catalogo` (semilla del futuro "Productos y precios"). Al guardar una cotización,
  el servicio de cotizaciones llama a `CatalogoServicio.registrar_usos` con el **detalle** y el valor de
  cada ítem (nunca la cantidad/medidas). Deduplica por `clave = sha256(texto normalizado)` (índice único
  portable aunque el texto sea largo). `veces_usado` sube solo cuando el detalle es nuevo en esa
  cotización (guardar varias veces no infla). Guarda `ultimo_uso` y `ultimo_valor` (pista, no se rellena
  solo). Eliminar = marca `ignorado` (no vuelve a aparecer al aprender); ocultar = no se sugiere pero
  sigue contando. Semilla con migración de datos (0002) con las descripciones de los dos ejemplos, sin
  las medidas que venían dentro del texto.

## ADR-011 · Textos del PDF configurables y plantillas

- **Decisión:** `TextosPdf` (Pydantic) define cada texto fijo con su valor por defecto y su título.
  `GET /api/config/esquema` lo expone y la interfaz arma los formularios sola: agregar un texto es agregar
  un campo. Cada cotización guarda solo sus diferencias (`textos_personalizados`, JSON). Plantillas de PDF
  en `public/js/pdf/` (`clasica` = prototipo sin cambios; `profesional` = propuesta) registradas en
  `pdf/index.js`; la plantilla se elige en Ajustes y se puede cambiar por cotización.
- **Consecuencias:** sin empresa ni totales alternativos, la plantilla clásica produce **el mismo PDF que
  `makePdf` del prototipo** (verificado comparando los flujos de contenido: idénticos salvo la fecha de
  creación del archivo).

## ADR-012 · Autenticación: una contraseña del negocio

- **Decisión:** `APP_PASSWORD` (secreto de Fly) comparada en tiempo constante (`hmac.compare_digest` sobre
  SHA-256, así ni la longitud se filtra). Sesión = cookie `sesion` firmada con itsdangerous y
  `SESSION_SECRET`: `HttpOnly`, `Secure` (configurable con `COOKIE_SECURE` para desarrollo),
  `SameSite=Lax`, 30 días. El token lleva una huella de la contraseña: **cambiar la contraseña cierra
  todas las sesiones**. Límite de 5 intentos por minuto por IP, en memoria (1 máquina); detrás de Fly se
  usa `Fly-Client-IP` solo si `TRUST_FLY_CLIENT_IP=true` (así no se puede falsificar fuera de Fly).
- Todas las rutas registradas en `app/api.py` exigen sesión (dependencia a nivel de router); la única
  pública es `POST /api/login` (y `/healthz` fuera de `/api`). Una prueba recorre todas las rutas.

## ADR-013 · Defensa en profundidad

- CSP propia sin `unsafe-inline` (todo el JS y CSS en archivos; sin `style=` en el HTML), `frame-ancestors
  'none'`, `nosniff`, `Referrer-Policy: no-referrer`, HSTS cuando la cookie es segura, `Cache-Control:
  no-store` en `/api`.
- Límite de tamaño del cuerpo (256 KB, también sin `Content-Length`) y validación estricta (campos
  desconocidos prohibidos, longitudes y cantidad de ítems máximas).
- Verificación de origen en peticiones que modifican datos (`Origin`/`Sec-Fetch-Site`), además de SameSite.
- El frontend nunca usa `innerHTML` con datos: todo se crea con `textContent`/nodos.
- CSV protegido contra inyección de fórmulas (celdas que empiezan con `= + - @` llevan `'`).
- Contenedor: el proceso corre como usuario `app` (uid 1000); el script de arranque solo ajusta el dueño
  de `/data` (el volumen de Fly se monta como root) y baja privilegios con `setpriv`.

## ADR-014 · Frontend sin compilar y PWA

- **Decisión:** módulos ES (`app.js`, `api.js`, `estado.js`, `editor.js`, `lista.js`, `catalogo.js`,
  `ajustes.js`, `sugerencias.js`, `compartir.js`, `pdf/*`). pdf-lib se carga solo al generar el primer PDF.
  Fuente Archivo servida localmente. Service worker con "primero la red" solo para estáticos (nunca `/api`).
  Colores con variables CSS y modo oscuro con `prefers-color-scheme` + selector en Ajustes (sin
  `light-dark()`, que no existe en celulares algo viejos).

## ADR-015 · Errores en un solo lugar y en español

- `core/errores.py` traduce errores de dominio, de validación (mensajes por tipo de error de Pydantic) y
  HTTP a `{"error": {"codigo", "mensaje", "campos"?}}`. Los 500 se registran en el log y el usuario ve
  "Ocurrió un error inesperado".

## ADR-016 · Dependencias bloqueadas

- `pyproject.toml` con rangos compatibles; `requirements.lock` y `requirements-dev.lock` con versiones
  exactas generadas por `scripts/lock.py` (resolvedor de pip, `--dry-run --report`). Docker instala el lock
  de producción. No se usan hashes porque el lock se genera en macOS y la imagen es Linux (los hashes de
  las *wheels* difieren por plataforma).

## ADR-017 · Región de Fly.io: `iad` (Ashburn, Virginia)

- **Contexto:** la especificación pedía `bog` (Bogotá), pero Fly.io ya no ofrece esa región
  (`fly platform regions`, noviembre de 2026). En Sudamérica solo queda `gru` (São Paulo).
- **Decisión:** `iad`. Es la región más barata (multiplicador 1.0 frente a 1.615 de `gru`) y la misma de
  las otras apps de la cuenta. Desde Colombia la latencia es similar o mejor que hacia São Paulo, porque el
  tráfico suele pasar por Miami.
- **Consecuencias:** la máquina y el volumen quedan atados a `iad`. Para cambiar de región hay que crear un
  volumen nuevo en la otra región y restaurar la base desde un respaldo.
