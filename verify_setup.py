#!/usr/bin/env python3
"""
Quick verification - all packages installed check
"""
import sys

print("="*50)
print("PYTHON PACKAGE VERIFICATION")
print("="*50)

packages = {
    'langchain': 'LangChain framework',
    'langchain_community': 'LangChain community',
    'llama_index': 'LlamaIndex framework',
    'weaviate': 'Weaviate client',
    'openai': 'OpenAI API',
    'tiktoken': 'Token counting',
    'pandas': 'Data manipulation',
    'numpy': 'Numerical computing',
    'openpyxl': 'Excel file support',
    'sqlalchemy': 'SQL toolkit',
    'psycopg2': 'PostgreSQL adapter',
    'pgvector': 'pgvector support',
    'bs4': 'BeautifulSoup',
    'requests': 'HTTP library',
    'aiohttp': 'Async HTTP',
    'scrapy': 'Web scraping',
    'pytest': 'Testing framework',
    'black': 'Code formatter',
    'flake8': 'Linter',
    'rich': 'Terminal formatting',
    'tqdm': 'Progress bars',
    'dotenv': 'Environment variables'
}

missing = []
installed = []

for pkg, desc in packages.items():
    try:
        __import__(pkg)
        installed.append(f"✅ {desc} ({pkg})")
    except ImportError:
        missing.append(pkg)
        print(f"❌ {desc} ({pkg}) - MISSING")

print("\nINSTALLED PACKAGES:")
for item in installed:
    print(item)

if missing:
    print(f"\n⚠️  Missing {len(missing)} packages:")
    print(f"Run: pip install {' '.join(missing)}")
else:
    print("\n✅ ALL PACKAGES INSTALLED SUCCESSFULLY!")
    print("You're ready for Step 2: MCP Server Configuration")

print("="*50)
