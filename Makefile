# Tareas del proyecto. Todo se ejecuta con las herramientas del .venv del proyecto.
PYTHON_BASE ?= python3.15
VENV        := .venv
PY          := $(VENV)/bin/python
PIP         := $(VENV)/bin/pip
JSC         := /System/Library/Frameworks/JavaScriptCore.framework/Versions/Current/Helpers/jsc
PORT        ?= 8000

.DEFAULT_GOAL := help
.PHONY: help install lock dev test cov lint format typecheck check migrate revision hooks iconos pdf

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

pdf: ## Genera un PDF sin navegador (macOS): make pdf doc=documento.json out=salida.pdf
	@test -n "$(doc)" -a -n "$(out)" || (echo 'Use: make pdf doc=documento.json out=salida.pdf' && exit 1)
	$(JSC) -m scripts/pdf/generar.mjs -- "$(doc)" "$(out)"
