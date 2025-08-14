#!/usr/bin/env python3
"""
RAG Query Interface - Secure Semantic Search using Vector Embeddings
"""

import os
import json
import argparse
import logging
from typing import List, Dict, Optional
import psycopg2
from psycopg2 import pool
from psycopg2.extras import RealDictCursor
from pgvector.psycopg2 import register_vector
from sentence_transformers import SentenceTransformer
import sys
from datetime import datetime
from dotenv import load_dotenv
from pathlib import Path

# Load environment variables
load_dotenv()

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

class RAGQueryEngine:
    # Whitelist of allowed tables to prevent SQL injection
    ALLOWED_TABLES = {
        'youtube_videos': {
            'url_column': 'video_url',
            'title_column': 'video_title'
        },
        'youtube_channels': {
            'url_column': 'channel_url', 
            'title_column': 'channel'
        },
        'cert_courses_clean': {
            'url_column': 'direct_link',
            'title_column': 'course_name'
        },
        'learning_platforms': {
            'url_column': 'website',
            'title_column': 'platform'
        },
        'learning_websites': {
            'url_column': None,  # No URL column
            'title_column': 'website_name'
        },
        'top_ai_tools': {
            'url_column': 'website_url',  # Fixed column name
            'title_column': 'tool_name'
        },
        'ai_browser_extensions': {
            'url_column': 'url',
            'title_column': 'name'
        },
        'gpt_tool_comparison_matrix': {
            'url_column': None,
            'title_column': 'tool_name'
        },
        'gpt_features_details': {
            'url_column': 'direct_links_to_documentation',
            'title_column': 'feature_name'
        },
        'prompts_general': {
            'url_column': None,
            'title_column': 'prompt_title'
        },
        'prompts_writing': {
            'url_column': None,
            'title_column': 'prompt_title'
        },
        'prompts_treasury_finance': {
            'url_column': None,
            'title_column': 'prompt_title'
        },
        'prompts_hr_operations': {
            'url_column': None,
            'title_column': 'prompt_title'
        },
        'prompts_marketing_sales': {
            'url_column': None,
            'title_column': 'prompt_title'
        },
        'ai_glossary': {
            'url_column': None,
            'title_column': 'term'
        },
        'quick_start_guide': {
            'url_column': None,
            'title_column': 'resource_name'
        }
    }

    def __init__(self, model_name: Optional[str] = None):
        """Initialize the RAG query engine with security and performance optimizations"""
        self.model_name = model_name or os.getenv('EMBEDDING_MODEL', 'all-MiniLM-L6-v2')
        self.ivfflat_probes = int(os.getenv('IVFFLAT_PROBES', 10))
        
        # Initialize model (cached as class variable)
        if not hasattr(RAGQueryEngine, '_model') or RAGQueryEngine._model is None:
            logger.info(f"Loading embedding model: {self.model_name}")
            RAGQueryEngine._model = SentenceTransformer(self.model_name)
            logger.info("Model loaded successfully")
        
        self.model = RAGQueryEngine._model
        
        # Initialize connection pool
        self._init_connection_pool()
    
    def _init_connection_pool(self):
        """Initialize PostgreSQL connection pool"""
        try:
            self.connection_pool = pool.SimpleConnectionPool(
                minconn=int(os.getenv('CONNECTION_POOL_MIN', 2)),
                maxconn=int(os.getenv('CONNECTION_POOL_MAX', 10)),
                host=os.getenv('DB_HOST', 'localhost'),
                port=int(os.getenv('DB_PORT', 5432)),
                database=os.getenv('DB_NAME', 'rag_db'),
                user=os.getenv('DB_USER'),
                password=os.getenv('DB_PASSWORD')
            )
            logger.info("Database connection pool initialized")
        except Exception as e:
            logger.error(f"Failed to initialize connection pool: {e}")
            raise
    
    def _get_connection(self):
        """Get a connection from the pool and register pgvector"""
        conn = self.connection_pool.getconn()
        register_vector(conn)
        return conn
    
    def _release_connection(self, conn):
        """Return connection to the pool"""
        self.connection_pool.putconn(conn)
    
    def _validate_tables(self, table_filter: Optional[List[str]]) -> List[str]:
        """Validate and filter table names against whitelist"""
        if not table_filter:
            return list(self.ALLOWED_TABLES.keys())
        
        validated_tables = []
        for table in table_filter:
            if table in self.ALLOWED_TABLES:
                validated_tables.append(table)
            else:
                logger.warning(f"Ignoring invalid table name: {table}")
        
        return validated_tables
    
    def semantic_search(
        self, 
        query: str, 
        top_k: int = 5,
        min_similarity: float = 0.0,
        table_filter: Optional[List[str]] = None
    ) -> List[Dict]:
        """
        Perform secure semantic search on document embeddings
        
        Args:
            query: Search query text
            top_k: Number of results to return
            min_similarity: Minimum similarity threshold (0-1)
            table_filter: Optional list of table names to search within
            
        Returns:
            List of search results with metadata
        """
        # Validate inputs
        if not query or not query.strip():
            raise ValueError("Query cannot be empty")
        
        if top_k < 1 or top_k > 100:
            raise ValueError("top_k must be between 1 and 100")
        
        if min_similarity < 0 or min_similarity > 1:
            raise ValueError("min_similarity must be between 0 and 1")
        
        # Validate table filter
        validated_tables = self._validate_tables(table_filter)
        if not validated_tables:
            raise ValueError("No valid tables specified")
        
        # Generate normalized query embedding
        query_embedding = self.model.encode([query], normalize_embeddings=True)[0]
        
        conn = self._get_connection()
        results = []
        
        try:
            with conn.cursor(cursor_factory=RealDictCursor) as cur:
                # Set probes for better recall
                cur.execute(f"SET ivfflat.probes = {self.ivfflat_probes}")
                
                # Build the optimized query with CASE statements for conditional JOINs
                # This avoids the UNION complexity and ORDER BY bug
                query_sql = """
                    SELECT 
                        de.id,
                        de.table_name,
                        de.row_id,
                        de.content_text,
                        de.metadata,
                        de.created_at,
                        1 - (de.embedding <=> %s) as similarity,
                        CASE 
                            WHEN de.table_name = 'youtube_videos' THEN yv.video_url
                            WHEN de.table_name = 'youtube_channels' THEN yc.channel_url
                            WHEN de.table_name = 'cert_courses_clean' THEN cc.direct_link
                            WHEN de.table_name = 'learning_platforms' THEN lp.website
                            WHEN de.table_name = 'top_ai_tools' THEN ta.website_url
                            WHEN de.table_name = 'ai_browser_extensions' THEN be.url
                            WHEN de.table_name = 'gpt_features_details' THEN gf.direct_links_to_documentation
                            ELSE NULL
                        END as source_url,
                        CASE 
                            WHEN de.table_name = 'youtube_videos' THEN yv.video_title
                            WHEN de.table_name = 'youtube_channels' THEN yc.channel
                            WHEN de.table_name = 'cert_courses_clean' THEN cc.course_name
                            WHEN de.table_name = 'learning_platforms' THEN lp.platform
                            WHEN de.table_name = 'learning_websites' THEN lw.website_name
                            WHEN de.table_name = 'top_ai_tools' THEN ta.tool_name
                            WHEN de.table_name = 'ai_browser_extensions' THEN be.name
                            WHEN de.table_name = 'gpt_tool_comparison_matrix' THEN gtc.tool_name
                            WHEN de.table_name = 'gpt_features_details' THEN gf.feature_name
                            WHEN de.table_name = 'prompts_general' THEN pg.prompt_title
                            WHEN de.table_name = 'prompts_writing' THEN pw.prompt_title
                            WHEN de.table_name = 'prompts_treasury_finance' THEN ptf.prompt_title
                            WHEN de.table_name = 'prompts_hr_operations' THEN phr.prompt_title
                            WHEN de.table_name = 'prompts_marketing_sales' THEN pms.prompt_title
                            WHEN de.table_name = 'ai_glossary' THEN ag.term
                            WHEN de.table_name = 'quick_start_guide' THEN qsg.resource_name
                            ELSE NULL
                        END as source_title
                    FROM document_embeddings de
                    LEFT JOIN youtube_videos yv ON de.table_name = 'youtube_videos' AND de.row_id = yv.row_id
                    LEFT JOIN youtube_channels yc ON de.table_name = 'youtube_channels' AND de.row_id = yc.row_id
                    LEFT JOIN cert_courses_clean cc ON de.table_name = 'cert_courses_clean' AND de.row_id = cc.row_id
                    LEFT JOIN learning_platforms lp ON de.table_name = 'learning_platforms' AND de.row_id = lp.row_id
                    LEFT JOIN learning_websites lw ON de.table_name = 'learning_websites' AND de.row_id = lw.row_id
                    LEFT JOIN top_ai_tools ta ON de.table_name = 'top_ai_tools' AND de.row_id = ta.row_id
                    LEFT JOIN ai_browser_extensions be ON de.table_name = 'ai_browser_extensions' AND de.row_id = be.row_id
                    LEFT JOIN gpt_tool_comparison_matrix gtc ON de.table_name = 'gpt_tool_comparison_matrix' AND de.row_id = gtc.row_id
                    LEFT JOIN gpt_features_details gf ON de.table_name = 'gpt_features_details' AND de.row_id = gf.row_id
                    LEFT JOIN prompts_general pg ON de.table_name = 'prompts_general' AND de.row_id = pg.row_id
                    LEFT JOIN prompts_writing pw ON de.table_name = 'prompts_writing' AND de.row_id = pw.row_id
                    LEFT JOIN prompts_treasury_finance ptf ON de.table_name = 'prompts_treasury_finance' AND de.row_id = ptf.row_id
                    LEFT JOIN prompts_hr_operations phr ON de.table_name = 'prompts_hr_operations' AND de.row_id = phr.row_id
                    LEFT JOIN prompts_marketing_sales pms ON de.table_name = 'prompts_marketing_sales' AND de.row_id = pms.row_id
                    LEFT JOIN ai_glossary ag ON de.table_name = 'ai_glossary' AND de.row_id = ag.row_id
                    LEFT JOIN quick_start_guide qsg ON de.table_name = 'quick_start_guide' AND de.row_id = qsg.row_id
                    WHERE de.table_name = ANY(%s)
                    AND 1 - (de.embedding <=> %s) >= %s
                    ORDER BY de.embedding <=> %s
                    LIMIT %s
                """
                
                params = [
                    query_embedding,  # For similarity calculation
                    validated_tables,  # Array of allowed tables
                    query_embedding,   # For similarity filter
                    min_similarity,    # Minimum similarity threshold
                    query_embedding,   # For ORDER BY
                    top_k             # LIMIT
                ]
                
                logger.debug(f"Executing semantic search for {len(validated_tables)} tables")
                cur.execute(query_sql, params)
                
                rows = cur.fetchall()
                
                # Format results
                for row in rows:
                    result = {
                        'id': row['id'],
                        'table_name': row['table_name'],
                        'row_id': row['row_id'],
                        'content': row['content_text'],
                        'similarity': round(row['similarity'], 4),
                        'metadata': row['metadata'] if row['metadata'] else {},
                        'created_at': row['created_at'].isoformat() if row['created_at'] else None,
                        'source_title': row.get('source_title'),
                        'source_url': row.get('source_url')
                    }
                    results.append(result)
                
                logger.info(f"Found {len(results)} results for query: '{query[:50]}...'")
                    
        except Exception as e:
            logger.error(f"Error during semantic search: {e}")
            raise
        finally:
            self._release_connection(conn)
        
        return results
    
    def format_results_json(self, results: List[Dict], query: str) -> str:
        """Format search results as JSON"""
        output = {
            'query': query,
            'timestamp': datetime.now().isoformat(),
            'model': self.model_name,
            'total_results': len(results),
            'results': results
        }
        return json.dumps(output, indent=2, ensure_ascii=False)
    
    def format_results_text(self, results: List[Dict], query: str) -> str:
        """Format search results as readable text"""
        output = []
        output.append(f"Query: '{query}'")
        output.append(f"Results: {len(results)}\n")
        
        for i, result in enumerate(results, 1):
            output.append(f"{i}. [{result['table_name']}] (Similarity: {result['similarity']})")
            
            if result.get('source_title'):
                output.append(f"   Title: {result['source_title']}")
            
            # Truncate content for display
            content = result['content']
            if len(content) > 200:
                content = content[:200] + "..."
            output.append(f"   Content: {content}")
            
            if result.get('source_url'):
                output.append(f"   URL: {result['source_url']}")
            
            output.append("")
        
        return "\n".join(output)
    
    def close(self):
        """Clean up connection pool"""
        if hasattr(self, 'connection_pool'):
            self.connection_pool.closeall()

