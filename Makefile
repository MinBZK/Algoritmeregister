SHELL := /bin/bash
.SHELLFLAGS := -c

# Override MAKE variable - Cursor AppImage incorrectly sets this to 'cursor'
MAKE := make

# Disable Chromium/Electron sandbox to prevent crashes in Cursor AppImage environment
export ELECTRON_DISABLE_SANDBOX=1
export ELECTRON_RUN_AS_NODE=1
export CHROME_DEVEL_SANDBOX=
export CHROMIUM_FLAGS=--no-sandbox

COMPOSE := docker compose -f backend/docker-compose.yml

.PHONY: install check format test test-integration test-e2e test-backend test-cov test-critical test-quick test-watch \
        up down restart status logs wipe \
        postgres-up postgres-down postgres-login postgres-status postgres-full postgres-clean postgres-logs \
        backend-up backend-down backend-restart backend-logs backend-dev \
        frontend-up frontend-down frontend-restart \
        frontend-beheer-up frontend-beheer-down frontend-beheer-restart \
        dbgate-up dbgate-down dbgate-logs \
        phoenix-up phoenix-down \
        audit \
        .env .clean-stale .drop-database .migrate-database .build .is-up help

.DEFAULT_GOAL := help

##@ Setup

.env: ## Create backend/.env from backend/.env.example if it doesn't exist
	@if [ ! -f backend/.env ]; then \
		echo "Creating backend/.env from backend/.env.example..."; \
		cp backend/.env.example backend/.env; \
	fi

.clean-stale: .env ## Remove stale containers
	@echo "Cleaning stale containers..."
	@$(COMPOSE) rm -f initdb 2>/dev/null || true
	@echo "Stale containers cleaned!"

.drop-database: .env ## Drop and recreate database schema
	@echo "Dropping database tables..."
	@docker exec -i $$($(COMPOSE) ps -q db) psql -U postgres -d algreg_db -c "DROP SCHEMA public CASCADE; CREATE SCHEMA public;" 2>/dev/null || \
		echo "Warning: could not drop DB — is postgres running? Run 'make postgres-up' first."
	@echo "Database dropped!"

.migrate-database: ## Run Alembic migrations
	@echo "Running database migrations..."
	@$(COMPOSE) exec backend alembic upgrade head
	@echo "Database migrations completed!"

.build: .env ## Build all Docker images
	@echo "Building all images..."
	$(COMPOSE) build
	@echo "Images built!"

.is-up: ## Check if backend services are running
	@echo "Checking if services are up..."
	@POSTGRES_STATUS=$$(docker inspect --format='{{if .State.Health}}{{.State.Health.Status}}{{else}}{{.State.Status}}{{end}}' algoritmeregister_db 2>/dev/null); \
	[ -z "$$POSTGRES_STATUS" ] && POSTGRES_STATUS="not-running"; \
	BACKEND_CID=$$($(COMPOSE) ps -q backend 2>/dev/null); \
	if [ -n "$$BACKEND_CID" ]; then \
		BACKEND_STATUS=$$(docker inspect --format='{{.State.Status}}' $$BACKEND_CID 2>/dev/null); \
	fi; \
	[ -z "$$BACKEND_STATUS" ] && BACKEND_STATUS="not-running"; \
	ALL_UP=true; \
	echo ""; \
	printf "  %-20s %s\n" "PostgreSQL:" "$$POSTGRES_STATUS"; \
	if [ "$$POSTGRES_STATUS" != "healthy" ] && [ "$$POSTGRES_STATUS" != "running" ]; then ALL_UP=false; fi; \
	printf "  %-20s %s\n" "Backend:" "$$BACKEND_STATUS"; \
	if [ "$$BACKEND_STATUS" != "running" ]; then ALL_UP=false; fi; \
	echo ""; \
	if [ "$$ALL_UP" = "true" ]; then \
		echo "All services are up!"; \
	else \
		echo "Some services are not running. Start them with: make up"; \
		exit 1; \
	fi

##@ Postgres

postgres-up: .env .clean-stale ## Start PostgreSQL (pgvector)
	@echo "Starting postgres..."
	$(COMPOSE) up -d db dbgate
	@echo "Postgres started on port $$(grep POSTGRES_PORT backend/.env | cut -d= -f2 || echo 5432)!"

