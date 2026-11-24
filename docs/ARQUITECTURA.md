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
  cada ítem (nunca las medidas; desde la 0.5.0 el valor es unitario y el detalle se limpia, ADR-025). Deduplica por `clave = sha256(texto normalizado)` (índice único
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
- **Consecuencias** (desde la 0.5.0 vale para `clasica_v2.js`, la de 3 columnas, ADR-025): sin empresa ni totales
  alternativos, la plantilla clásica produce **el mismo PDF que
  `makePdf` del prototipo** (verificado comparando los flujos de contenido: idénticos salvo la fecha de
  creación del archivo).

## ADR-012 · Autenticación: una contraseña del negocio

> **Reemplazado** en la 0.2.0 por ADR-019 (usuarios con argon2id) y ADR-021 (retiro de APP_PASSWORD).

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

## ADR-018 · Multiempresa con aislamiento en la arquitectura

- **Contexto:** se quiere un usuario de pruebas sin tocar los datos de Aluvidrios y, después, vender la app
  a otras vidrierías.
- **Decisión:** una sola base con `empresa_id` NOT NULL (FK a `empresas`, índice) en TODAS las tablas de
  dominio, incluidas las hijas (ítems, totales, versiones), y restricciones únicas por empresa
  (`(empresa_id, numero)`, `(empresa_id, clave)`; configuración y secuencias con PK por empresa).
  El aislamiento no depende de acordarse de filtrar en cada consulta:
  - la dependencia `contexto_actual` (todas las rutas de /api) entrega `ContextoActual` (usuario,
    `empresa_id`, rol) sacado de la sesión;
  - los servicios reciben el contexto y construyen repositorios que heredan de `RepositorioEmpresa`,
    que exige `empresa_id` y filtra cada consulta (`_de_empresa`); no hay `db.get()` en repositorios de
    dominio (una prueba de arquitectura lo revisa);
  - un recurso de otra empresa responde **404** (no 403), para no revelar que existe;
  - `tests/test_aislamiento.py` recorre TODAS las rutas con `{id}` (y falla si aparece una ruta nueva
    sin cubrir) y prueba búsqueda, catálogo, sugerencias, exportación, configuración y archivos.
- **Superadmin:** administra la plataforma (`/api/admin/empresas`) pero en datos de dominio es un usuario
  más de SU empresa. Las rutas de plataforma no tocan cotizaciones ni catálogo de nadie.
- **Consecutivo por empresa:** la tabla `secuencias` tiene una fila por empresa; probado con concurrencia
  en dos empresas a la vez (cada una 1..N sin duplicados).
- **Migración 0003:** crea la empresa 1 (Aluvidrios) y le asigna todo lo existente; mueve los datos del
  negocio a `empresas`; carga logo y firma desde `app/modules/empresas/semillas/`. No crea usuarios
  (las contraseñas no van en el código). En SQLite se ejecuta con `PRAGMA foreign_keys=OFF` (el modo batch
  recrea tablas y, con las claves activas, borrar la tabla vieja dispararía los `ON DELETE CASCADE` de las
  hijas) y al final se verifica `PRAGMA foreign_key_check`. Probada con datos (0002 → 0003 sin pérdidas,
  consecutivo intacto) y en PostgreSQL con `alembic upgrade head --sql`. **Downgrade:** posible solo con
  una empresa; con varias falla a propósito antes de tocar nada (no hay forma de juntar consecutivos sin
  perder datos).
- **Consecuencias:** una tabla nueva de dominio debe llevar `empresa_id` y un repositorio que herede de
  `RepositorioEmpresa` (README → "Cómo agregar un módulo nuevo").

## ADR-019 · Usuarios con argon2id y sesiones revocables

- **Decisión:** usuarios con nombre único global (minúsculas), rol `superadmin | admin | vendedor`,
  contraseña con **argon2id** (`argon2-cffi`, perfil de bajo consumo del RFC 9106: t=3, m=64 MiB, p=4;
  re-hash automático si cambian los parámetros). Al iniciar sesión con un usuario inexistente se verifica
  un hash ficticio, para que el tiempo no revele si existe; el mensaje es el mismo ("Usuario o contraseña
  incorrectos"). Límites en memoria: 5 intentos/min por IP y 10 cada 15 min por usuario.
- **Sesión:** cookie firmada (itsdangerous, 30 días, HttpOnly, Secure, SameSite=Lax) con `usuario_id` y
  `sesion_version`. En cada petición se lee el usuario y su empresa: si el usuario o la empresa están
  inactivos, o la versión no coincide, la sesión no vale. Cambiar o restablecer la contraseña y desactivar
  al usuario suben `sesion_version`; desactivar la empresa corta a todos sus usuarios.
- **Contraseñas temporales:** las genera el servidor (16 caracteres sin ambiguos, ~93 bits), se muestran
  una sola vez y obligan a cambiarla: mientras tanto todo /api responde 403 `cambio_password_requerido`
  salvo `/api/sesion`, `/api/logout` y `/api/cuenta/password`. La nueva debe tener 10+ caracteres y no ser
  igual al usuario.
- **Permisos** con dependencias por rol (`solo_admin`, `solo_superadmin`) en el backend; la interfaz solo
  oculta lo que el rol no puede usar. El vendedor lee la configuración (el editor la necesita) pero no la
  cambia; no ve usuarios ni exportación; puede agregar y editar productos del catálogo, no eliminarlos.
  La empresa siempre conserva al menos un administrador activo; un admin no puede tocar a un superadmin.
- **CLI** (`python -m app.cli`): crear empresas y usuarios y restablecer contraseñas sin interfaz (primer
  despliegue, recuperación). Aplica migraciones antes y, dentro del contenedor, baja de root al usuario `app`.

## ADR-020 · Logo y firma por empresa, direccionados por contenido

- **Decisión:** tabla `empresa_archivos` (empresa_id, tipo, sha256, mime, ancho, alto, bytes `LargeBinary`,
  vigente). Cada subida es una fila nueva identificada por su sha256 y **nunca se sobrescribe**; `vigente`
  marca la que usan los PDF nuevos. El documento de cada versión guarda `logo`/`firma` como referencia
  `{sha256, mime, ancho, alto}` (o `null`), y el navegador las pide a `/api/empresa/archivos/{sha256}`
  (solo de la propia empresa, caché privada inmutable). Es la solución más simple que garantiza que
  cambiar o quitar el logo después no altere versiones viejas (hay prueba).
- Validación sin Pillow: tipo por firma de bytes (PNG/JPEG), dimensiones desde la cabecera (IHDR o SOF),
  máximo 512 KB (el límite general de 256 KB se amplía solo para esas dos rutas).
- **La firma ya no es pública:** salió de `public/img/` (cualquiera podía descargarla); ahora se sirve solo
  con sesión y solo a su empresa. El logo de la app sigue público como marca (encabezado, PWA, login).
- Una empresa sin logo o sin firma genera el PDF sin esa imagen. Las imágenes se ajustan a la caja sin
  deformarse; si tienen la proporción original, se usa la caja exacta y el PDF de Aluvidrios sigue siendo
  idéntico al del prototipo (verificado).
- Las versiones creadas antes de 0003 (esquema 1) reciben en la migración la referencia al logo y la firma
  originales (los mismos bytes, ahora semillas de la empresa 1): vuelven a dar el mismo PDF.

## ADR-021 · Retiro de APP_PASSWORD

- **Decisión:** se elimina la contraseña única del negocio (código, `.env.example`, README y pruebas).
  Solo queda `SESSION_SECRET` como secreto. Las cookies de la 0.1 dejan de valer (otra sal de firma).
- **Consecuencia operativa:** tras desplegar la 0.2.0 hay que crear los usuarios con la CLI (README →
  "Actualizar producción a 0.2.0"); `fly secrets unset APP_PASSWORD` limpia el secreto viejo.

## ADR-022 · Lectura de cotizaciones desde fotos con un proveedor de IA (Claude)

- **Contexto:** alimentar el catálogo (con precio base) a partir de cotizaciones viejas o de la competencia,
  fotografiadas o en PDF, muchas escritas a mano.
- **Proveedor:** API de Anthropic con el SDK oficial `anthropic` (2.x, sobre `httpx2`). Modelo por defecto
  **Claude Haiku 5.5** (`claude-haiku-5-5`, el más económico: US$0,10 / US$0,50 por millón de tokens de
  entrada / salida) con `output_config.effort = "low"`; admite imágenes, PDF y salida estructurada. Sin
  parámetro `thinking` (piensa de forma adaptativa; `budget_tokens` da 400).
- **Puerto y adaptador:** `ExtractorCotizaciones` (Protocol) con `extraer(archivo, mime)`. `ExtractorClaude`
  es la implementación real; `ExtractorFalso` es determinista para pruebas y desarrollo. Se elige por
  configuración; cambiar de proveedor o de modelo no toca el servicio, el router ni la interfaz.
- **Salida estructurada:** el esquema Pydantic `LecturaExtraida` (en español) se convierte con
  `anthropic.transform_schema` (el mismo esquema que usa `messages.parse`) y se envía en
  `output_config.format`. Se usa `messages.create` en lugar de `messages.parse` porque `parse` valida el JSON
  antes de devolver la respuesta: ante un rechazo o un corte por `max_tokens` lanzaría un error de validación
  sin dejar ver `stop_reason`. Aquí siempre se revisa `stop_reason` (`refusal`, `max_tokens`) y luego se valida
  con Pydantic.
- **Rechazos:** Claude Haiku 5.5 no tiene fallback del lado del servidor; un rechazo se convierte en "No se
  pudo leer esta imagen". Para `claude-sonnet-5-5` y `claude-opus-5-5` (conjunto explícito en el código) se
  agrega `betas=["server-side-fallback-2026-07-01"]` y `fallbacks="default"`.
- **Errores:** cadena tipada del SDK (`RateLimitError` → `BadRequestError` → `APIStatusError` →
  `APIConnectionError`) traducida a errores de dominio en español; tiempo de espera (120 s) y reintentos (2)
  del cliente del SDK, sin reintentos propios.
- **Prompt:** sistema fijo (sin fechas ni datos variables) con las reglas: letra manuscrita, filas partidas,
  valores colombianos (punto de miles, "mil", "millones"), no inventar (null + nota), ignorar firmas y logos,
  conservar la referencia (ref 744…) y separar detalle de medidas. La imagen o el documento va antes del texto.
- **Asíncrono:** `POST /api/lecturas` (multipart) crea la lectura `procesando` y la extracción corre en
  segundo plano (BackgroundTasks, hilo del pool, sesión de BD propia; 1 worker). El navegador consulta
  `GET /api/lecturas/{id}` cada 2 s. Una lectura que sigue `procesando` 10 minutos después (reinicio de la
  máquina) se marca como interrumpida.
- **Privacidad:** las cotizaciones tienen datos personales de terceros. **La imagen o el PDF NO se guardan**
  (ni en la base, ni en disco, ni en logs): se procesan en memoria y se descartan; solo queda el resultado
  extraído y el uso (modelo, tokens, request_id). El archivo sí se envía a un tercero (Anthropic) que lo
  procesa según sus condiciones de API; la interfaz lo dice antes de subir. Hay una prueba que busca el
  contenido de la foto en la base y no lo encuentra.
- **Costo y límites:** la foto se reduce en el navegador a 1568 px de lado largo (configurable con
  `LECTURA_MAX_LADO`, expuesto en `GET /api/lecturas/config`) y JPEG 0,85; archivo ≤ 8 MB; PDF ≤ 10 páginas;
  10 lecturas por empresa al mes por defecto (`LECTURA_LIMITE_MENSUAL_DEFECTO`, el superadmin lo ajusta por
  empresa). Cuentan todas las lecturas creadas (también las que fallan después de llamar a la API), para que
  reintentar no salte el límite; las rechazadas por validación local no cuentan. Estimado por lectura de una
  foto: ~2.500 tokens de entrada y ~1.000–2.000 de salida ≈ US$0,001 con Haiku 5.5 (≈ US$0,025 con Sonnet 5.5).
- **Catálogo:** `precio_base` (lo fija la persona) es distinto de `ultimo_valor` (se aprende al guardar
  cotizaciones). Agregar desde una lectura reusa la deduplicación; si el producto ya existe, el precio base
  solo cambia si la persona lo confirma, y un producto eliminado no vuelve sin preguntar. `origen` =
  `cotizacion | manual | lectura | semilla` y `lectura_id` opcional.

## ADR-023 · Memoria en la VM de 256 MB: swap y argon2 según OWASP

- **Contexto:** la VM `shared-cpu-1x` de 256 MB deja unos 210 MB útiles; uvicorn usa unos 83 MB. La CLI
  (`python -m app.cli`) necesita otros 80 MB y el kernel la mataba (OOM, código 137). Además, argon2id con
  64 MiB por verificación dejaba poco margen con dos inicios de sesión simultáneos.
- **Decisión:** `swap_size_mb = 512` en `fly.toml` (en disco; no cambia la tarifa de la máquina) y argon2id
  con los parámetros mínimos recomendados por OWASP: m = 19 MiB, t = 2, p = 1 (`ARGON2_*` configurables).
  Los hashes guardan sus parámetros, así que hashes viejos se siguen verificando.
- **Alternativa descartada por ahora:** subir a 512 MB de RAM, que casi duplica el costo por hora.

## ADR-024 · De una factura a mano a un borrador de cotización

- **Decisión:** un modo explícito ("🧾 Crear desde factura o cotización manual") lee el documento y abre en el
  editor un borrador NUEVO sin guardar. El mapeo es una función pura (`public/js/borrador.js`), la misma que usa
  "Crear cotización con estos ítems" en la revisión del catálogo, probada con `make test-js`.
- **Quién calcula:** el modelo solo copia; la aplicación calcula. `lecturas/reglas.py` (servidor): si falta el
  total de la línea, unitario × cantidad, con nota; si no coincide, se conserva lo leído, confianza media y nota.
- **Totales:** (a) total impreso = suma de ítems → automático; (b) distinto → manual con el valor impreso y aviso
  de la diferencia; (c) con IVA o descuento, la fila principal se rotula SUBTOTAL (texto del PDF solo de esa
  cotización) y DESCUENTO, IVA x% y TOTAL CON IVA van como totales alternativos, en el orden de la factura;
  (d) los demás totales con etiqueta se agregan tal cual (máximo 6). Tolerancia: 1 peso.
  **Reemplazado** en la 0.5.0: la regla (c) y la forma de los ítems están en el ADR-025.
  **Consecuencia:** en (c), Guardadas y la columna "Total" del CSV muestran el subtotal; el total con IVA queda
  como alternativo.
- **Fecha:** el modelo la normaliza (día/mes/año) en `fecha_iso`; sin año claro se usa la de hoy, con aviso.
- **Avisos:** plegable arriba y tarjetas resaltadas hasta editar el ítem; viven en memoria, no se guardan.
- **Cambios sin guardar:** se confirman antes de abrir la cámara; el borrador anterior solo se reemplaza si la
  lectura sale bien y nadie escribió mientras tanto (si escribió, se pregunta).
- **Origen:** `cotizaciones.lectura_id` (se fija una vez) y `lecturas.cotizacion_id` (la primera cotización
  guardada). Se validan por empresa: una lectura ajena responde 404 y no se guarda nada ni se gasta consecutivo.
- **Compatibilidad:** los campos nuevos del esquema tienen valor por defecto (las lecturas viejas siguen
  siendo válidas), pero al modelo se le exigen todos (`exigir_todos`).
- **Catálogo:** leer en modo borrador no lo toca; aprende al guardar la cotización, como siempre.

## ADR-025 · Cantidad entera × valor unitario, y el TOTAL es lo que paga el cliente

- **Decisión:** un ítem es `detalle` (con las medidas), `cantidad` (entero de 1 a 100.000) y `valor_unitario`
  (pesos o null). El subtotal es una propiedad calculada: no se guarda ni se acepta del cliente. Subtotal máximo
  por ítem: 999.999.999.999 (con 100 ítems la suma cabe en BIGINT y en un entero exacto de JavaScript). Los m²
  son informativos: se suman de las medidas del detalle (`public/js/medidas.js`) y no calculan nada.
- **Migración 0006 (los totales no cambian):** `valor` era el total de la línea. Si el texto viejo de cantidad es
  solo un entero n (1 a 100.000, sin ceros a la izquierda) y `valor` es divisible por n: cantidad n, unitario
  valor/n (con `valor` null, cantidad n y unitario null). Si no: cantidad 1, unitario = valor y el texto viejo
  completo al final del detalle (salvo vacío o "1"). Por eso el detalle admite 6000 (2000 + 3000 de antes). El
  navegador convierte los borradores locales con la misma regla (`items.js`). La vuelta atrás conserva totales.
- **Catálogo:** `ultimo_valor` y `precio_base` pasan a ser unitarios. La migración recalcula `ultimo_valor` solo si
  hay un ítem de la misma empresa con el mismo texto y ese total de línea; `precio_base` lo fijó la persona y no
  se toca. Los textos aprendidos antes con medidas no se reescriben (podrían fusionarse con otros o quedar
  vacíos), pero la interfaz los pega sin medidas y se limpian al editarlos.
- **El catálogo nunca guarda medidas:** `catalogo/limpieza.py` (función pura) quita dimensiones, áreas,
  longitudes y conteos antes de aprender, de agregar a mano y de agregar desde una lectura, y conserva lo que
  describe el producto ("ref 744", "½ x ½", "3+3", "4 mm"). Si no queda texto útil, no aprende. La misma regla
  está en JavaScript para no borrar las medidas al elegir una sugerencia; las dos corren los mismos casos
  (`tests/datos/medidas.json`). Es una heurística: un texto raro puede quedar con medidas o perder un número.
- **Documento versionado:** `documento.esquema` = 3. `makePdf` dibuja los esquemas 1 y 2 con `clasica_v2.js` y
  `profesional_v2.js`, congeladas: la paridad con el prototipo se prueba ahí, y una huella fija comprueba que los
  documentos viejos salen como en la 0.4.0. Las versiones guardadas no se migran.
- **Ítems de una lectura:** el total de la línea leído manda. Divisible por la cantidad entera → unitario =
  total/cantidad; si no, o si la cantidad no es entera (78,68 m²) → cantidad 1, unitario = total, la cantidad leída
  al detalle ("Cantidad: …") y aviso. Si unitario × cantidad no da el total leído: la misma regla, con aviso.
- **Totales de una lectura (reemplaza la regla (c) del ADR-024):** con IVA o descuento, el TOTAL es el total final
  impreso (total manual): es el que muestran Guardadas y la columna Total. SUBTOTAL, DESCUENTO e IVA son filas de
  `cotizacion_totales` con `antes_del_total` = true, dibujadas antes de la fila TOTAL; los alternativos van después.
  - Total no leído: subtotal − descuento + IVA, con aviso. Subtotal no leído: la suma de los ítems, con aviso.
  - Si no cuadra, se conserva el total impreso y se avisa la diferencia.
  - Valor del IVA no leído: no se inventa ni se agrega la fila. Si además falta el total, se deja el total
    automático sin filas y se avisa lo leído.
- **Totales fijos:** esas filas no se recalculan. El editor avisa si cambian cantidades, valores o ítems, y al
  reabrir si SUBTOTAL ya no es la suma; "Volver al total automático" quita el total manual y esas filas.
- `mostrar_total` = false exige al menos un total alternativo: SUBTOTAL, DESCUENTO e IVA no cuentan.
- **Alternativas descartadas:** cantidad decimal (los m² ya van en el detalle), recalcular el IVA solo (no se sabe
  si la base cambió igual) y redibujar versiones viejas con 4 columnas (dejarían de ser lo que se envió).
