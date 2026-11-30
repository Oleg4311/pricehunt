.PHONY: up live down logs status health install-backend install-frontend dev-backend dev-frontend test lint snapshot

# ── Docker ──────────────────────────────────────────────────────────────────

# Демо на вымышленных данных (по умолчанию, если в .env не задано иное): http://localhost:3000
up:
	docker compose up -d --build

# Живой поиск: сначала проверьте, что правила площадок разрешают автоматический сбор
live:
	DEMO_MODE=0 docker compose up -d --build

down:
	docker compose down

logs:
	docker compose logs -f --tail=100

status:
	docker compose ps

health:
	curl -s http://localhost:8000/api/health

# ── Локальная разработка (без Docker) ──────────────────────────────────────

install-backend:
	cd backend && pip install -r requirements-dev.txt

install-frontend:
	cd frontend && npm ci

dev-backend:
	cd backend && python -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload

dev-frontend:
	cd frontend && npm run dev

# ── Проверки ───────────────────────────────────────────────────────────────

test:
	cd backend && python -m pytest
	cd frontend && npm test

lint:
	cd backend && python -m ruff check app scripts tests

snapshot:
	cd backend && python -m scripts.export_demo
