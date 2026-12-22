.PHONY: install dev on build lint format format-check typecheck check test test-run test-coverage e2e e2e-install audit build-widget image push_image help
.DEFAULT_GOAL := help

install: ## Install npm dependencies
	npm install

dev: ## Start development server
	npm run dev

on: ## Start development server on port 3001
	npm run dev -- --port 3001

build: ## Build for production
	npm run build

lint: ## Run ESLint
	npm run lint

format: ## Format with Prettier
	npm run format

format-check: ## Check formatting without fixing
	npm run format:check

typecheck: ## Run TypeScript type check
	npm run typecheck

check: lint format-check typecheck ## Run all static checks

test: ## Run Vitest in watch mode
	npm run test

test-run: ## Run Vitest once (CI)
	npm run test:run

test-coverage: ## Run Vitest with coverage
	npm run test:coverage

e2e: ## Run Playwright E2E tests
	npm run e2e

e2e-install: ## Install Playwright browsers
	npm run e2e:install

audit: ## npm vulnerability audit
	npm audit --audit-level=high

##@ IDA widget

IDA_APP_DIR  ?= ../../ida-app
IDA_APP_REF  ?= main

build-widget: ## Build the assistant bundle from ida-app into public/ida (override with IDA_APP_DIR= / IDA_APP_REF=)
	@if [ ! -d "$(IDA_APP_DIR)/.git" ]; then \
		echo "==> ida-app ontbreekt in $(IDA_APP_DIR); klonen op $(IDA_APP_REF)"; \
		git clone --branch "$(IDA_APP_REF)" "$(IDA_APP_REPO)" "$(IDA_APP_DIR)" || { \
			echo "FOUT: klonen mislukt -- bestaat '$(IDA_APP_REF)' al op de remote?"; \
			exit 1; }; \
	fi
	@if ! grep -q allowedDomains "$(IDA_APP_DIR)/frontend/src/config/widgetSettings.ts" 2>/dev/null; then \
		echo "FOUT: $(IDA_APP_DIR) kent allowedDomains niet."; \
		echo "      Haal de nieuwste '$(IDA_APP_REF)' op; die checkout staat op"; \
		echo "      '$$(git -C $(IDA_APP_DIR) branch --show-current)'."; \
		echo "      Wissel daar zelf van branch: dit doel doet dat bewust niet, om"; \
		echo "      niet-gecommit werk in je checkout niet te overschrijven."; \
		exit 1; \
	fi
	@[ -d "$(IDA_APP_DIR)/frontend/node_modules" ] || (cd $(IDA_APP_DIR)/frontend && npm ci)
	cd $(IDA_APP_DIR)/frontend && rm -rf dist && npx vite build --config vite.config.widget.ts
	@mkdir -p public/ida && find public/ida -mindepth 1 -delete
	@cp -r $(IDA_APP_DIR)/frontend/dist/. public/ida/
	@echo "==> public/ida bijgewerkt uit ida-app $$(git -C $(IDA_APP_DIR) rev-parse --short HEAD)"

##@ Docker / registry

image: ## Build production Docker image (repo root context)
	cd .. && docker build -t algreg_frontend_override -f frontend/Dockerfile .

help: ## Show this help
	@awk 'BEGIN {FS = ":.*##"; printf "\nUsage:\n  make \033[36m<target>\033[0m\n\nTargets:\n"} /^[a-zA-Z0-9_-]+:.*?##/ { printf "  \033[36m%-28s\033[0m %s\n", $$1, $$2 }' $(MAKEFILE_LIST)
