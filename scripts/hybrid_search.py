#!/usr/bin/env python3
"""
Hybrid Search for RAG System
Combines semantic search (embeddings) with full-text search (PostgreSQL ts_vector)
Uses Reciprocal Rank Fusion (RRF) to merge and rerank results
"""

import os
import sys
import psycopg2
import psycopg2.extras
from pgvector.psycopg2 import register_vector
from dotenv import load_dotenv
import numpy as np
from sentence_transformers import SentenceTransformer
from typing import List, Dict, Tuple, Optional
import logging
from datetime import datetime
import argparse
import json
from dataclasses import dataclass

# Load environment variables
load_dotenv()

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

@dataclass
class SearchResult:
    """Unified search result structure"""
    id: int
    table_name: str
    row_id: int
    content: str
    score: float
    search_type: str  # 'semantic', 'fulltext', or 'hybrid'
    metadata: Dict = None
    source_title: str = None
    source_url: str = None

class HybridSearchEngine:
    def __init__(self):
        """Initialize hybrid search engine"""
        self.db_config = {
            'host': os.getenv('DB_HOST', 'localhost'),
            'port': os.getenv('DB_PORT', '5432'),
            'database': os.getenv('DB_NAME', 'rag_db'),
            'user': os.getenv('DB_USER', 'raguser'),
            'password': os.getenv('DB_PASSWORD')
        }
        
        # Initialize sentence transformer model
        logger.info("Loading sentence transformer model...")
        self.model = SentenceTransformer('all-MiniLM-L6-v2')
        logger.info("Model loaded successfully")
        
        # Table configurations for dynamic source URL generation
        self.table_configs = {
            'youtube_videos': ('video_title', 'video_url'),
            'youtube_channels': ('channel_name', 'channel_url'), 
            'learning_websites': ('site_name', 'site_url'),
            'learning_platforms': ('platform_name', 'platform_url'),
            'top_ai_tools': ('tool_name', 'website_url'),
            'ai_browser_extensions': ('extension_name', 'extension_url'),
            'cert_courses_clean': ('course_title', 'course_url'),
            'scraped_content': (None, None)  # URL embedded in content
        }
    
    def semantic_search(self, query: str, top_k: int = 20, min_similarity: float = 0.0, 
                       tables: Optional[List[str]] = None) -> List[SearchResult]:
        """Perform semantic search using embeddings"""
        
        # Generate query embedding
        query_embedding = self.model.encode([query], normalize_embeddings=True)[0]
        
        conn = psycopg2.connect(**self.db_config)
        register_vector(conn)
        cur = conn.cursor(cursor_factory=psycopg2.extras.DictCursor)
        
        try:
            # Build query with optional table filtering
            table_filter = ""
            
            if tables:
                placeholders = ','.join(['%s'] * len(tables))
                table_filter = f"AND de.table_name IN ({placeholders})"
            
            query_sql = f"""
                SELECT 
                    de.id,
                    de.table_name,
                    de.row_id,
                    de.content_text,
                    1 - (de.embedding <=> %s) as similarity,
                    de.metadata,
                    de.created_at
                FROM document_embeddings de
                WHERE 1 - (de.embedding <=> %s) >= %s
                {table_filter}
                ORDER BY de.embedding <=> %s
                LIMIT %s
            """
            
            # Set parameters correctly
            if tables:
                params = [query_embedding, query_embedding, min_similarity] + tables + [query_embedding, top_k]
            else:
                params = [query_embedding, query_embedding, min_similarity, query_embedding, top_k]
            
            cur.execute(query_sql, params)
            rows = cur.fetchall()
            
            results = []
            for row in rows:
                # Extract source info based on table type
                source_title, source_url = self._extract_source_info(
                    row['table_name'], row['row_id'], row['content_text']
                )
                
                result = SearchResult(
                    id=row['id'],
                    table_name=row['table_name'],
                    row_id=row['row_id'],
                    content=row['content_text'],
                    score=float(row['similarity']),
                    search_type='semantic',
                    metadata=row['metadata'],
                    source_title=source_title,
                    source_url=source_url
                )
                results.append(result)
            
            return results
            
        finally:
            cur.close()
            conn.close()
    
    def fulltext_search(self, query: str, top_k: int = 20, 
                       tables: Optional[List[str]] = None) -> List[SearchResult]:
        """Perform full-text search using PostgreSQL ts_vector"""
        
        conn = psycopg2.connect(**self.db_config)
        cur = conn.cursor(cursor_factory=psycopg2.extras.DictCursor)
        
        try:
            # Prepare search query for PostgreSQL
            # Handle special characters and create OR query from terms
            search_terms = query.replace("'", "''").split()
            ts_query = ' | '.join(search_terms)  # OR search
            
            # Build query with optional table filtering
            table_filter = ""
            params = [ts_query]
            
            if tables:
                placeholders = ','.join(['%s'] * len(tables))
                table_filter = f"AND de.table_name IN ({placeholders})"
                params.extend(tables)
            
            params.append(top_k)
            
            query_sql = f"""
                SELECT 
                    de.id,
                    de.table_name,
                    de.row_id,
                    de.content_text,
                    ts_rank(de.search_vector, to_tsquery('english', %s)) as rank,
                    de.metadata,
                    de.created_at
                FROM document_embeddings de
                WHERE de.search_vector @@ to_tsquery('english', %s)
                {table_filter}
                ORDER BY ts_rank(de.search_vector, to_tsquery('english', %s)) DESC
                LIMIT %s
            """
            
            # Adjust params for the query
            if tables:
                params = [ts_query, ts_query] + tables + [ts_query, top_k]
            else:
                params = [ts_query, ts_query, ts_query, top_k]
            
            cur.execute(query_sql, params)
            rows = cur.fetchall()
            
            results = []
            for row in rows:
                # Extract source info
                source_title, source_url = self._extract_source_info(
                    row['table_name'], row['row_id'], row['content_text']
                )
                
                result = SearchResult(
                    id=row['id'],
                    table_name=row['table_name'],
                    row_id=row['row_id'],
                    content=row['content_text'],
                    score=float(row['rank']),
                    search_type='fulltext',
                    metadata=row['metadata'],
                    source_title=source_title,
                    source_url=source_url
                )
                results.append(result)
            
            return results
            
        except Exception as e:
            logger.warning(f"Full-text search failed: {e}")
            return []
            
        finally:
            cur.close()
            conn.close()
    
    def _extract_source_info(self, table_name: str, row_id: int, content: str) -> Tuple[str, str]:
        """Extract source title and URL based on table type"""
        
        if table_name not in self.table_configs:
            return None, None
        
        title_col, url_col = self.table_configs[table_name]
        
        # Special handling for scraped content
        if table_name == 'scraped_content':
            # Extract URL from content prefix
            if content.startswith('[URL: '):
                url_end = content.find('] ')
                if url_end > 0:
                    url = content[6:url_end]
                    # Extract title from content
                    title_start = content.find('Title: ')
                    if title_start > 0:
                        title_end = content.find('\n', title_start)
                        if title_end > 0:
                            title = content[title_start + 7:title_end]
                            return title, url
                    return None, url
            return None, None
        
        # Query original table for source info
        if title_col and url_col:
            conn = psycopg2.connect(**self.db_config)
            cur = conn.cursor()
            try:
                cur.execute(f"SELECT {title_col}, {url_col} FROM {table_name} WHERE row_id = %s", (row_id,))
                result = cur.fetchone()
                if result:
                    return result[0], result[1]
            except:
                pass
            finally:
                cur.close()
                conn.close()
        
        return None, None
    
    def reciprocal_rank_fusion(self, semantic_results: List[SearchResult], 
                              fulltext_results: List[SearchResult], 
                              k: int = 60) -> List[SearchResult]:
        """
        Combine results using Reciprocal Rank Fusion (RRF)
        RRF score = 1/(k + rank) for each result list
        """
        
        # Create score maps by document ID
        semantic_scores = {}
        fulltext_scores = {}
        all_results = {}
        
        # Process semantic results
        for rank, result in enumerate(semantic_results, 1):
            doc_id = result.id
            semantic_scores[doc_id] = 1.0 / (k + rank)
            all_results[doc_id] = result
        
        # Process fulltext results
        for rank, result in enumerate(fulltext_results, 1):
            doc_id = result.id
            fulltext_scores[doc_id] = 1.0 / (k + rank)
            if doc_id not in all_results:
                all_results[doc_id] = result
        
        # Calculate hybrid scores
        hybrid_results = []
        for doc_id, result in all_results.items():
            semantic_score = semantic_scores.get(doc_id, 0)
            fulltext_score = fulltext_scores.get(doc_id, 0)
            hybrid_score = semantic_score + fulltext_score
            
            # Create new result with hybrid score
            hybrid_result = SearchResult(
                id=result.id,
                table_name=result.table_name,
                row_id=result.row_id,
                content=result.content,
                score=hybrid_score,
                search_type='hybrid',
                metadata=result.metadata,
                source_title=result.source_title,
                source_url=result.source_url
            )
            hybrid_results.append(hybrid_result)
        
        # Sort by hybrid score (descending)
        hybrid_results.sort(key=lambda x: x.score, reverse=True)
        
        return hybrid_results
    
    def apply_click_boost(self, results: List[SearchResult], query: str, boost_factor: float = 0.3) -> List[SearchResult]:
        """
        Boost search results based on historical click data
        
        Args:
            results: List of search results to boost
            query: Original search query
            boost_factor: How much to boost clicked results (0.0-1.0)
        """
        if not results or boost_factor <= 0:
            return results
            
        try:
            conn = psycopg2.connect(**self.db_config)
            cur = conn.cursor()
            
            # Get click data for similar queries (fuzzy matching)
            cur.execute("""
                SELECT 
                    clicked_document_id,
                    table_name,
                    COUNT(*) as click_count,
                    AVG(search_rank) as avg_rank,
                    MAX(clicked_at) as last_clicked
                FROM user_clicks 
                WHERE 
                    query_text ILIKE %s 
                    OR query_text = %s
                GROUP BY clicked_document_id, table_name
                HAVING COUNT(*) >= 1
                ORDER BY click_count DESC, last_clicked DESC
            """, (f"%{query}%", query))
            
            click_data = {}
            for row in cur.fetchall():
                doc_id, table_name, click_count, avg_rank, last_clicked = row
                key = (doc_id, table_name)
                
                # Calculate boost score based on clicks, rank, and recency
                days_ago = (datetime.now() - last_clicked.replace(tzinfo=None)).days if last_clicked else 999
                recency_factor = max(0.1, 1.0 - (days_ago / 30.0))  # Decay over 30 days
                rank_factor = max(0.5, 1.0 - (float(avg_rank) - 1) * 0.1)  # Penalize lower ranks
                
                boost_score = (float(click_count) * rank_factor * recency_factor * boost_factor)
                click_data[key] = boost_score
            
            conn.close()
            
            # Apply boosts to matching results
            boosted_results = []
            for result in results:
                key = (result.row_id, result.table_name)
                if key in click_data:
                    # Boost the score
                    original_score = result.score
                    boost_amount = click_data[key]
                    result.score += boost_amount
                    
                    logger.debug(f"Boosted result {result.row_id}: {original_score:.4f} -> {result.score:.4f} (+{boost_amount:.4f})")
                
                boosted_results.append(result)
            
            # Re-sort by boosted scores
            boosted_results.sort(key=lambda x: x.score, reverse=True)
            
            if click_data:
                logger.info(f"Applied click boost to {len(click_data)} results for query: '{query}'")
            
            return boosted_results
            
        except Exception as e:
            logger.warning(f"Click boost failed: {e}")
            return results
    
    def search(self, query: str, top_k: int = 10, search_type: str = 'hybrid',
               tables: Optional[List[str]] = None, min_similarity: float = 0.0,
               semantic_weight: float = 1.0, fulltext_weight: float = 1.0) -> Dict:
        """
        Main search function with multiple modes
        
        Args:
            query: Search query
            top_k: Number of results to return
            search_type: 'semantic', 'fulltext', or 'hybrid'
            tables: List of table names to search in
            min_similarity: Minimum similarity for semantic search
            semantic_weight: Weight for semantic results in hybrid mode
            fulltext_weight: Weight for fulltext results in hybrid mode
        """
        
        start_time = datetime.now()
        
        if search_type == 'semantic':
            results = self.semantic_search(query, top_k * 2, min_similarity, tables)
            results = results[:top_k]
            
        elif search_type == 'fulltext':
            results = self.fulltext_search(query, top_k * 2, tables)
            results = results[:top_k]
            
        elif search_type == 'hybrid':
            # Get more results from each method for better fusion
            semantic_results = self.semantic_search(query, top_k * 2, min_similarity, tables)
            fulltext_results = self.fulltext_search(query, top_k * 2, tables)
            
            # Apply weights if specified
            if semantic_weight != 1.0:
                for result in semantic_results:
                    result.score *= semantic_weight
            
            if fulltext_weight != 1.0:
                for result in fulltext_results:
                    result.score *= fulltext_weight
            
            # Fuse results
            results = self.reciprocal_rank_fusion(semantic_results, fulltext_results)
            results = results[:top_k]
            
        else:
            raise ValueError(f"Invalid search_type: {search_type}")
        
        # Apply click boost to improve results based on user behavior
        results = self.apply_click_boost(results, query)
        
        # Calculate processing time
        processing_time = (datetime.now() - start_time).total_seconds() * 1000
        
        # Format results
        formatted_results = []
        for result in results:
            formatted_result = {
                'id': result.id,
                'table_name': result.table_name,
                'row_id': result.row_id,
                'content': result.content,
                'score': round(result.score, 4),
                'search_type': result.search_type,
                'metadata': result.metadata,
                'source_title': result.source_title,
                'source_url': result.source_url
            }
            formatted_results.append(formatted_result)
        
        return {
            'query': query,
            'search_type': search_type,
            'timestamp': datetime.now().isoformat(),
            'processing_time_ms': round(processing_time, 2),
            'total_results': len(formatted_results),
            'results': formatted_results
        }

