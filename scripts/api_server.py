#!/usr/bin/env python3
"""
Production FastAPI server for RAG system
Provides REST API with caching, rate limiting, and async processing
"""

import os
import json
import hashlib
import time
from datetime import datetime
from typing import List, Dict, Optional, Any
from contextlib import asynccontextmanager
import asyncio
import logging

from fastapi import FastAPI, HTTPException, Request, Query, Depends
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
import redis.asyncio as redis
from slowapi import Limiter, _rate_limit_exceeded_handler
from slowapi.util import get_remote_address
from slowapi.errors import RateLimitExceeded
import uvicorn
from dotenv import load_dotenv

# Import our RAG query engines
import sys
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from scripts.rag_query import RAGQueryEngine
from scripts.hybrid_search import HybridSearchEngine

# Load environment variables
load_dotenv()

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

# Global variables
app_state = {}

# Rate limiter
limiter = Limiter(key_func=get_remote_address)

# Pydantic models for request/response
class SearchRequest(BaseModel):
    query: str = Field(..., min_length=1, max_length=500, description="Search query text")
    top_k: int = Field(5, ge=1, le=20, description="Number of results to return")
    min_similarity: float = Field(0.0, ge=0.0, le=1.0, description="Minimum similarity threshold")
    tables: Optional[List[str]] = Field(None, description="Filter by specific tables")
    
    class Config:
        json_schema_extra = {
            "example": {
                "query": "best AI tools for business",
                "top_k": 5,
                "min_similarity": 0.3,
                "tables": ["top_ai_tools", "youtube_videos"]
            }
        }

class HybridSearchRequest(BaseModel):
    query: str = Field(..., min_length=1, max_length=500, description="Search query text")
    top_k: int = Field(5, ge=1, le=20, description="Number of results to return")
    search_type: str = Field("hybrid", description="Search type: semantic, fulltext, or hybrid")
    tables: Optional[List[str]] = Field(None, description="Filter by specific tables")
    min_similarity: float = Field(0.0, ge=0.0, le=1.0, description="Minimum similarity threshold")
    semantic_weight: float = Field(1.0, ge=0.0, description="Weight for semantic results in hybrid mode")
    fulltext_weight: float = Field(1.0, ge=0.0, description="Weight for fulltext results in hybrid mode")
    
    class Config:
        json_schema_extra = {
            "example": {
                "query": "GPT-4 latest features",
                "top_k": 5,
                "search_type": "hybrid",
                "semantic_weight": 1.0,
                "fulltext_weight": 1.2
            }
        }

class SearchResult(BaseModel):
    id: int
    table_name: str
    row_id: int
    content: str
    similarity: float
    source_title: Optional[str]
    source_url: Optional[str]
    metadata: Dict[str, Any]

class SearchResponse(BaseModel):
    query: str
    results: List[SearchResult]
    cached: bool
    processing_time_ms: int
    model: str
    total_results: int
    timestamp: str

class HealthResponse(BaseModel):
    status: str
    database: str
    redis: str
    embeddings_loaded: bool
    uptime_seconds: int

class StatsResponse(BaseModel):
    total_embeddings: int
    tables_count: int
    tables: List[Dict[str, Any]]
    cache_stats: Dict[str, Any]
    model_info: Dict[str, Any]

class ClickTrackingRequest(BaseModel):
    query_text: str = Field(..., description="The search query that was performed")
    clicked_document_id: int = Field(..., description="The ID of the clicked document")
    table_name: str = Field(..., description="The table containing the clicked document") 
    source_url: Optional[str] = Field(None, description="URL of the clicked result")
    source_title: Optional[str] = Field(None, description="Title of the clicked result")
    search_type: str = Field("hybrid", description="Type of search performed")
    search_rank: int = Field(..., description="Position of result in search results (1-based)")
    session_id: Optional[str] = Field(None, description="Session identifier for tracking")
    
class ClickTrackingResponse(BaseModel):
    success: bool
    message: str
    click_id: Optional[int] = None

