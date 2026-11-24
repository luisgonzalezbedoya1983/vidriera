# Cotizaciones · Aluvidrios del Eje

Aplicación web (pensada para el celular) para hacer cotizaciones de la vidriería, generar el PDF
y compartirlo por WhatsApp. Los datos se guardan en el servidor (SQLite en un volumen de Fly.io).

- **Backend:** Python 3.15 · FastAPI · SQLAlchemy 2 · Alembic · Pydantic 2 · Uvicorn.
- **Frontend:** HTML, CSS y JavaScript sin compilar (módulos ES) en `public/`. El PDF se genera
  en el navegador con pdf-lib 1.17.1 (servida desde `public/vendor/`, sin CDN).
- **Base de datos:** SQLite en `/data/cotizaciones.db` (WAL). Portable a PostgreSQL cambiando
  `DATABASE_URL`.

Las decisiones de diseño están en [`docs/ARQUITECTURA.md`](docs/ARQUITECTURA.md) y el flujo de trabajo
con git en [`CONTRIBUTING.md`](CONTRIBUTING.md).

## Funciones

- Cotización con cliente, **empresa (opcional)**, cédula/NIT, proyecto, ciudad, fecha, texto de entrada,
  ítems (**detalle con las medidas, cantidad entera, valor unitario** y subtotal calculado), total automático o
  manual, filas antes del TOTAL (subtotal, descuento, IVA) y **totales alternativos**
  (p. ej. "TOTAL VIDRIO TRANSPARENTE" y "TOTAL CON VIDRIO ESPEJO") y condiciones.
- Número consecutivo (001, 002…) asignado por el servidor de forma atómica.
- "Sumar m²" de las medidas del detalle (`2.90x3.40=1`): es informativo, no entra en ningún cálculo. Dinero en formato colombiano: `$23.443.000`.
- **Guardadas:** búsqueda sin tildes ni mayúsculas por nombre, empresa, cédula, proyecto, número o fecha;
  abrir y editar, usar como base, eliminar (borrado lógico).
- **Versiones enviadas:** cada PDF generado queda guardado (inmutable) y se puede volver a descargar
  idéntico aunque después cambien la cotización o los ajustes.
- **Plantillas de PDF:** `Clásica` (por defecto) y `Profesional`, con 4 columnas: Detalle | Cantidad | Valor
  unitario | Total. Las versiones enviadas antes de la 0.5.0 se descargan idénticas, con 3. Se elige en
  Ajustes y se puede cambiar por cotización.
- **Textos editables:** todos los textos fijos del PDF ("SEÑOR:", "C.C./NIT:", encabezados, "TOTAL",
  cargo, nombre, teléfono, "COTIZACIÓN", "Válida hasta"…) salen de Ajustes y cada cotización puede
  cambiar cualquiera ("Personalizar textos de esta cotización").
- **Plantillas de condiciones** con nombre ("Estándar 15 días", "Rápida 8 días") que se aplican con un toque.
- **Catálogo que se alimenta solo:** el detalle de cada ítem guardado entra al catálogo (siempre sin las medidas,
  con el valor unitario)
  y aparece como sugerencia al escribir. Pestaña "Catálogo" para editar, marcar favoritos, ocultar,
  eliminar y agregar productos a mano.
- Borrador local (no se pierde lo escrito si se cierra el navegador) con aviso de "cambios sin guardar".
- Compartir con `navigator.share` (WhatsApp) o descargar. Nombre: `COTIZACION_<PROYECTO>_<NNN>.pdf`.
- PWA instalable; modo claro/oscuro; respaldo en JSON (completo) y CSV (Excel): una fila
  por cotización o una por ítem (cantidad, valor unitario y subtotal).
- **Multiempresa:** cada empresa (vidriería) tiene sus usuarios, cotizaciones, catálogo, configuración,
  consecutivo, logo y firma, totalmente aislados. Roles: superadministrador (plataforma), administrador
  (todo en su empresa) y vendedor (cotizaciones y catálogo).
