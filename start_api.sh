#!/bin/bash

# RAG System API Startup Script

echo "🚀 Starting RAG System API..."

# Check if .env exists
if [ ! -f .env ]; then
    echo "⚠️  .env file not found. Creating from .env.example..."
    cp .env.example .env
    echo "📝 Please update .env with your database credentials"
fi

# Option 1: Run with Docker Compose (recommended for production)
if command -v docker-compose &> /dev/null; then
    echo "🐳 Docker Compose detected. Starting services..."
    docker-compose up -d
    echo "✅ Services started!"
    echo "📚 API Documentation: http://localhost:8000/docs"
    echo "📊 Health Check: http://localhost:8000/health"
    echo "📈 Statistics: http://localhost:8000/stats"
    echo ""
    echo "To stop services: docker-compose down"
    echo "To view logs: docker-compose logs -f api"
else
    echo "🐍 Running locally with Python..."
    
    # Check Redis
    if command -v redis-cli &> /dev/null; then
        redis-cli ping > /dev/null 2>&1
        if [ $? -ne 0 ]; then
            echo "Starting Redis..."
            redis-server --daemonize yes
        else
            echo "✅ Redis is running"
        fi
    else
        echo "⚠️  Redis not found. Caching will be disabled."
    fi
    
    # Start API server
    echo "Starting API server..."
    python scripts/api_server.py &
    API_PID=$!
    
    echo "✅ API server started (PID: $API_PID)"
    echo "📚 API Documentation: http://localhost:8000/docs"
    echo "📊 Health Check: http://localhost:8000/health"
    echo "📈 Statistics: http://localhost:8000/stats"
    echo ""
    echo "To stop: kill $API_PID"
    
    # Save PID for stop script
    echo $API_PID > .api.pid
fi