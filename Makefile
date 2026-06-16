.PHONY: dev worker migrate test lint

dev:
	uvicorn app.main:app --reload

worker:
	celery -A app.tasks.celery_app.celery_app worker --loglevel=info

migrate:
	alembic upgrade head

test:
	pytest

lint:
	ruff check .

