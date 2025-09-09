.PHONY: help install run dev docs test clean format lint

# Default target
help: ## Show this help message
	@echo "SEC RAG API Development Commands:"
	@echo ""
	@grep -E '^[a-zA-Z_-]+:.*?## .*$$' $(MAKEFILE_LIST) | sort | awk 'BEGIN {FS = ":.*?## "}; {printf "  \033[36m%-15s\033[0m %s\n", $$1, $$2}'

# Install dependencies
install: ## Install project dependencies using uv
	@echo "Installing dependencies..."
	uv sync

# Run the FastAPI application
run: ## Start the FastAPI application
	@echo "Starting FastAPI application..."
	uv run python -m app.main

# Run in development mode with auto-reload
dev: ## Start the FastAPI application in development mode
	@echo "Starting FastAPI application in development mode..."
	uv run uvicorn app.main:app --reload --host 0.0.0.0 --port 8000

# Open API documentation in browser
docs: ## Open FastAPI documentation in browser
	@echo "Opening API documentation..."
	@if command -v open >/dev/null 2>&1; then \
		open http://localhost:8000/docs; \
	elif command -v xdg-open >/dev/null 2>&1; then \
		xdg-open http://localhost:8000/docs; \
	else \
		echo "Please open http://localhost:8000/docs in your browser"; \
	fi

# Run tests (placeholder for future tests)
test: ## Run tests
	@echo "Running tests..."
	@echo "Testing API health..."
	@if command -v curl >/dev/null 2>&1; then \
		curl -s http://localhost:8000/ | head -1; \
		echo ""; \
	else \
		echo "curl not available, skipping API test"; \
	fi
	@echo "No additional tests defined yet. Add tests to this target when ready."

# Clean up generated files
clean: ## Clean up cache files and temporary data
	@echo "Cleaning up..."
	find . -type d -name "__pycache__" -exec rm -rf {} +
	find . -type f -name "*.pyc" -delete
	find . -type f -name "*.pyo" -delete
	find . -type f -name ".DS_Store" -delete

# Format code
format: ## Format code using ruff
	@echo "Formatting code..."
	ruff format .

# Lint code
lint: ## Lint code using ruff
	@echo "Linting code..."
	ruff check . --fix


# Show API status
status: ## Show API status and endpoints
	@echo "API Status:"
	@echo "  - Root:        http://localhost:8000/"
	@echo "  - Docs:        http://localhost:8000/docs"
	@echo "  - ReDoc:       http://localhost:8000/redoc"
	@echo "  - OpenAPI:     http://localhost:8000/openapi.json"
	@echo ""
	@echo "Endpoints:"
	@echo "  - POST /ask/              - Ask questions against SEC filings"
	@echo "  - POST /ask/stream        - Ask questions with streaming response"
	@echo "  - GET  /documents/        - Retrieve documents"
	@echo "  - POST /documents/        - Insert new documents"
	@echo "  - GET  /documents/context7/search?q=<name> - Search Context7 libraries"
	@echo "  - GET  /documents/context7/docs?library_id=<id> - Get Context7 documentation"

# Check if API is running
check: ## Check if the API is running
	@echo "Checking API status..."
	@if command -v curl >/dev/null 2>&1; then \
		response=$$(curl -s -o /dev/null -w "%{http_code}" http://localhost:8000/); \
		if [ $$response -eq 200 ]; then \
			echo "✅ API is running at http://localhost:8000"; \
		else \
			echo "❌ API is not responding (HTTP $$response)"; \
		fi; \
	else \
		echo "curl not available, cannot check API status"; \
	fi

# Create .env template
env: ## Create a .env template file
	@echo "Creating .env template..."
	@if [ ! -f .env ]; then \
		echo "# SEC RAG API Environment Variables" > .env; \
		echo "# Add your Google AI API key here" >> .env; \
		echo "GOOGLE_API_KEY=your_google_api_key_here" >> .env; \
		echo "✅ Created .env template file"; \
		echo "Please edit .env and add your actual GOOGLE_API_KEY"; \
	else \
		echo "ℹ️  .env file already exists"; \
	fi

# Setup development environment
setup: install env ## Setup complete development environment
	@echo "Development environment setup complete!"
	@echo ""
	@echo "Next steps:"
	@echo "  1. Edit .env file with your GOOGLE_API_KEY"
	@echo "  2. Run 'make dev' to start the API in development mode"
	@echo "  3. Visit http://localhost:8000/docs for API documentation"

# Generate frontend API client/types from OpenAPI
frontend-codegen: ## Generate frontend API client/types for React from OpenAPI
	@echo "Generating frontend client/types from OpenAPI..."
	@if curl -sf http://localhost:8000/openapi.json >/dev/null; then \
		cd frontend && npx --yes @hey-api/openapi-ts; \
	else \
		echo "❌ Backend OpenAPI not reachable at http://localhost:8000/openapi.json"; \
		echo "   Start the API (make dev) or update frontend/openapi-ts.config.mjs input"; \
		exit 1; \
	fi
	@echo "✅ Generated client in frontend/src/client"

# Start frontend development server
frontend-dev: ## Start the frontend development server
	@echo "Starting frontend development server..."
	@cd frontend && npm run dev

# Start full-stack development (backend + frontend)
dev-full: ## Start both backend and frontend in development mode
	@echo "Starting full-stack development..."
	@echo "Backend: http://localhost:8000"
	@echo "Frontend: http://localhost:5173"
	@echo "API Docs: http://localhost:8000/docs"
	@echo "Press Ctrl+C to stop both services"
	@make dev &
	@sleep 3 && cd frontend && npm run dev

# Check frontend status
frontend-status: ## Check if frontend development server is running
	@echo "Checking frontend status..."
	@if curl -sf http://localhost:5173 >/dev/null; then \
		echo "✅ Frontend is running at http://localhost:5173"; \
	else \
		echo "❌ Frontend is not responding at http://localhost:5173"; \
		echo "   Start with: make frontend-dev"; \
	fi

# Clean frontend build artifacts
frontend-clean: ## Clean frontend build artifacts and dependencies
	@echo "Cleaning frontend..."
	@cd frontend && rm -rf node_modules dist .vite

# Install frontend dependencies
frontend-install: ## Install frontend dependencies
	@echo "Installing frontend dependencies..."
	@cd frontend && npm install

# Build frontend for production
frontend-build: ## Build frontend for production
	@echo "Building frontend for production..."
	@cd frontend && npm run build

