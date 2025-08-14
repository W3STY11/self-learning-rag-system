#!/bin/bash

# Colors for output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
NC='\033[0m' # No Color

echo "========================================="
echo "    Installation Verification Script"
echo "========================================="
echo ""

# Track if any checks fail
FAILED=0

# Function to check command exists
check_command() {
    if command -v $1 &> /dev/null; then
        echo -e "${GREEN}✓${NC} $1 is installed ($(command -v $1))"
        if [ ! -z "$2" ]; then
            VERSION=$($2)
            echo "  Version: $VERSION"
        fi
    else
        echo -e "${RED}✗${NC} $1 is NOT installed"
        FAILED=1
    fi
}

# Function to check Python package
check_python_package() {
    if python -c "import $1" 2>/dev/null; then
        VERSION=$(python -c "import $1; print(getattr($1, '__version__', 'installed'))" 2>/dev/null || echo "installed")
        echo -e "${GREEN}✓${NC} $1: $VERSION"
    else
        echo -e "${RED}✗${NC} $1: NOT installed"
        FAILED=1
    fi
}

echo "1. Checking System Packages"
echo "----------------------------"
check_command "psql" "psql --version"
check_command "postgres" "postgres --version"
check_command "python3" "python3 --version"
check_command "pip3" "pip3 --version"
check_command "node" "node --version"
check_command "npm" "npm --version"
echo ""

echo "2. Checking PostgreSQL Database"
echo "--------------------------------"
# Check if PostgreSQL is running
if systemctl is-active --quiet postgresql; then
    echo -e "${GREEN}✓${NC} PostgreSQL service is running"
else
    echo -e "${RED}✗${NC} PostgreSQL service is NOT running"
    FAILED=1
fi

# Check database and user
DB_CHECK=$(sudo -u postgres psql -t -c "SELECT 1 FROM pg_database WHERE datname='rag_db'" 2>/dev/null)
if [ "$DB_CHECK" = " 1" ]; then
    echo -e "${GREEN}✓${NC} Database 'rag_db' exists"
else
    echo -e "${RED}✗${NC} Database 'rag_db' does NOT exist"
    FAILED=1
fi

USER_CHECK=$(sudo -u postgres psql -t -c "SELECT 1 FROM pg_user WHERE usename='raguser'" 2>/dev/null)
if [ "$USER_CHECK" = " 1" ]; then
    echo -e "${GREEN}✓${NC} User 'raguser' exists"
else
    echo -e "${RED}✗${NC} User 'raguser' does NOT exist"
    FAILED=1
fi

# Check pgvector extension
VECTOR_CHECK=$(sudo -u postgres psql -d rag_db -t -c "SELECT 1 FROM pg_extension WHERE extname='vector'" 2>/dev/null)
if [ "$VECTOR_CHECK" = " 1" ]; then
    echo -e "${GREEN}✓${NC} pgvector extension is installed in rag_db"
else
    echo -e "${RED}✗${NC} pgvector extension is NOT installed in rag_db"
    FAILED=1
fi
echo ""

echo "3. Checking Python Virtual Environment"
echo "---------------------------------------"
if [ -d "venv" ]; then
    echo -e "${GREEN}✓${NC} Virtual environment directory exists"
    
    # Check if we're in the virtual environment
    if [ "$VIRTUAL_ENV" != "" ]; then
        echo -e "${GREEN}✓${NC} Virtual environment is activated"
        echo "  Path: $VIRTUAL_ENV"
    else
        echo -e "${YELLOW}!${NC} Virtual environment exists but is NOT activated"
        echo "  Run: source venv/bin/activate"
    fi
else
    echo -e "${RED}✗${NC} Virtual environment directory NOT found"
    FAILED=1
fi
echo ""

echo "4. Checking Python Packages"
echo "----------------------------"
# Only check if venv is activated
if [ "$VIRTUAL_ENV" != "" ]; then
    # Core packages
    echo "Core packages:"
    check_python_package "langchain"
    check_python_package "langchain_community"
    check_python_package "llama_index"
    check_python_package "weaviate"
    check_python_package "openai"
    check_python_package "tiktoken"
    
    echo -e "\nData packages:"
    check_python_package "pandas"
    check_python_package "numpy"
    check_python_package "openpyxl"
    check_python_package "sqlalchemy"
    check_python_package "psycopg2"
    check_python_package "pgvector"
    
    echo -e "\nWeb scraping packages:"
    check_python_package "bs4"
    check_python_package "requests"
    check_python_package "aiohttp"
    check_python_package "scrapy"
    
    echo -e "\nDevelopment packages:"
    check_python_package "pytest"
    check_python_package "black"
    check_python_package "flake8"
    check_python_package "rich"
    check_python_package "tqdm"
    check_python_package "dotenv"
else
    echo -e "${YELLOW}!${NC} Please activate virtual environment first to check Python packages"
    echo "  Run: source venv/bin/activate"
fi
echo ""

echo "5. Testing Database Connection"
echo "-------------------------------"
if [ "$VIRTUAL_ENV" != "" ]; then
    python3 -c "
import psycopg2
try:
    conn = psycopg2.connect(
        dbname='rag_db',
        user='raguser',
        password='secure_password_here',
        host='localhost'
    )
    conn.close()
    print('\033[0;32m✓\033[0m Successfully connected to PostgreSQL database')
except Exception as e:
    print('\033[0;31m✗\033[0m Failed to connect to database:', str(e))
" 2>/dev/null || echo -e "${RED}✗${NC} Database connection test failed"
else
    echo -e "${YELLOW}!${NC} Activate virtual environment to test database connection"
fi
echo ""

echo "========================================="
if [ $FAILED -eq 0 ]; then
    echo -e "${GREEN}All checks passed successfully!${NC}"
else
    echo -e "${RED}Some checks failed. Please review the output above.${NC}"
fi
echo "========================================="

# Additional quick test script
echo ""
echo "6. Quick Import Test (if venv is active)"
echo "-----------------------------------------"
if [ "$VIRTUAL_ENV" != "" ]; then
    python3 -c "
try:
    import langchain
    import weaviate
    import pandas as pd
    import numpy as np
    from pgvector.psycopg2 import register_vector
    print('\033[0;32m✓\033[0m All critical imports successful')
except ImportError as e:
    print('\033[0;31m✗\033[0m Import error:', str(e))
"
fi
