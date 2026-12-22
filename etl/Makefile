.PHONY: on help
.DEFAULT_GOAL := help

on: ## Run ETL API locally (reload, port 8001)
	uv run uvicorn app.main:app --reload --port 8001

help: ## Show this help
	@awk 'BEGIN {FS = ":.*##"; printf "\nUsage:\n  make \033[36m<target>\033[0m\n\nTargets:\n"} /^[a-zA-Z0-9_-]+:.*?##/ { printf "  \033[36m%-28s\033[0m %s\n", $$1, $$2 }' $(MAKEFILE_LIST)