# Async context manager for app lifecycle
@asynccontextmanager
async def lifespan(app: FastAPI):
    """Manage app lifecycle - startup and shutdown"""
    # Startup
    logger.info("Starting RAG API server...")
    
    # Initialize Redis connection
    try:
        app_state['redis'] = await redis.Redis(
            host=os.getenv('REDIS_HOST', 'localhost'),
            port=int(os.getenv('REDIS_PORT', 6379)),
            db=int(os.getenv('REDIS_DB', 0)),
            decode_responses=True
        )
        await app_state['redis'].ping()
        logger.info("Redis connection established")
    except Exception as e:
        logger.warning(f"Redis connection failed: {e}. Caching disabled.")
        app_state['redis'] = None
    
    # Initialize RAG engines
    try:
        app_state['rag_engine'] = RAGQueryEngine()
        app_state['hybrid_engine'] = HybridSearchEngine()
        app_state['startup_time'] = time.time()
        logger.info("RAG engines initialized")
    except Exception as e:
        logger.error(f"Failed to initialize RAG engines: {e}")
        raise
    
    # Load stats
    await load_stats()
    
    yield
    
    # Shutdown
    logger.info("Shutting down RAG API server...")
    
    # Clean up connections
    if app_state.get('rag_engine'):
        app_state['rag_engine'].close()
    
    if app_state.get('redis'):
        await app_state['redis'].close()

# Create FastAPI app
app = FastAPI(
    title="RAG System API",
    description="Production-ready Retrieval Augmented Generation API for AI education content",
    version="1.0.0",
    lifespan=lifespan
)

# Add CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=os.getenv('CORS_ORIGINS', '*').split(','),
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Add rate limit error handler
app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)

async def load_stats():
    """Load database statistics"""
    try:
        # Get embedding stats from database
        import psycopg2
        from psycopg2.extras import RealDictCursor
        
        conn = psycopg2.connect(
            host=os.getenv('DB_HOST', 'localhost'),
            port=int(os.getenv('DB_PORT', 5432)),
            database=os.getenv('DB_NAME', 'rag_db'),
            user=os.getenv('DB_USER'),
            password=os.getenv('DB_PASSWORD')
        )
        
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            # Get total embeddings
            cur.execute("SELECT COUNT(*) as count FROM document_embeddings")
            app_state['total_embeddings'] = cur.fetchone()['count']
            
            # Get table stats
            cur.execute("""
                SELECT table_name, COUNT(*) as count 
                FROM document_embeddings 
                GROUP BY table_name 
                ORDER BY count DESC
            """)
            app_state['table_stats'] = cur.fetchall()
        
        conn.close()
        logger.info(f"Loaded stats: {app_state['total_embeddings']} embeddings across {len(app_state['table_stats'])} tables")
        
    except Exception as e:
        logger.error(f"Failed to load stats: {e}")
        app_state['total_embeddings'] = 0
        app_state['table_stats'] = []

def get_cache_key(request: SearchRequest) -> str:
    """Generate cache key for a search request"""
    key_data = {
        'query': request.query.lower(),
        'top_k': request.top_k,
        'min_similarity': request.min_similarity,
        'tables': sorted(request.tables) if request.tables else None
    }
    key_str = json.dumps(key_data, sort_keys=True)
    return f"rag:search:{hashlib.md5(key_str.encode()).hexdigest()}"

async def get_cached_result(cache_key: str) -> Optional[Dict]:
    """Get cached result from Redis"""
    if not app_state.get('redis'):
        return None
    
    try:
        cached = await app_state['redis'].get(cache_key)
        if cached:
            return json.loads(cached)
    except Exception as e:
        logger.warning(f"Cache get error: {e}")
    
    return None

async def set_cached_result(cache_key: str, result: Dict, ttl: int = 60):
    """Set cached result in Redis with TTL"""
    if not app_state.get('redis'):
        return
    
    try:
        await app_state['redis'].setex(
            cache_key,
            ttl,
            json.dumps(result, default=str)
        )
    except Exception as e:
        logger.warning(f"Cache set error: {e}")

