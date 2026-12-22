# nltk>=3.10's CWD-import guard misfires for this project layout: `backend/.venv`
# (and thus the installed `regex` package) sits inside the CWD it's guarding
# against once you `cd backend`. Not an issue in prod, where the venv lives
# outside WORKDIR.
export NLTK_DISABLE_IMPORT_SECURITY := 1

# Lokaal is er geen deploy-tag; -dirty betekent niet-gecommitte wijzigingen.
export APP_VERSION ?= $(shell git describe --tags --always --dirty 2>/dev/null)

# A recipe that pipes into tee (eval-*) or psql (pg_restore) must fail when the
# first command fails, not take tee's exit status.
SHELL := /bin/bash
.SHELLFLAGS := -o pipefail -c

.PHONY: install format lint typecheck check test test-critical test-rag test-cov test-cov-html test-integration test-watch dev on rag-rebuild audit help
.DEFAULT_GOAL := help

install: ## Sync all dependencies including dev
	uv sync --all-extras

format: install ## Auto-fix formatting and import order
	uv run ruff format app common alembic tests
	uv run ruff check --fix-only app common alembic tests

lint: install ## Check lint (no auto-fix)
	uv run ruff check app common alembic tests
	uv run ruff format --check app common alembic tests

typecheck: install ## Run ty type checker
	uv run ty check app common alembic tests

check: install lint typecheck ## Run all static checks (CI gate)

test: install ## Run full test suite with coverage
	uv run pytest

test-critical: install ## Fast critical gate (marked tests only, ~30s)
	uv run pytest tests -m critical --no-cov

test-cov: install ## Run tests with XML coverage report (for CI/SonarQube)
	uv run pytest --cov=app --cov=common --cov-report=xml --cov-report=term-missing

test-cov-html: install ## Run tests with HTML coverage report (htmlcov/index.html)
	uv run pytest tests -v --cov=app --cov=common --cov-report=term-missing --cov-report=html

test-rag: install ## RAG unit tests only (tests/rag without integration; no DB writes, ~5s)
	uv run pytest tests/rag -m "not integration" --no-cov

test-integration: install ## Run integration tests (requires DB)
	uv run pytest tests -m integration -v

test-watch: install ## Run tests in watch mode (re-run on file change)
	uv run pytest tests -v -f

audit: ## Dependency vulnerability scan (the CI job runs this exact target)
	uv audit --frozen --preview-features audit-command

##@ Development

dev on: install ## Run migrations and start dev server
	uv run alembic upgrade head
	uv run fastapi dev --port 8000

##@ RAG index

rag-rebuild: ## Rebuild the RAG index (all sources; RAG_SOURCE=publication for one)
	uv run python -m etl.jobs.index_rag $(if $(RAG_SOURCE),--source $(RAG_SOURCE),--all)

##@ Docker / registry

help: ## Show this help
	@awk 'BEGIN {FS = ":.*##"; printf "\nUsage:\n  make \033[36m<target>\033[0m\n\nTargets:\n"} /^[a-zA-Z0-9_-]+:.*?##/ { printf "  \033[36m%-28s\033[0m %s\n", $$1, $$2 }' $(MAKEFILE_LIST)

postgres-up: ## Start postgres container
	docker compose up -d db

postgres-down: ## Stop postgres container
	docker compose stop db
	docker compose rm -f db

postgres-logs: ## Stream postgres logs
	docker compose logs -f db

##@ AR static content

fill-db-with-ar-content: ## Import AR static content (nl-only by default) -- pass SOURCE=path to override
	uv run python -m scripts.import_ar_content $(SOURCE)
