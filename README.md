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
  ítems (detalle, cantidad/medidas, valor), total automático o manual, **totales alternativos**
  (p. ej. "TOTAL VIDRIO TRANSPARENTE" y "TOTAL CON VIDRIO ESPEJO") y condiciones.
- Número consecutivo (001, 002…) asignado por el servidor de forma atómica.
- "Sumar m²" de líneas tipo `2.90x3.40=1`. Dinero en formato colombiano: `$23.443.000`.
- **Guardadas:** búsqueda sin tildes ni mayúsculas por nombre, empresa, cédula, proyecto, número o fecha;
  abrir y editar, usar como base, eliminar (borrado lógico).
- **Versiones enviadas:** cada PDF generado queda guardado (inmutable) y se puede volver a descargar
  idéntico aunque después cambien la cotización o los ajustes.
- **Plantillas de PDF:** `Clásica` (idéntica al prototipo, por defecto) y `Profesional`. Se elige en
  Ajustes y se puede cambiar por cotización.
- **Textos editables:** todos los textos fijos del PDF ("SEÑOR:", "C.C./NIT:", encabezados, "TOTAL",
  cargo, nombre, teléfono, "COTIZACIÓN", "Válida hasta"…) salen de Ajustes y cada cotización puede
  cambiar cualquiera ("Personalizar textos de esta cotización").
- **Plantillas de condiciones** con nombre ("Estándar 15 días", "Rápida 8 días") que se aplican con un toque.
- **Catálogo que se alimenta solo:** el detalle de cada ítem guardado entra al catálogo (sin las medidas)
  y aparece como sugerencia al escribir. Pestaña "Catálogo" para editar, marcar favoritos, ocultar,
  eliminar y agregar productos a mano.
- Borrador local (no se pierde lo escrito si se cierra el navegador) con aviso de "cambios sin guardar".
- Compartir con `navigator.share` (WhatsApp) o descargar. Nombre: `COTIZACION_<PROYECTO>_<NNN>.pdf`.
- PWA instalable; modo claro/oscuro; respaldo en JSON (completo) y CSV (Excel).
- Acceso con una sola contraseña del negocio.

## Desarrollo local

Requisitos: Python **3.15** (en esta Mac: `/opt/homebrew/bin/python3.15`). Todo se instala en `.venv`
dentro del proyecto; no use `pip` global ni `--user`.

```bash
make install        # crea .venv (python3.15) e instala requirements-dev.lock
make dev            # http://127.0.0.1:8000  (crea .env desde .env.example la primera vez)
```

`make dev` usa `./data/cotizaciones.db` (ver `DATABASE_URL` en `.env`) y `COOKIE_SECURE=false`
porque en local no hay HTTPS. La contraseña de desarrollo está en `.env` (`APP_PASSWORD`).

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
| `make pdf doc=... out=...` | Genera un PDF sin navegador (JavaScriptCore de macOS) desde un documento JSON |

### Dependencias y bloqueo de versiones

- `pyproject.toml` declara **rangos compatibles** (`~=`) de las dependencias de producción y, en el extra
  `dev`, las herramientas (pytest, ruff, mypy, Pillow, pre-commit…).
- `requirements.lock` (producción) y `requirements-dev.lock` (producción + desarrollo) tienen las
  **versiones exactas**, incluidas las transitivas. Los genera `make lock` con el resolvedor de pip del
  `.venv` (`pip install --dry-run --report`), sin instalar nada. El Dockerfile instala
  `requirements.lock`; `make install` instala `requirements-dev.lock`.
- Para actualizar una dependencia: cambie el rango en `pyproject.toml`, ejecute `make lock`,
  `make install`, `make lint test` y haga commit de los tres archivos.
- Se comprobó que las 26 dependencias de producción tienen *wheel* para Linux x86_64 con CPython 3.15.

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

3. **Guardar los secretos** (la contraseña del negocio y la llave de las sesiones):

   ```bash
   fly secrets set APP_PASSWORD='una-clave-larga-y-facil-de-recordar' SESSION_SECRET=$(openssl rand -hex 32)
   ```