@app.post("/search", response_model=SearchResponse)
@limiter.limit("100/minute")
async def search(request: Request, search_request: SearchRequest):
    """
    Perform semantic search on the RAG system
    
    Returns top-k most similar documents based on vector similarity
    """
    start_time = time.time()
    
    # Check cache
    cache_key = get_cache_key(search_request)
    cached_result = await get_cached_result(cache_key)
    
    if cached_result:
        cached_result['cached'] = True
        cached_result['processing_time_ms'] = int((time.time() - start_time) * 1000)
        return SearchResponse(**cached_result)
    
    # Perform search
    try:
        # Run search in thread pool to avoid blocking
        loop = asyncio.get_event_loop()
        results = await loop.run_in_executor(
            None,
            app_state['rag_engine'].semantic_search,
            search_request.query,
            search_request.top_k,
            search_request.min_similarity,
            search_request.tables
        )
        
        # Format response
        response_data = {
            'query': search_request.query,
            'results': results,
            'cached': False,
            'processing_time_ms': int((time.time() - start_time) * 1000),
            'model': app_state['rag_engine'].model_name,
            'total_results': len(results),
            'timestamp': datetime.now().isoformat()
        }
        
        # Cache the result
        await set_cached_result(cache_key, response_data)
        
        return SearchResponse(**response_data)
        
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        logger.error(f"Search error: {e}")
        raise HTTPException(status_code=500, detail="Internal server error during search")

@app.post("/hybrid-search")
@limiter.limit("100/minute")
async def hybrid_search(request: Request, search_request: HybridSearchRequest):
    """
    Perform hybrid search combining semantic and full-text search
    
    Uses Reciprocal Rank Fusion to merge results from:
    - Semantic search (embeddings) 
    - Full-text search (PostgreSQL ts_vector)
    """
    start_time = time.time()
    
    # Check cache
    cache_key = get_cache_key(search_request)
    cached_result = await get_cached_result(cache_key)
    
    if cached_result:
        cached_result['cached'] = True
        cached_result['processing_time_ms'] = int((time.time() - start_time) * 1000)
        return cached_result
    
    # Perform hybrid search
    try:
        # Run search in thread pool to avoid blocking
        loop = asyncio.get_event_loop()
        results = await loop.run_in_executor(
            None,
            app_state['hybrid_engine'].search,
            search_request.query,
            search_request.top_k,
            search_request.search_type,
            search_request.tables,
            search_request.min_similarity,
            search_request.semantic_weight,
            search_request.fulltext_weight
        )
        
        # Add caching metadata
        results['cached'] = False
        results['processing_time_ms'] = int((time.time() - start_time) * 1000)
        
        # Cache the result
        await set_cached_result(cache_key, results)
        
        return results
        
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        logger.error(f"Hybrid search error: {e}")
        raise HTTPException(status_code=500, detail="Internal server error during hybrid search")

@app.get("/health", response_model=HealthResponse)
async def health():
    """Health check endpoint"""
    # Check database connection
    db_status = "healthy"
    try:
        import psycopg2
        conn = psycopg2.connect(
            host=os.getenv('DB_HOST', 'localhost'),
            port=int(os.getenv('DB_PORT', 5432)),
            database=os.getenv('DB_NAME', 'rag_db'),
            user=os.getenv('DB_USER'),
            password=os.getenv('DB_PASSWORD')
        )
        conn.close()
    except:
        db_status = "unhealthy"
    
    # Check Redis connection
    redis_status = "healthy"
    if app_state.get('redis'):
        try:
            await app_state['redis'].ping()
        except:
            redis_status = "unhealthy"
    else:
        redis_status = "disabled"
    
    return HealthResponse(
        status="healthy" if db_status == "healthy" else "degraded",
        database=db_status,
        redis=redis_status,
        embeddings_loaded=app_state.get('rag_engine') is not None,
        uptime_seconds=int(time.time() - app_state.get('startup_time', time.time()))
    )

