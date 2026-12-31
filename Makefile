.PHONY: setup db pipeline api dashboard test lint format clean

setup:  ## Install the locked dependencies
	uv sync --extra extract

db:  ## Start PostgreSQL and wait until it accepts connections
	docker compose up --detach --wait postgres

pipeline: db  ## Load, transform and report
	uv run medwarehouse run

api:  ## http://localhost:8000/docs
	uv run medwarehouse api

dashboard:  ## http://localhost:8501
	uv run medwarehouse dashboard

test: db  ## Run every test, including the end-to-end run in a throwaway database
	uv run pytest --cov=medwarehouse --cov-report=term-missing

lint:
	uv run ruff check .
	uv run ruff format --check .
	uv run mypy

format:
	uv run ruff check --fix .
	uv run ruff format .

clean:  ## Delete the local database and build output
	docker compose down --volumes
	rm -rf dbt/target dbt/logs