- Usuarios con contraseña propia (argon2id), contraseña temporal que se cambia al primer ingreso.
- **Leer cotizaciones desde una foto o un PDF** (impresas o a mano, propias o de la competencia): la app
  lee los ítems con Claude, separa detalle y medidas, y permite revisarlos y llevarlos al catálogo con un
  **precio base** o abrir con ellos una cotización nueva. La imagen no se guarda.

## Desarrollo local

Requisitos: Python **3.15** (en esta Mac: `/opt/homebrew/bin/python3.15`). Todo se instala en `.venv`
dentro del proyecto; no use `pip` global ni `--user`.

```bash
make install        # crea .venv (python3.15) e instala requirements-dev.lock
make dev            # http://127.0.0.1:8000  (crea .env desde .env.example la primera vez)
```

`make dev` usa `./data/cotizaciones.db` (ver `DATABASE_URL` en `.env`) y `COOKIE_SECURE=false`
porque en local no hay HTTPS.

> Ojo: `make dev` recarga el código al guardar y **aplica las migraciones pendientes a `./data`** al
> recargar. Si cambia de rama con una migración nueva, haga antes una copia de `./data`.

### Usuarios en local

La primera vez (o con una base nueva) cree una empresa y sus usuarios con la CLI. La empresa
"Aluvidrios del Eje" (slug `aluvidrios`) ya existe: la crea la migración 0003.

```bash
make crear-empresa nombre="Pruebas Luis" slug=pruebas
make crear-usuario empresa=pruebas usuario=luis nombre="Luis" rol=superadmin
make crear-usuario empresa=aluvidrios usuario=mauricio nombre="Mauricio González" rol=admin
make listar
make restablecer-password usuario=mauricio
```

Cada `crear-usuario` imprime **una sola vez** una contraseña temporal; al entrar, la app pide cambiarla
(mínimo 10 caracteres, distinta del usuario). Para fijar la contraseña desde un gestor de contraseñas:
`echo 'la-clave' | .venv/bin/python -m app.cli crear-usuario ... --password-stdin`.

| Comando | Qué hace |
|---|---|
| `make install` | Crea o actualiza `.venv` desde `requirements-dev.lock` |
| `make lock` | Regenera `requirements.lock` y `requirements-dev.lock` desde `pyproject.toml` |
| `make dev` | Servidor con recarga automática |
| `make test` / `make cov` | Pruebas (con cobertura) |
| `make lint` | ruff (lint + formato) y mypy estricto |
| `make format` | Aplica formato y correcciones automáticas |
| `make migrate` | Aplica migraciones a la base local (también se aplican solas al arrancar) |
| `make revision m="..."` | Crea una migración nueva (autogenerada desde los modelos) |
| `make hooks` | Instala los ganchos de pre-commit |
| `make iconos` | Regenera los íconos de la PWA desde el logo (Pillow) |
| `make pdf doc=... out=... [logo=... firma=...]` | Genera un PDF sin navegador (JavaScriptCore de macOS) desde un documento JSON |
| `make crear-empresa`, `make crear-usuario`, `make listar`, `make restablecer-password` | CLI de operación (ver "Usuarios en local") |

### Dependencias y bloqueo de versiones

- `pyproject.toml` declara **rangos compatibles** (`~=`) de las dependencias de producción y, en el extra
  `dev`, las herramientas (pytest, ruff, mypy, Pillow, pre-commit…).
- `requirements.lock` (producción) y `requirements-dev.lock` (producción + desarrollo) tienen las
  **versiones exactas**, incluidas las transitivas. Los genera `make lock` con el resolvedor de pip del
  `.venv` (`pip install --dry-run --report`), sin instalar nada. El Dockerfile instala
  `requirements.lock`; `make install` instala `requirements-dev.lock`.
- Para actualizar una dependencia: cambie el rango en `pyproject.toml`, ejecute `make lock`,
  `make install`, `make lint test` y haga commit de los tres archivos.
- Se comprobó que las 30 dependencias de producción tienen *wheel* para Linux x86_64 con CPython 3.15.