@app.get("/stats", response_model=StatsResponse)
async def stats():
    """Get system statistics"""
    # Get cache stats
    cache_stats = {}
    if app_state.get('redis'):
        try:
            info = await app_state['redis'].info('stats')
            cache_stats = {
                'hits': info.get('keyspace_hits', 0),
                'misses': info.get('keyspace_misses', 0),
                'hit_rate': round(info.get('keyspace_hits', 0) / max(1, info.get('keyspace_hits', 0) + info.get('keyspace_misses', 0)), 3)
            }
        except:
            cache_stats = {'status': 'unavailable'}
    else:
        cache_stats = {'status': 'disabled'}
    
    # Format table stats
    tables = [
        {
            'name': stat['table_name'],
            'embeddings_count': stat['count']
        }
        for stat in app_state.get('table_stats', [])
    ]
    
    return StatsResponse(
        total_embeddings=app_state.get('total_embeddings', 0),
        tables_count=len(tables),
        tables=tables,
        cache_stats=cache_stats,
        model_info={
            'name': app_state['rag_engine'].model_name if app_state.get('rag_engine') else 'unknown',
            'embedding_dim': 384,
            'type': 'sentence-transformer'
        }
    )

@app.post("/track-click", response_model=ClickTrackingResponse)
@limiter.limit("100/minute")
async def track_click(request: Request, click_data: ClickTrackingRequest):
    """Track user clicks to improve search ranking over time"""
    try:
        import psycopg2
        from psycopg2.extras import RealDictCursor
        
        # Get user agent for analytics
        user_agent = request.headers.get("user-agent", "")
        
        # Connect to database
        conn = psycopg2.connect(
            host=os.getenv('DB_HOST', 'localhost'),
            port=int(os.getenv('DB_PORT', 5432)),
            database=os.getenv('DB_NAME', 'rag_db'),
            user=os.getenv('DB_USER'),
            password=os.getenv('DB_PASSWORD')
        )
        
        with conn.cursor() as cur:
            # Insert click tracking data
            cur.execute("""
                INSERT INTO user_clicks (
                    query_text, clicked_document_id, table_name, 
                    source_url, source_title, search_type, 
                    search_rank, session_id, user_agent
                ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
                RETURNING id
            """, (
                click_data.query_text,
                click_data.clicked_document_id,
                click_data.table_name,
                click_data.source_url,
                click_data.source_title,
                click_data.search_type,
                click_data.search_rank,
                click_data.session_id,
                user_agent
            ))
            
            click_id = cur.fetchone()[0]
            conn.commit()
        
        conn.close()
        
        logger.info(f"Tracked click: query='{click_data.query_text}' doc_id={click_data.clicked_document_id} rank={click_data.search_rank}")
        
        return ClickTrackingResponse(
            success=True,
            message="Click tracked successfully",
            click_id=click_id
        )
        
    except Exception as e:
        logger.error(f"Error tracking click: {e}")
        raise HTTPException(status_code=500, detail=f"Failed to track click: {str(e)}")

@app.get("/")
async def root():
    """Root endpoint - redirects to docs"""
    return {
        "message": "RAG System API",
        "documentation": "/docs",
        "health": "/health",
        "stats": "/stats"
    }

# Error handlers
@app.exception_handler(404)
async def not_found(request: Request, exc):
    return JSONResponse(
        status_code=404,
        content={"error": "Endpoint not found", "path": request.url.path}
    )

@app.exception_handler(500)
async def internal_error(request: Request, exc):
    logger.error(f"Internal error: {exc}")
    return JSONResponse(
        status_code=500,
        content={"error": "Internal server error"}
    )

def main():
    """Run the server"""
    port = int(os.getenv('API_PORT', 8000))
    host = os.getenv('API_HOST', '0.0.0.0')
    
    logger.info(f"Starting server on {host}:{port}")
    logger.info(f"Documentation available at http://localhost:{port}/docs")
    
    uvicorn.run(
        "api_server:app",
        host=host,
        port=port,
        reload=os.getenv('API_RELOAD', 'false').lower() == 'true',
        log_level="info"
    )

if __name__ == "__main__":
    main()