postgres-down: ## Stop and remove postgres (including volume)
	@echo "Stopping postgres..."
	$(COMPOSE) stop db
	$(COMPOSE) rm -f -v db
	@docker volume rm algoritmeregister_db 2>/dev/null || true
	@echo "Postgres stopped!"

postgres-login: ## Open psql session
	@echo "Connecting to PostgreSQL..."
	docker exec -it algoritmeregister_db psql -U postgres -d algreg_db

postgres-status: .env ## Show table list and schema
	@echo "Tables in algreg_db:"
	@docker exec algoritmeregister_db psql -U postgres -d algreg_db -c "\dt" 2>/dev/null || \
		echo "Could not connect — is postgres running? Run 'make postgres-up'"

postgres-full: postgres-status ## Show full table details (columns + types)
	@docker exec algoritmeregister_db psql -U postgres -d algreg_db -t \
		-c "SELECT tablename FROM pg_tables WHERE schemaname='public'" | \
	while read -r table; do \
		if [ -n "$$table" ]; then \
			echo ""; \
			echo "=== Table: $$table ==="; \
			docker exec algoritmeregister_db psql -U postgres -d algreg_db \
				-c "SELECT column_name, data_type, is_nullable FROM information_schema.columns WHERE table_schema='public' AND table_name='$$table' ORDER BY ordinal_position"; \
		fi; \
	done

postgres-clean: .clean-stale ## Drop all tables and re-run migrations
	@echo "Resetting database..."
	@$(MAKE) --no-print-directory .drop-database .migrate-database
	@echo "Database reset!"

postgres-logs: ## Stream postgres logs
	$(COMPOSE) logs -f db

##@ Backend

backend-up: .env .clean-stale ## Start backend API
	@echo "Starting backend..."
	$(COMPOSE) up -d backend
	@echo "Backend started on port $$(grep BACKEND_PORT backend/.env | cut -d= -f2 || echo 8000)!"

backend-down: ## Stop and remove backend
	@echo "Stopping backend..."
	$(COMPOSE) stop backend
	$(COMPOSE) rm -f backend
	@echo "Backend stopped!"

backend-restart: backend-down backend-up ## Restart backend

backend-logs: ## Stream backend logs
	$(COMPOSE) logs -f backend

backend-dev: .env ## Run backend locally (outside Docker, hot-reload)
	@echo "Starting backend dev server..."
	$(MAKE) -C backend dev

##@ Data (ETL / reference CSVs)

build-tax-collaborations: ## Rebuild Belastingsamenwerkingen.csv from VNG + TOOI (ARGS="--html file.html" for a saved page)
	@echo "Building tax-collaboration mapping (VNG scrape + TOOI supplement)..."
	uv run --project backend python backend/etl/scripts/build_belastingsamenwerkingen_csv.py $(ARGS)

build-jeugdzorgregios: ## Rebuild Jeugdzorgregios.csv from VNG (ARGS="--html file.html" for a saved page)
	@echo "Building jeugdzorgregio mapping (VNG scrape)..."
	uv run --project backend python backend/etl/scripts/build_jeugdzorgregios_csv.py $(ARGS)

##@ Frontend (public — Nuxt 4)

frontend-up: ## Start Nuxt 4 dev server
	@echo "Starting frontend (Nuxt 4)..."
	cd frontend && npm run dev &
	@echo "Frontend started on http://localhost:3000"

frontend-down: ## Stop frontend dev server
	@pkill -f "nuxt dev" 2>/dev/null || true
	@echo "Frontend stopped!"

frontend-restart: frontend-down frontend-up ## Restart frontend

##@ Frontend-Beheer (admin — Vite + Vue 3)

frontend-beheer-up: ## Start frontend-beheer-2024 dev server
	@echo "Starting frontend-beheer-2024..."
	cd frontend-beheer-2024 && npm run dev &
	@echo "Frontend-beheer started on http://localhost:8080"

