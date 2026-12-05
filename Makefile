-include .env
export

FILAS ?= 1000000
DBT = uv run dbt
DBT_DIR = --project-dir transformaciones --profiles-dir transformaciones

.PHONY: setup generar test ddl dbt-build run dashboard docs

setup:
	uv sync --python 3.11
	uv run pre-commit install

generar:
	uv run python -m generador.generar_matricula --filas $(FILAS)

test:
	uv run ruff check .
	uv run pytest

ddl:
	uv run python -m ingesta.cargar_bronze --ddl sql/ddl_control.sql

dbt-build:
	$(DBT) deps $(DBT_DIR)
	$(DBT) build $(DBT_DIR) --target dev

run:
	$(DBT) deps $(DBT_DIR)
	$(DBT) parse $(DBT_DIR)
	uv run dagster job execute -m orquestacion.definitions -j pipeline_matricula

dashboard:
	uv run streamlit run monitoreo/app_streamlit.py

docs:
	$(DBT) docs generate $(DBT_DIR)
