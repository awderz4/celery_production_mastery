up:
	docker compose up -d --build

down:
	docker compose down -v

build:
	docker compose build

logs:
	docker compose logs -f worker

shell:
	docker compose exec web bash

migrate:
	docker compose exec web uv run manage.py makemigrations && docker compose exec web uv run manage.py migrate
