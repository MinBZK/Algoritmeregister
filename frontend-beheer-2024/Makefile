.PHONY: install dev on build lint lint-fix format format-check typecheck check test test-run test-coverage e2e e2e-install audit temp_override_deployment help
.DEFAULT_GOAL := help

install: ## Install npm dependencies
	npm install

dev on: ## Start development server (port 8080)
	npm run dev

build: ## Build for production
	npm run build

lint: ## Run ESLint (check-only, CI gate)
	npm run lint

lint-fix: ## Run ESLint with auto-fix
	npm run lint:fix

format: ## Format with Prettier
	npm run format

format-check: ## Check formatting without fixing
	npm run format:check

typecheck: ## Run TypeScript type check (hard gate)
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

##@ Docker / registry

help: ## Show this help
	@awk 'BEGIN {FS = ":.*##"; printf "\nUsage:\n  make \033[36m<target>\033[0m\n\nTargets:\n"} /^[a-zA-Z0-9_-]+:.*?##/ { printf "  \033[36m%-28s\033[0m %s\n", $$1, $$2 }' $(MAKEFILE_LIST)