frontend-beheer-down: ## Stop frontend-beheer-2024 dev server
	@pkill -f "vite.*frontend-beheer-2024" 2>/dev/null || true
	@echo "Frontend-beheer stopped!"

frontend-beheer-restart: frontend-beheer-down frontend-beheer-up ## Restart frontend-beheer-2024

##@ DBGate (database UI)

dbgate-up: .env ## Start DBGate web UI
	@echo "Starting dbgate..."
	$(COMPOSE) up -d dbgate
	@echo "DBGate started on http://localhost:$$(grep DBGATE_PORT backend/.env | cut -d= -f2 || echo 8002)!"

dbgate-down: ## Stop DBGate
	$(COMPOSE) stop dbgate
	$(COMPOSE) rm -f dbgate

dbgate-logs: ## Stream DBGate logs
	$(COMPOSE) logs -f dbgate

##@ Phoenix (IDA traces, local only)

phoenix-up: ## Start Phoenix; set RAG_TRACE_URL=http://localhost:6006/v1/traces in backend/.env
	@docker start ida-phoenix 2>/dev/null || \
		docker run -d --name ida-phoenix -p 127.0.0.1:6006:6006 -v ida-phoenix:/root/.phoenix arizephoenix/phoenix
	@echo "Phoenix started on http://localhost:6006"

phoenix-down: ## Stop Phoenix (traces are kept)
	docker stop ida-phoenix

##@ Fullstack

up: .env .build .clean-stale ## Start full stack (postgres + backend + dbgate)
	@echo "Starting full stack..."
	$(COMPOSE) up -d
	@echo ""
	@echo "Full stack started!"
	@echo ""
	@$(MAKE) --no-print-directory status

down: ## Stop full stack (keeps DB volume — use `make wipe` to also delete data)
	@echo "Stopping full stack..."
	$(COMPOSE) down
	@echo "Full stack stopped!"

wipe: ## DESTRUCTIVE: stop full stack AND delete all data volumes
	@echo "WIPING full stack including all data volumes..."
	$(COMPOSE) down -v
	@echo "Full stack wiped!"

restart: down up ## Stop and restart full stack (preserves data)

status: .env ## Show service status and URLs
	@echo ""
	@echo "Services:"
	@$(COMPOSE) ps
	@echo ""
	@echo "URLs:"
	@BACKEND_PORT=$$(grep BACKEND_PORT backend/.env | cut -d= -f2 || echo 8000); \
	DBGATE_PORT=$$(grep DBGATE_PORT backend/.env | cut -d= -f2 || echo 8002); \
	printf "  %-30s %s\n" "Backend API:" "http://localhost:$$BACKEND_PORT" && \
	printf "  %-30s %s\n" "API Docs:" "http://localhost:$$BACKEND_PORT/docs" && \
	printf "  %-30s %s\n" "DBGate:" "http://localhost:$$DBGATE_PORT" && \
	printf "  %-30s %s\n" "Frontend (dev):" "http://localhost:3000" && \
	printf "  %-30s %s\n" "Frontend-beheer (dev):" "http://localhost:8080"
	@echo ""

logs: ## Stream all service logs
	$(COMPOSE) logs -f

##@ Quality

install: ## Install all dependencies
	$(MAKE) -C backend install
	$(MAKE) -C frontend install
	$(MAKE) -C frontend-beheer-2024 install
	$(MAKE) -C frontend-cms install

check: ## Run all quality checks (lint + format + typecheck)
	@echo "Checking code quality..."
	$(MAKE) -C backend check
	$(MAKE) -C frontend check
	$(MAKE) -C frontend-beheer-2024 check
	$(MAKE) -C frontend-cms check

format: ## Auto-fix formatting across backend + all frontends
	@echo "Formatting backend..."
	$(MAKE) -C backend format
	@echo "Formatting frontend..."
	$(MAKE) -C frontend format
	@echo "Formatting frontend-beheer-2024..."
	$(MAKE) -C frontend-beheer-2024 format
	@echo "Formatting frontend-cms..."
	$(MAKE) -C frontend-cms format

##@ Testing