### pre-commit (opcional)

`pre-commit` viene en las dependencias de desarrollo. Para activar los ganchos (ruff, espacios al final,
archivos grandes > 1 MB excepto `public/vendor/pdf-lib.min.js`, llaves privadas):

```bash
make hooks          # = .venv/bin/pre-commit install
.venv/bin/pre-commit run --all-files
```

### Fuente Archivo

Se sirve localmente desde `public/fonts/archivo-latin.woff2` (fuente variable 400–800, licencia OFL).
Así la CSP no tiene que permitir Google Fonts, no se avisa a terceros cada vez que se abre la app y la
PWA se ve igual sin señal.

## Despliegue en Fly.io

Requisitos: cuenta en Fly.io y `flyctl` instalado (`brew install flyctl`), sesión iniciada con `fly auth login`.

1. **Crear la app** (el `fly.toml` ya existe; cambie `app = "..."` por un nombre libre):

   ```bash
   fly launch --no-deploy        # o, si prefiere conservar el fly.toml tal cual:
   fly apps create cotizaciones-aluvidrios
   ```

2. **Crear el volumen** donde vive la base de datos (una sola máquina, región Ashburn, Virginia, `iad`):

   ```bash
   fly volumes create datos --size 1 --region iad
   ```

3. **Guardar el secreto** de las sesiones (ya no hay contraseña única: cada persona tiene su usuario):

   ```bash
   fly secrets set SESSION_SECRET=$(openssl rand -hex 32)
   ```

4. **Desplegar** (una sola máquina: SQLite no se replica):

   ```bash
   fly deploy --ha=false
   fly scale count 1             # por si acaso: debe haber exactamente 1 máquina
   ```

   Las migraciones de la base de datos se aplican solas al arrancar. Abra `https://<su-app>.fly.dev`.

5. **Crear los usuarios** con la CLI dentro de la máquina (imprime la contraseña temporal una vez):

   ```bash
   fly ssh console
   # dentro de la máquina (los nombres con espacios van entre comillas):
   python -m app.cli crear-usuario --empresa aluvidrios --usuario mauricio --nombre "Mauricio González" --rol admin
   python -m app.cli listar
   exit
   ```

   La imagen tiene `PYTHONPATH=/app` y el Python del entorno virtual en el `PATH`; si la CLI se ejecuta
   como root, baja sola al usuario `app` para no dejar archivos de la base con otro dueño.

6. **Operación diaria**

   - Ver logs: `fly logs`
   - Estado y versión: `curl https://<su-app>.fly.dev/healthz`
   - **Respaldo** de la base de datos (descarga el archivo SQLite):

     ```bash
     fly ssh sftp get /data/cotizaciones.db ./cotizaciones-$(date +%F).db
     ```

     Como la base usa WAL, los últimos cambios pueden estar todavía en `cotizaciones.db-wal`. Para una
     copia consistente aunque la app esté en uso, primero haga una copia con la API de respaldo de SQLite
     (Python ya está en la imagen) y descargue esa:

     ```bash
     fly ssh console   # y dentro:
     python -c "import sqlite3; o=sqlite3.connect('/data/cotizaciones.db'); d=sqlite3.connect('/data/respaldo.db'); o.backup(d); d.close()"
     exit
     fly ssh sftp get /data/respaldo.db ./respaldo-$(date +%F).db
     ```

   - **Restaurar** un respaldo (hágalo cuando nadie esté usando la app):

     ```bash
     fly ssh sftp shell
     # dentro de sftp:  put ./respaldo-AAAA-MM-DD.db /data/cotizaciones.db.nuevo   (y luego: exit)
     fly ssh console -C "sh -c 'mv /data/cotizaciones.db.nuevo /data/cotizaciones.db && rm -f /data/cotizaciones.db-wal /data/cotizaciones.db-shm'"
     fly machine restart
     ```

   - **Contraseñas:** cada usuario la cambia en Ajustes → Mi cuenta. Un administrador restablece las de
     su empresa en Ajustes → Usuarios. Si nadie puede entrar:
     `fly ssh console -C "python -m app.cli restablecer-password --usuario mauricio"` (sin espacios en los
     argumentos, así funciona con `-C`; si un valor lleva espacios, use `fly ssh console` y escriba el comando dentro).
     Cambiar o restablecer una contraseña cierra las sesiones abiertas de ese usuario.

   - **Respaldo JSON/CSV:** en la app, Ajustes → Respaldo. Las instantáneas automáticas del volumen
     dependen de la configuración de Fly (por defecto diarias y con retención limitada; revíselas con
     `fly volumes snapshots list <id-del-volumen>`). Conviene **descargar el respaldo JSON de vez en
     cuando** y guardarlo fuera de Fly.

