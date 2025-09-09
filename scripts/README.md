# Scripts

This directory contains utility scripts for the SEC RAG project.

## Available Scripts

### `start.sh`
A convenience script to start the FastAPI application.

**Usage:**
```bash
./scripts/start.sh
```

**Features:**
- Automatically installs dependencies using `uv sync`
- Checks for required environment variables
- Starts the FastAPI application
- Provides helpful status information

**Requirements:**
- `uv` package manager must be installed
- `.env` file with `GOOGLE_API_KEY` should exist in the project root

**What it does:**
1. Validates that uv is installed
2. Checks for `.env` file and warns if missing
3. Installs Python dependencies
4. Starts the FastAPI server

The script will display the API endpoints and documentation URLs when it starts successfully.