test: ## Run unit tests: pytest (backend) + vitest (all frontends)
	@echo "Running backend tests (pytest)..."
	@$(MAKE) -C backend test
	@echo "Running frontend tests (vitest)..."
	@$(MAKE) -C frontend test-coverage
	@echo "Running frontend-beheer-2024 tests (vitest)..."
	@$(MAKE) -C frontend-beheer-2024 test-coverage
	@echo "Running frontend-cms tests (vitest)..."
	@$(MAKE) -C frontend-cms test-coverage
	@echo "All tests passed!"
	@printf '\n\033[1mCoverage summary (line %%)\033[0m: '
	@BE=$$(python3 -c "import json; print(round(json.load(open('backend/coverage.json'))['totals']['percent_covered'], 1))" 2>/dev/null || echo "n/a"); \
	FE=$$(python3 -c "import json; print(round(json.load(open('frontend/coverage/coverage-summary.json'))['total']['lines']['pct'], 1))" 2>/dev/null || echo "n/a"); \
	BH=$$(python3 -c "import json; print(round(json.load(open('frontend-beheer-2024/coverage/coverage-summary.json'))['total']['lines']['pct'], 1))" 2>/dev/null || echo "n/a"); \
	CMS=$$(python3 -c "import json; print(round(json.load(open('frontend-cms/coverage/coverage-summary.json'))['total']['lines']['pct'], 1))" 2>/dev/null || echo "n/a"); \
	printf 'backend %s%% | frontend %s%% | frontend-beheer-2024 %s%% | frontend-cms %s%%\n\n' "$$BE" "$$FE" "$$BH" "$$CMS"

test-integration: ## Run backend integration tests (requires DB)
	@echo "Running backend integration tests..."
	@$(MAKE) -C backend test-integration
	@echo "Integration tests completed"

test-backend: ## Run all backend tests with coverage
	@$(MAKE) -C backend test-cov

test-critical: ## Fast critical gate (~30s, no services needed)
	@$(MAKE) -C backend test-critical

test-cov: ## Run backend tests with HTML coverage report
	@echo "Running tests with coverage..."
	@$(MAKE) -C backend test-cov-html
	@echo "Coverage report: backend/htmlcov/index.html"

test-watch: ## Run backend tests in watch mode
	@echo "Running tests in watch mode (Ctrl+C to stop)..."
	@$(MAKE) -C backend test-watch

test-e2e: .is-up ## Run Playwright E2E tests (requires services up)
	@echo "Running E2E tests..."
	$(MAKE) -C frontend e2e
	$(MAKE) -C frontend-beheer-2024 e2e
	@echo "E2E tests completed"

test-quick: ## Quick gate: critical + frontend unit (no services needed)
	@echo "Running quick gate..."
	@$(MAKE) --no-print-directory test-critical
	@$(MAKE) -C frontend test-run
	@$(MAKE) -C frontend-beheer-2024 test-run
	@echo "Quick gate passed!"

##@ Security

# Every scan runs even if an earlier one fails, but any failure fails the
# target — CI runs these commands directly, so a passing `make audit` must
# mean a passing pipeline.
audit: ## Dependency vulnerability scan (uv audit + npm audit)
	@failed=""; \
	echo "Scanning backend dependencies..."; \
	$(MAKE) -C backend audit || failed="$$failed backend"; \
	echo "Scanning frontend dependencies..."; \
	$(MAKE) -C frontend audit || failed="$$failed frontend"; \
	$(MAKE) -C frontend-beheer-2024 audit || failed="$$failed frontend-beheer-2024"; \
	$(MAKE) -C frontend-cms audit || failed="$$failed frontend-cms"; \
	if [ -n "$$failed" ]; then echo "Audit failed:$$failed"; exit 1; fi

##@ Harbor

##@ Help

help: ## Show this help
	@echo "Algoritmeregister"
	@echo ""
	@echo "Available commands:"
	@awk 'BEGIN {FS = ":.*##"; printf "\nUsage:\n  make \033[36m<target>\033[0m\n"} /^[a-zA-Z0-9_-]+:.*?##/ { printf "  \033[36m%-35s\033[0m  %s\n", $$1, $$2 } /^##@/ { printf "\n\033[1m%s\033[0m\n", substr($$0, 5) } ' $(MAKEFILE_LIST)
