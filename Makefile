.PHONY: up down logs test-backend

up:
	docker compose up --build

down:
	docker compose down -v

logs:
	docker compose logs -f --tail=200

test-backend:
	cd backend && pytest -q
