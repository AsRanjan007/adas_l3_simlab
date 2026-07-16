# ADAS L3+ Simulator - developer convenience targets.
.PHONY: help install backend frontend test lint scenarios docker up down clean

help:
	@echo "ADAS L3+ Simulator"
	@echo "  make install     - install backend + frontend deps"
	@echo "  make backend     - run the FastAPI backend (port 8000)"
	@echo "  make frontend    - run the Vite dev server (port 5173)"
	@echo "  make test        - run backend pytest suite"
	@echo "  make scenarios   - run all scenarios headless (regression)"
	@echo "  make up / down   - docker compose up / down"

install:
	cd backend && pip install -r requirements.txt
	cd frontend && npm install

backend:
	cd backend && uvicorn app.main:app --reload --port 8000

frontend:
	cd frontend && npm run dev

test:
	cd backend && python -m pytest

scenarios:
	cd backend && python -m app.tools.run_all_scenarios

typecheck:
	cd frontend && npm run typecheck

up:
	docker compose up --build

down:
	docker compose down

clean:
	find . -type d -name __pycache__ -prune -exec rm -rf {} + 2>/dev/null || true
	rm -rf frontend/dist frontend/node_modules
