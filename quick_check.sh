#!/bin/bash

# RAG System Quick Prerequisites Check - FIXED VERSION
# Run this first for a quick overview

echo "========================================"
echo "RAG System Prerequisites Quick Check"
echo "========================================"
echo ""

# Color codes
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
NC='\033[0m' # No Color

# Track issues
ISSUES=0

echo "1. SYSTEM PACKAGES"
echo "-------------------"

# Check PostgreSQL
if command -v psql &> /dev/null; then
    VERSION=$(psql --version | awk '{print $3}')
    echo -e "${GREEN}✓${NC} PostgreSQL installed (version $VERSION)"
else
    echo -e "${RED}✗${NC} PostgreSQL not found"
    ((ISSUES++))
fi

# Check if PostgreSQL is running
if systemctl is-active --quiet postgresql; then
    echo -e "${GREEN}✓${NC} PostgreSQL service is running"
else
    echo -e "${YELLOW}⚠${NC} PostgreSQL service is not running"
    echo "  Fix: sudo systemctl start postgresql"
    ((ISSUES++))
fi

# Check Node.js
if command -v node &> /dev/null; then
    VERSION=$(node --version)
    echo -e "${GREEN}✓${NC} Node.js installed (version $VERSION)"
else
    echo -e "${RED}✗${NC} Node.js not found"
    ((ISSUES++))
fi

# Check npm
if command -v npm &> /dev/null; then
    VERSION=$(npm --version)
    echo -e "${GREEN}✓${NC} npm installed (version $VERSION)"
else
    echo -e "${RED}✗${NC} npm not found"
    ((ISSUES++))
fi

# Check Python3
if command -v python3 &> /dev/null; then
    VERSION=$(python3 --version | awk '{print $2}')
    echo -e "${GREEN}✓${NC} Python3 installed (version $VERSION)"
else
    echo -e "${RED}✗${NC} Python3 not found"
    ((ISSUES++))
fi

echo ""
echo "2. POSTGRESQL DATABASE"
echo "----------------------"

# Check if database exists and user can connect
if PGPASSWORD='secure_password_here' psql -U raguser -d rag_db -h localhost -c '\q' 2>/dev/null; then
    echo -e "${GREEN}✓${NC} Database 'rag_db' exists and accessible"
    
    # Check pgvector extension
    if PGPASSWORD='secure_password_here' psql -U raguser -d rag_db -h localhost -c "SELECT extname FROM pg_extension WHERE extname = 'vector';" 2>/dev/null | grep -q vector; then
        echo -e "${GREEN}✓${NC} pgvector extension is installed"
    else
        echo -e "${RED}✗${NC} pgvector extension not found"
        echo "  Fix: sudo -u postgres psql -d rag_db -c 'CREATE EXTENSION vector;'"
        ((ISSUES++))
    fi
else
    echo -e "${RED}✗${NC} Cannot connect to database 'rag_db' as user 'raguser'"
    echo "  This could mean:"
    echo "  - Database doesn't exist"
    echo "  - User doesn't exist"
    echo "  - Wrong password"
    echo ""
    echo "  To fix, run these commands:"
    echo "  sudo -u postgres psql"
    echo "  CREATE DATABASE rag_db;"
    echo "  CREATE USER raguser WITH PASSWORD 'secure_password_here';"
    echo "  GRANT ALL PRIVILEGES ON DATABASE rag_db TO raguser;"
    echo "  \\c rag_db"
    echo "  CREATE EXTENSION IF NOT EXISTS vector;"
    echo "  \\q"
    ((ISSUES++))
fi

echo ""
echo "3. PYTHON ENVIRONMENT"
echo "--------------------"

# Check if venv directory exists
if [ -d "venv" ]; then
    echo -e "${GREEN}✓${NC} Virtual environment directory exists"
else
    echo -e "${YELLOW}⚠${NC} Virtual environment directory not found"
    echo "  Fix: python3 -m venv venv"
    ((ISSUES++))
fi

# Check if we're in a virtual environment
if [ -n "$VIRTUAL_ENV" ]; then
    echo -e "${GREEN}✓${NC} Virtual environment is active"
    echo "  Path: $VIRTUAL_ENV"
else
    echo -e "${YELLOW}⚠${NC} Virtual environment is not active"
    echo "  Fix: source venv/bin/activate"
fi

echo ""
echo "4. PYTHON PACKAGES (Quick Check)"
echo "--------------------------------"

# Quick check for key packages (only if venv is active)
if [ -n "$VIRTUAL_ENV" ]; then
    # Updated with CORRECT package names
    declare -A PACKAGES=(
        ["langchain"]="LangChain"
        ["pandas"]="Pandas"
        ["psycopg2-binary"]="PostgreSQL adapter"
        ["weaviate-client"]="Weaviate client"
        ["openai"]="OpenAI API"
        ["langchain-community"]="LangChain Community"
        ["llama-index"]="LlamaIndex"
        ["tiktoken"]="Tiktoken"
        ["sqlalchemy"]="SQLAlchemy"
        ["pgvector"]="pgvector"
        ["rich"]="Rich (formatting)"
    )
    
    for pkg in "${!PACKAGES[@]}"; do
        if pip show "$pkg" &>/dev/null; then
            VERSION=$(pip show "$pkg" | grep Version | awk '{print $2}')
            echo -e "${GREEN}✓${NC} ${PACKAGES[$pkg]} ($pkg v$VERSION)"
        else
            echo -e "${RED}✗${NC} ${PACKAGES[$pkg]} ($pkg) not installed"
            ((ISSUES++))
        fi
    done
    
    echo ""
    echo "Note: Run the Python verification script for complete package check"
else
    echo -e "${YELLOW}⚠${NC} Cannot check packages - activate virtual environment first"
fi

echo ""
echo "========================================"
echo "SUMMARY"
echo "========================================"

if [ $ISSUES -eq 0 ]; then
    echo -e "${GREEN}✅ All quick checks passed!${NC}"
    echo ""
    echo "Your Step 1 prerequisites are complete!"
    echo "You can proceed to Step 2: MCP Server Configuration"
    echo ""
    echo "For a more detailed verification, you can also run:"
    echo "  python3 verify_setup.py"
else
    echo -e "${YELLOW}Found $ISSUES issue(s) that need attention${NC}"
    echo ""
    echo "After fixing issues, run:"
    echo "  1. This script again: ./quick_check.sh"
    echo "  2. Python verification: python3 verify_setup.py"
fi

echo ""
echo "========================================"

exit $ISSUES
