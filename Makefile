.PHONY: dev dev-all check test lint typecheck build

dev:
	python3 run.py

dev-all:
	python3 run.py --with-next

check:
	python3 run.py --check

test:
	cd backend && python3 -m pytest -v

lint:
	cd backend && ruff check .
	npm run lint
	node --check frontend/js/app.js
	node --check frontend/js/officer-dashboard.js

typecheck:
	cd backend && mypy .
	npm run typecheck

build:
	npm run build:web