def main():
    """Main CLI interface"""
    parser = argparse.ArgumentParser(description='RAG Semantic Search Query Tool')
    parser.add_argument('query', type=str, help='Search query')
    parser.add_argument('--top-k', type=int, default=5, help='Number of results (default: 5)')
    parser.add_argument('--min-similarity', type=float, default=0.0, 
                       help='Minimum similarity threshold 0-1 (default: 0.0)')
    parser.add_argument('--tables', type=str, nargs='+', 
                       help='Filter by specific tables')
    parser.add_argument('--format', type=str, choices=['json', 'text'], 
                       default='json', help='Output format (default: json)')
    parser.add_argument('--verbose', '-v', action='store_true', 
                       help='Enable verbose logging')
    
    args = parser.parse_args()
    
    # Set logging level
    if args.verbose:
        logging.getLogger().setLevel(logging.DEBUG)
    
    # Validate environment variables
    required_env_vars = ['DB_USER', 'DB_PASSWORD']
    missing_vars = [var for var in required_env_vars if not os.getenv(var)]
    if missing_vars:
        print(f"Error: Missing required environment variables: {missing_vars}", file=sys.stderr)
        print("Please check your .env file", file=sys.stderr)
        sys.exit(1)
    
    # Initialize query engine
    engine = RAGQueryEngine()
    
    try:
        # Perform search
        results = engine.semantic_search(
            query=args.query,
            top_k=args.top_k,
            min_similarity=args.min_similarity,
            table_filter=args.tables
        )
        
        # Format and output results
        if args.format == 'json':
            print(engine.format_results_json(results, args.query))
        else:
            print(engine.format_results_text(results, args.query))
            
    except Exception as e:
        logger.error(f"Query failed: {e}")
        error_output = {
            'error': str(e),
            'query': args.query,
            'timestamp': datetime.now().isoformat()
        }
        print(json.dumps(error_output, indent=2), file=sys.stderr)
        sys.exit(1)
    finally:
        engine.close()

if __name__ == "__main__":
    main()