.PHONY: install lint typecheck test up down

install:
	pip install -e ".[dev]"
	pre-commit install

lint:
	ruff check . && ruff format --check .

typecheck:
	mypy app

test:
	pytest

up:
	docker compose up --build

down:
	docker compose down -v