4. **Desplegar** (una sola máquina: SQLite no se replica):

   ```bash
   fly deploy --ha=false
   fly scale count 1             # por si acaso: debe haber exactamente 1 máquina
   ```

   Las migraciones de la base de datos se aplican solas al arrancar. Abra `https://<su-app>.fly.dev`.

5. **Operación diaria**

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
     fly ssh console -C "python -c \"import sqlite3; o=sqlite3.connect('/data/cotizaciones.db'); d=sqlite3.connect('/data/respaldo.db'); o.backup(d); d.close()\""
     fly ssh sftp get /data/respaldo.db ./respaldo-$(date +%F).db
     ```

   - **Restaurar** un respaldo (hágalo cuando nadie esté usando la app):

     ```bash
     fly ssh sftp shell
     # dentro de sftp:  put ./respaldo-AAAA-MM-DD.db /data/cotizaciones.db.nuevo   (y luego: exit)
     fly ssh console -C "sh -c 'mv /data/cotizaciones.db.nuevo /data/cotizaciones.db && rm -f /data/cotizaciones.db-wal /data/cotizaciones.db-shm'"
     fly machine restart
     ```

   - **Cambiar la contraseña** (cierra todas las sesiones abiertas):

     ```bash
     fly secrets set APP_PASSWORD='la-nueva-clave'
     ```

   - **Respaldo JSON/CSV:** en la app, Ajustes → Respaldo. Las instantáneas automáticas del volumen
     dependen de la configuración de Fly (por defecto diarias y con retención limitada; revíselas con
     `fly volumes snapshots list <id-del-volumen>`). Conviene **descargar el respaldo JSON de vez en
     cuando** y guardarlo fuera de Fly.

La máquina se apaga sola cuando no hay tráfico (`auto_stop_machines = "stop"`) y arranca con la
primera visita (tarda unos segundos).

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
4. **Repositorio, servicio y esquemas** siguiendo `app/modules/catalogo/` como ejemplo.
5. **Router**: `router = APIRouter(prefix="/clientes", tags=["clientes"])` y agréguelo a `MODULOS` en
   `app/api.py`. Queda protegido por sesión automáticamente (la prueba
   `test_todas_las_rutas_api_exigen_sesion` lo verifica).
6. **Pruebas** en `tests/test_clientes.py` con los fixtures `cliente` (sesión iniciada) y `anonimo`.
7. **Frontend:** un módulo `public/js/clientes.js` y su sección en `index.html`; agregue los archivos
   a la lista de `public/sw.js`.
8. Si otro módulo necesita clientes (p. ej. cotizaciones), llame al **servicio** de clientes desde el
   servicio de cotizaciones (como hace cotizaciones con el catálogo), nunca al repositorio.

## Estructura

```
app/
  main.py              create_app(): middlewares, rutas, estáticos y migraciones al arrancar
  api.py               registro de módulos (todo lo registrado exige sesión)
  modelos.py           registro de modelos para Alembic
  core/                config, db (SQLite/PG), seguridad, errores, middlewares, límite de intentos, versión
  shared/              base de modelos, dinero, texto, fechas, paginación, secuencias
  modules/
    auth/              login, logout, sesión, versión
    cotizaciones/      modelos, esquemas, cálculos, documento PDF, repositorio, servicio, router
    configuracion/     datos del negocio, textos del PDF, plantillas de condiciones
    catalogo/          catálogo de productos que se alimenta solo
    exportacion/       respaldo JSON y CSV
migrations/            Alembic (0001 inicial, 0002 catálogo con semilla)
public/                index.html, css/, js/ (módulos ES), js/pdf/ (plantillas), img/, fonts/, vendor/
scripts/               arranque del contenedor, lock, íconos, generar PDF sin navegador
tests/                 pruebas de API y unitarias
docs/ARQUITECTURA.md   decisiones (ADR)
```

Los archivos `index.html` y `prompt_flyio_cotizaciones.md` de la raíz son el prototipo y la
especificación originales; se conservan como referencia (no se sirven).