La máquina se apaga sola cuando no hay tráfico (`auto_stop_machines = "stop"`) y arranca con la
primera visita (tarda unos segundos).

## Lectura de fotos (Claude)

La lectura usa la API de Anthropic desde el servidor (la CSP del navegador no cambia). Configuración:

| Variable | Por defecto | Qué hace |
|---|---|---|
| `ANTHROPIC_API_KEY` | (vacía) | Sin clave la función aparece deshabilitada ("La lectura de fotos no está configurada") y `POST /api/lecturas` responde 503 `lectura_no_configurada` |
| `LECTURA_MODELO` | `claude-haiku-5-5` | Modelo. `claude-sonnet-5-5` u `claude-opus-5-5` activan además el fallback del servidor ante rechazos |
| `LECTURA_EFFORT` | `low` | Esfuerzo (`low`…`max`); más alto = más tokens |
| `LECTURA_LIMITE_MENSUAL_DEFECTO` | `10` | Lecturas al mes por empresa (el superadmin lo cambia por empresa en Ajustes → Empresas) |
| `LECTURA_MAX_LADO` | `1568` | Lado largo máximo (px) al que el navegador reduce la foto |
| `LECTURA_EXTRACTOR` | `auto` | `falso` = lector de prueba sin red (desarrollo) |

En Fly.io: `fly secrets set ANTHROPIC_API_KEY=sk-ant-...` (y, si quiere cambiarlos,
`fly secrets set LECTURA_MODELO=... LECTURA_LIMITE_MENSUAL_DEFECTO=...`). Para probar UNA lectura real desde
la terminal (gasta tokens): `ANTHROPIC_API_KEY=... .venv/bin/python scripts/probar_lectura.py foto.jpg`.

Límites: archivo de 8 MB como máximo (JPEG, PNG, WEBP o PDF de hasta 10 páginas, validados por su
contenido), N lecturas al mes por empresa (cuentan también las que fallan después de llamar a la API; las
rechazadas por tamaño o tipo no). La foto o el PDF se procesan en memoria y se descartan; ver ADR-022.

### De una factura a mano a un borrador

En la pestaña Cotización, "🧾 Crear desde factura o cotización manual" abre la cámara (o la galería, o un PDF),
lee el documento y llena un **borrador nuevo sin guardar**: cliente, cédula/NIT, obra, ciudad, fecha, ítems,
condiciones y totales (con IVA o descuento, el TOTAL es el total final que paga el cliente y SUBTOTAL, DESCUENTO
e IVA quedan como filas antes del TOTAL; reglas en el ADR-025). Esos totales son fijos: si se cambian los ítems,
la app avisa y permite volver al total automático. Arriba aparecen los avisos y los ítems dudosos quedan resaltados hasta que
se editan. Usa el mismo cupo mensual de lecturas.

Para revisar el mapeo sin la app: `.venv/bin/python scripts/probar_lectura.py foto.jpg --json lectura.json`
(gasta tokens) y `make borrador json=lectura.json`. Pruebas del mapeo: `make test-js` (también en `make test`).

## Actualizar producción a 0.5.0 (cantidad y valor unitario)

