# Tareas del proyecto. Todo se ejecuta con las herramientas del .venv del proyecto.
PYTHON_BASE ?= python3.15
VENV        := .venv
PY          := $(VENV)/bin/python
PIP         := $(VENV)/bin/pip
JSC         := /System/Library/Frameworks/JavaScriptCore.framework/Versions/Current/Helpers/jsc
PORT        ?= 8000

.DEFAULT_GOAL := help
.PHONY: help install lock dev test test-js cov lint format typecheck check migrate revision hooks iconos pdf borrador \
	cli listar crear-empresa crear-usuario restablecer-password

help: ## Muestra esta ayuda
	@grep -E '^[a-z-]+:.*## ' $(MAKEFILE_LIST) | awk 'BEGIN {FS = ":.*## "}; {printf "  make %-10s %s\n", $$1, $$2}'

$(PY):
	$(PYTHON_BASE) -m venv $(VENV)

install: $(PY) ## Crea o actualiza el .venv desde requirements-dev.lock
	$(PIP) install --upgrade pip
	$(PIP) install -r requirements-dev.lock

lock: $(PY) ## Regenera requirements.lock y requirements-dev.lock desde pyproject.toml
	$(PY) scripts/lock.py
	@rm -rf *.egg-info

.env:
	cp .env.example .env

dev: .env ## Servidor local con recarga (usa ./data, ver .env)
	$(PY) -m uvicorn --factory app.main:create_app --reload --host 127.0.0.1 --port $(PORT)

test: ## Pruebas
	$(PY) -m pytest

test-js: ## Pruebas de JavaScript (mapeo lectura -> borrador); también corren dentro de make test
	@for f in tests/js/*.test.mjs; do echo "== $$f"; $(JSC) -m $$f || exit 1; done

cov: ## Pruebas con cobertura
	$(PY) -m pytest --cov --cov-report=term-missing

lint: ## Lint, formato y tipos (lo que debe pasar antes de unir una rama)
	$(PY) -m ruff check .
	$(PY) -m ruff format --check .
	$(PY) -m mypy

format: ## Aplica el formato y las correcciones automáticas
	$(PY) -m ruff format .
	$(PY) -m ruff check --fix .

typecheck: ## Solo chequeo de tipos
	$(PY) -m mypy

check: lint test ## lint + test

migrate: .env ## Aplica las migraciones a la base local (también se aplican solas al arrancar)
	$(PY) -m alembic upgrade head

revision: .env ## Crea una migración: make revision m="agrega clientes"
	@test -n "$(m)" || (echo 'Use: make revision m="descripción"' && exit 1)
	$(PY) -m alembic revision --autogenerate -m "$(m)"

hooks: ## Instala los ganchos de pre-commit
	$(VENV)/bin/pre-commit install

iconos: ## Regenera los íconos de la PWA desde public/img/logo.png (Pillow)
	$(PY) scripts/generar_iconos.py

pdf: ## PDF sin navegador (macOS): make pdf doc=documento.json out=salida.pdf [logo=... firma=...]
	@test -n "$(doc)" -a -n "$(out)" || (echo 'Use: make pdf doc=documento.json out=salida.pdf' && exit 1)
	$(JSC) -m scripts/pdf/generar.mjs -- "$(doc)" "$(out)" $(if $(logo),"$(logo)") $(if $(firma),"$(firma)")

borrador: ## Muestra el borrador que saldría de una lectura: make borrador json=lectura.json
	@test -n "$(json)" || (echo 'Use: make borrador json=lectura.json' && exit 1)
	@$(JSC) -m scripts/lectura_a_borrador.mjs -- "$(json)"

# ---------------------------------------------------------------- operación (CLI) en local
cli: .env ## CLI de operación: make cli args="listar"
	$(PY) -m app.cli $(args)

listar: .env ## Lista empresas y usuarios
	$(PY) -m app.cli listar

crear-empresa: .env ## make crear-empresa nombre="Pruebas Luis" slug=pruebas
	@test -n "$(nombre)" -a -n "$(slug)" || (echo 'Use: make crear-empresa nombre="..." slug=...' && exit 1)
	$(PY) -m app.cli crear-empresa --nombre "$(nombre)" --slug "$(slug)"

crear-usuario: .env ## make crear-usuario empresa=pruebas usuario=luis nombre="Luis" rol=superadmin
	@test -n "$(empresa)" -a -n "$(usuario)" -a -n "$(nombre)" -a -n "$(rol)" || \
		(echo 'Use: make crear-usuario empresa=slug usuario=... nombre="..." rol=admin|vendedor|superadmin' && exit 1)
	$(PY) -m app.cli crear-usuario --empresa "$(empresa)" --usuario "$(usuario)" --nombre "$(nombre)" --rol "$(rol)"

restablecer-password: .env ## make restablecer-password usuario=carolina
	@test -n "$(usuario)" || (echo 'Use: make restablecer-password usuario=...' && exit 1)
	$(PY) -m app.cli restablecer-password --usuario "$(usuario)"
