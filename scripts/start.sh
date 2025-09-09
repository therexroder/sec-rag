#!/bin/bash

# SEC RAG API Startup Script
# This script provides a simple way to start the FastAPI application

set -e  # Exit on any error

echo "🚀 SEC RAG API Startup Script"
echo "============================"

# Check if .env file exists
if [ ! -f ".env" ]; then
    echo "⚠️  Warning: .env file not found!"
    echo "   Please create a .env file with your GOOGLE_API_KEY"
    echo "   Example: GOOGLE_API_KEY=your_api_key_here"
    echo ""
fi

# Check if uv is available
if ! command -v uv &> /dev/null; then
    echo "❌ Error: uv is not installed!"
    echo "   Please install uv first: https://github.com/astral-sh/uv"
    exit 1
fi

# Install dependencies if needed
echo "📦 Installing dependencies..."
uv sync

# Start the application
echo "🌟 Starting FastAPI application..."
echo ""
echo "API will be available at:"
echo "  - http://localhost:8000/docs (Swagger UI)"
echo "  - http://localhost:8000/redoc (ReDoc)"
echo ""
echo "Press Ctrl+C to stop the server"
echo ""

cd app && python main.py
