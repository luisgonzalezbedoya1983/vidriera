# Cómo trabajar en este proyecto

## Entorno

- Python **3.15**. Todo se instala dentro de `.venv` del proyecto: no use `pip` global, `pip install --user`
  ni `brew install` para paquetes de Python. Ejecute siempre `.venv/bin/python`, `.venv/bin/pip`, etc.
  (el Makefile ya lo hace).
- Primera vez: `make install` (crea `.venv` e instala `requirements-dev.lock`), luego `make hooks` si
  quiere los ganchos de pre-commit.
- Para agregar o actualizar una dependencia: edite el rango en `pyproject.toml` (producción en
  `dependencies`, herramientas en el extra `dev`), ejecute `make lock` y `make install`, y haga commit de
  `pyproject.toml`, `requirements.lock` y `requirements-dev.lock` juntos.

## Ramas

- `main` está **siempre desplegable**: no se hacen commits de trabajo directamente en `main`.
- Cada cambio va en su rama, creada desde `main`:
  - `feat/…` funciones nuevas (p. ej. `feat/modulo-clientes`)
  - `fix/…` correcciones (p. ej. `fix/total-manual-vacio`)
  - `chore/…` mantenimiento, dependencias, herramientas
  - `docs/…` solo documentación

## Commits

Se usa [Conventional Commits](https://www.conventionalcommits.org/es/v1.0.0/), en español:

```
feat(cotizaciones): permitir descuento por ítem
fix(pdf): no partir la fila de total entre páginas
chore(deps): actualizar fastapi a 0.166
docs: explicar cómo restaurar un respaldo
```

`feat` sube la versión menor, `fix` la de parche; un cambio incompatible lleva `!` (`feat!: …`) o una
nota `BREAKING CHANGE:` y sube la versión mayor.

## Antes de unir una rama

```bash
make lint      # ruff (lint + formato) y mypy estricto
make test      # pytest
```

Ambos deben pasar. Si cambió modelos, incluya la migración (`make revision m="..."`) y revísela.
Si cambió una plantilla de PDF, genere una muestra (`make pdf doc=... out=...`) y revísela.

Unir a `main` sin avance rápido, para que quede el registro de la rama:

```bash
git switch main
git merge --no-ff feat/mi-cambio
git branch -d feat/mi-cambio
```

## Publicar una versión (cada despliegue)

1. Subir la versión en `pyproject.toml` (`version = "X.Y.Z"`, versionado semántico).
2. Pasar lo que está en `[Sin publicar]` de `CHANGELOG.md` a una sección `[X.Y.Z] - AAAA-MM-DD`.
3. Commit: `chore(release): vX.Y.Z`.
4. Etiqueta anotada: `git tag -a vX.Y.Z -m "vX.Y.Z"`.
5. Desplegar: `fly deploy --ha=false`.
6. Verificar: `curl https://<su-app>.fly.dev/healthz` debe mostrar la versión nueva.

La versión que muestra la app (`/healthz`, `/api/version` y Ajustes) se lee de los metadatos del paquete
(o de `pyproject.toml` si no está instalado como paquete).

## Datos de clientes

Nunca suba al repositorio cotizaciones reales, bases de datos ni respaldos: `.gitignore` ignora `/*.pdf`,
`data/`, `*.db` y `respaldo*.json`. Para pruebas use datos inventados.