La migración 0006 convierte los ítems guardados (ADR-025): el total de cada cotización no cambia, ningún texto se
pierde y las versiones enviadas no se tocan. Se aplica sola al arrancar. **Antes de desplegar, haga el respaldo**
de la base como en el paso 1 de la sección siguiente (con otro nombre de archivo). La vuelta atrás
(`alembic downgrade 0005`) conserva los totales, pero las medidas que pasaron al detalle se quedan ahí: para
volver exactamente a como estaba, use el respaldo.

## Actualizar producción a 0.2.0 (usuarios y empresas)

La 0.2.0 cambia el esquema de la base (migración 0003): todos los datos actuales pasan a la empresa
"Aluvidrios del Eje" y desaparece `APP_PASSWORD`. Después del despliegue **nadie puede entrar hasta que
se creen los usuarios con la CLI**. Pasos exactos, en orden:

```bash
# 1. Respaldo consistente de la base de producción (antes de desplegar).
#    Si la máquina está apagada, despiértela primero (fly ssh no la enciende):
curl -s https://cotizaciones-aluvidrios.fly.dev/healthz
fly ssh console
python -c "import sqlite3; o=sqlite3.connect('/data/cotizaciones.db'); d=sqlite3.connect('/data/respaldo-antes-0.2.0.db'); o.backup(d); d.close()"
exit
fly ssh sftp get /data/respaldo-antes-0.2.0.db ./respaldo-antes-0.2.0.db

# 2. Desplegar (la migración 0003 se aplica sola al arrancar)
fly deploy --ha=false
fly logs --no-tail   # debe decir "Running upgrade 0002 -> 0003" y "Aplicación lista"

# 3. Usuarios: en una consola dentro de la máquina (cada crear-usuario imprime UNA vez la contraseña temporal)
fly ssh console
python -m app.cli crear-empresa --nombre "Pruebas Luis" --slug pruebas
python -m app.cli crear-usuario --empresa pruebas --usuario luis --nombre "Luis González" --rol superadmin
python -m app.cli crear-usuario --empresa aluvidrios --usuario mauricio --nombre "Mauricio González" --rol admin
python -m app.cli listar
exit

# 4. Verificar
fly ssh console -C "python -m app.cli listar"
curl https://cotizaciones-aluvidrios.fly.dev/healthz     # {"estado":"ok","version":"0.2.0"}
fly secrets unset APP_PASSWORD                            # ya no se usa
```

Si algo sale mal: restaure `respaldo-antes-0.2.0.db` (ver "Restaurar" arriba) y despliegue la v0.1.1.

## Cómo agregar un módulo nuevo (ejemplo: clientes)

La estructura es por dominio; cada módulo tiene sus capas:

```
app/modules/clientes/
  models.py       # tablas (SQLAlchemy, estilo Mapped[])
  schemas.py      # entrada/salida (Pydantic, EsquemaEntrada prohíbe campos desconocidos)
  repository.py   # consultas (solo acceso a datos)
  service.py      # reglas de negocio; lanza NoEncontrado/Conflicto/DatosInvalidos
  router.py       # rutas delgadas que llaman al servicio
```

1. **Modelo** (`models.py`):

   ```python
   class Cliente(ConMarcasDeTiempo, Base):
       __tablename__ = "clientes"
       id: Mapped[int] = mapped_column(primary_key=True)
       empresa_id: Mapped[int] = mapped_column(ForeignKey("empresas.id", ondelete="RESTRICT"), index=True)
       nombre: Mapped[str] = mapped_column(String(150))
       cedula: Mapped[str] = mapped_column(String(30), default="", index=True)
       busqueda: Mapped[str] = mapped_column(Text, default="")  # normalizar(...) para buscar sin tildes
   ```