def main():
    parser = argparse.ArgumentParser(description='Hybrid Search for RAG System')
    parser.add_argument('query', help='Search query')
    parser.add_argument('--top-k', type=int, default=10, help='Number of results to return')
    parser.add_argument('--search-type', choices=['semantic', 'fulltext', 'hybrid'], 
                       default='hybrid', help='Type of search to perform')
    parser.add_argument('--tables', nargs='+', help='Tables to search in')
    parser.add_argument('--min-similarity', type=float, default=0.0, 
                       help='Minimum similarity for semantic search')
    parser.add_argument('--semantic-weight', type=float, default=1.0,
                       help='Weight for semantic results in hybrid mode')
    parser.add_argument('--fulltext-weight', type=float, default=1.0,
                       help='Weight for fulltext results in hybrid mode')
    parser.add_argument('--format', choices=['json', 'text'], default='json',
                       help='Output format')
    parser.add_argument('--verbose', action='store_true', help='Verbose output')
    
    args = parser.parse_args()
    
    # Initialize search engine
    search_engine = HybridSearchEngine()
    
    # Perform search
    results = search_engine.search(
        query=args.query,
        top_k=args.top_k,
        search_type=args.search_type,
        tables=args.tables,
        min_similarity=args.min_similarity,
        semantic_weight=args.semantic_weight,
        fulltext_weight=args.fulltext_weight
    )
    
    # Output results
    if args.format == 'json':
        print(json.dumps(results, indent=2))
    else:
        print(f"\n🔍 Hybrid Search Results ({results['search_type']})")
        print(f"Query: {results['query']}")
        print(f"Processing time: {results['processing_time_ms']}ms")
        print(f"Results: {results['total_results']}\n")
        
        for i, result in enumerate(results['results'], 1):
            print(f"{i}. [{result['table_name']}] Score: {result['score']}")
            if result['source_title']:
                print(f"   Title: {result['source_title']}")
            print(f"   Content: {result['content'][:150]}...")
            if result['source_url']:
                print(f"   URL: {result['source_url']}")
            print(f"   Search type: {result['search_type']}")
            print()

if __name__ == "__main__":
    main()