2. Regístrelo en `app/modelos.py` (`from app.modules.clientes import models as clientes`).
3. **Migración:** `make revision m="agrega clientes"`, revise el archivo en `migrations/versions/`
   y pruébelo con `make migrate`. Para unir cotizaciones con clientes, en la misma migración:
   `op.add_column("cotizaciones", sa.Column("cliente_id", sa.Integer(), sa.ForeignKey("clientes.id",
   ondelete="SET NULL"), nullable=True))` (con `batch_alter_table` en SQLite; Alembic ya está en modo batch)
   y en `Cotizacion`: `cliente_id: Mapped[int | None] = mapped_column(ForeignKey("clientes.id"))`.
   Los campos de texto `cliente`, `empresa`, `cedula` se conservan: son lo que se imprimió.
   **Multiempresa (obligatorio):** toda tabla de dominio lleva `empresa_id` NOT NULL con FK a `empresas`
   e índice; las restricciones únicas van con `empresa_id` (p. ej. `UniqueConstraint("empresa_id", "cedula")`).
4. **Repositorio:** herede de `RepositorioEmpresa` (`app/shared/repositorio.py`) y filtre TODA consulta con
   `self._de_empresa(Cliente)`; al agregar, ponga `cliente.empresa_id = self.empresa_id`. Nunca use
   `db.get(Cliente, id)` (no filtra la empresa). Agregue la clase a `test_repositorios_de_dominio_filtran_por_empresa`.
   **Servicio y esquemas** siguiendo `app/modules/catalogo/` como ejemplo; el servicio recibe `empresa_id`
   (o el `ContextoActual`) y construye su repositorio con él. Un recurso de otra empresa responde 404.
5. **Router**: `router = APIRouter(prefix="/clientes", tags=["clientes"])`; la dependencia del servicio
   recibe `ctx: Contexto` y pasa `ctx.empresa_id`. Permisos por rol con `dependencies=[Depends(solo_admin)]`
   donde corresponda. Agréguelo a `MODULOS` en `app/api.py`: queda protegido por sesión automáticamente
   (`test_todas_las_rutas_api_exigen_sesion`) y la prueba de aislamiento (`tests/test_aislamiento.py`)
   falla hasta que agregue sus rutas con `{id}` a la tabla de cuerpos.
6. **Pruebas** en `tests/test_clientes.py` con los fixtures `cliente` (admin de Aluvidrios), `otra_empresa`
   (admin de una segunda empresa) y `anonimo`.
7. **Frontend:** un módulo `public/js/clientes.js` y su sección en `index.html`; agregue los archivos
   a la lista de `public/sw.js`.
8. Si otro módulo necesita clientes (p. ej. cotizaciones), llame al **servicio** de clientes desde el
   servicio de cotizaciones (como hace cotizaciones con el catálogo), nunca al repositorio.

## Estructura

```
app/
  main.py              create_app(): middlewares, rutas, estáticos y migraciones al arrancar
  cli.py               CLI de operación (empresas y usuarios)
  api.py               registro de módulos (todo lo registrado exige sesión)
  modelos.py           registro de modelos para Alembic
  core/                config, db (SQLite/PG), seguridad, errores, middlewares, límite de intentos, versión
  shared/              base de modelos, dinero, texto, fechas, paginación, secuencias
  modules/
    auth/              login, logout, sesión, cambio de contraseña, ContextoActual y roles
    empresas/          empresas (plataforma), logo y firma por empresa, semillas de Aluvidrios
    usuarios/          usuarios de cada empresa
    cotizaciones/      modelos, esquemas, cálculos, documento PDF, repositorio, servicio, router
    configuracion/     datos del negocio, textos del PDF, plantillas de condiciones
    catalogo/          catálogo de productos que se alimenta solo
    exportacion/       respaldo JSON y CSV
migrations/            Alembic (0001 inicial, 0002 catálogo con semilla, 0003 multiempresa)
public/                index.html, css/, js/ (módulos ES), js/pdf/ (plantillas), img/, fonts/, vendor/
scripts/               arranque del contenedor, lock, íconos, generar PDF sin navegador
tests/                 pruebas de API y unitarias
docs/ARQUITECTURA.md   decisiones (ADR)
```

Los archivos `index.html` y `prompt_flyio_cotizaciones.md` de la raíz son el prototipo y la
especificación originales; se conservan como referencia (no se sirven).
