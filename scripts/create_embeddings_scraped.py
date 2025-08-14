#!/usr/bin/env python3
"""
Generate embeddings for scraped content
Extends the existing embedding system to include web-scraped data
"""

import os
import sys
import psycopg2
import psycopg2.extras
from pgvector.psycopg2 import register_vector
from dotenv import load_dotenv
import numpy as np
from sentence_transformers import SentenceTransformer
from typing import List, Dict, Tuple
import logging
from datetime import datetime
import hashlib

# Load environment variables
load_dotenv()

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

class ScrapedEmbeddingGenerator:
    def __init__(self):
        """Initialize the embedding generator"""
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
        
        # Statistics
        self.stats = {
            'total': 0,
            'success': 0,
            'failed': 0,
            'skipped': 0
        }
    
    def get_scraped_content(self, limit: int = None) -> List[Dict]:
        """Get scraped content that needs embeddings"""
        conn = psycopg2.connect(**self.db_config)
        cur = conn.cursor(cursor_factory=psycopg2.extras.DictCursor)
        
        query = """
            SELECT 
                u.url,
                u.content_text,
                u.content_hash
            FROM urls_to_scrape u
            WHERE u.scrape_status = 'success'
            AND u.content_text IS NOT NULL
            AND NOT EXISTS (
                SELECT 1 FROM document_embeddings de 
                WHERE de.table_name = 'scraped_content'
                AND de.content_text LIKE '%' || LEFT(u.url, 50) || '%'
            )
        """
        
        if limit:
            query += f" LIMIT {limit}"
        
        cur.execute(query)
        results = [dict(row) for row in cur.fetchall()]
        
        cur.close()
        conn.close()
        
        return results
    
    def chunk_text(self, text: str, chunk_size: int = 512, overlap: int = 50) -> List[str]:
        """Split text into overlapping chunks for better embedding quality"""
        words = text.split()
        chunks = []
        
        for i in range(0, len(words), chunk_size - overlap):
            chunk = ' '.join(words[i:i + chunk_size])
            if chunk:
                chunks.append(chunk)
        
        return chunks if chunks else [text]
    
    def generate_embeddings(self, texts: List[str]) -> np.ndarray:
        """Generate embeddings for a batch of texts"""
        embeddings = self.model.encode(
            texts,
            normalize_embeddings=True,
            show_progress_bar=False,
            batch_size=32
        )
        return embeddings
    
    def store_embeddings(self, embeddings_data: List[Dict]):
        """Store embeddings in the database"""
        conn = psycopg2.connect(**self.db_config)
        register_vector(conn)
        cur = conn.cursor()
        
        try:
            for data in embeddings_data:
                # Add URL reference to content for tracking
                content_with_url = f"[URL: {data['source_id']}] {data['content']}"
                
                # Generate content hash
                content_hash = hashlib.md5(content_with_url.encode()).hexdigest()
                
                cur.execute("""
                    INSERT INTO document_embeddings 
                    (table_name, row_id, content_text, content_hash, embedding, created_at)
                    VALUES (%s, %s, %s, %s, %s, %s)
                    ON CONFLICT (table_name, row_id) DO UPDATE
                    SET embedding = EXCLUDED.embedding,
                        content_text = EXCLUDED.content_text,
                        content_hash = EXCLUDED.content_hash,
                        created_at = EXCLUDED.created_at
                """, (
                    data['table_name'],
                    data['row_id'],
                    content_with_url,
                    content_hash,
                    data['embedding'],
                    datetime.now()
                ))
            
            conn.commit()
            logger.info(f"Stored {len(embeddings_data)} embeddings")
            
        except Exception as e:
            logger.error(f"Failed to store embeddings: {e}")
            conn.rollback()
            raise
        finally:
            cur.close()
            conn.close()
    
    def process_scraped_content(self, batch_size: int = 100):
        """Process all scraped content and generate embeddings"""
        logger.info("Starting scraped content embedding generation...")
        
        while True:
            # Get batch of content to process
            content_batch = self.get_scraped_content(limit=batch_size)
            
            if not content_batch:
                logger.info("No more scraped content to process")
                break
            
            logger.info(f"Processing batch of {len(content_batch)} URLs...")
            
            embeddings_to_store = []
            
            for item in content_batch:
                self.stats['total'] += 1
                
                try:
                    # Check if content is too long and needs chunking
                    content = item['content_text']
                    
                    if len(content) > 2000:
                        # Chunk large content
                        chunks = self.chunk_text(content)
                        logger.info(f"Chunking {item['url']} into {len(chunks)} parts")
                        
                        for i, chunk in enumerate(chunks):
                            # Generate embedding for chunk
                            embedding = self.generate_embeddings([chunk])[0]
                            
                            # Create unique row_id for each chunk (use hash as integer, limit to 7 digits)
                            url_hash = int(hashlib.md5(item['url'].encode()).hexdigest()[:7], 16) % 10000000
                            chunk_id = url_hash * 100 + i  # Add chunk index to make unique
                            
                            embeddings_to_store.append({
                                'table_name': 'scraped_content',
                                'row_id': chunk_id,
                                'content': chunk[:1000],  # Store first 1000 chars
                                'embedding': embedding,
                                'source_id': item['url']
                            })
                    else:
                        # Process as single embedding
                        embedding = self.generate_embeddings([content])[0]
                        
                        embeddings_to_store.append({
                            'table_name': 'scraped_content',
                            'row_id': int(hashlib.md5(item['url'].encode()).hexdigest()[:7], 16) % 10000000,
                            'content': content[:1000],  # Store first 1000 chars
                            'embedding': embedding,
                            'source_id': item['url']
                        })
                    
                    self.stats['success'] += 1
                    logger.info(f"✅ Generated embedding for {item['url']}")
                    
                except Exception as e:
                    logger.error(f"❌ Failed to generate embedding for {item['url']}: {e}")
                    self.stats['failed'] += 1
            
            # Store batch of embeddings
            if embeddings_to_store:
                self.store_embeddings(embeddings_to_store)
        
        # Print final statistics
        logger.info("\n" + "="*50)
        logger.info("EMBEDDING GENERATION STATISTICS")
        logger.info("="*50)
        logger.info(f"Total processed: {self.stats['total']}")
        logger.info(f"Successful: {self.stats['success']}")
        logger.info(f"Failed: {self.stats['failed']}")
        logger.info(f"Success rate: {self.stats['success']/max(1, self.stats['total'])*100:.1f}%")
    
    def verify_embeddings(self):
        """Verify embeddings were created correctly"""
        conn = psycopg2.connect(**self.db_config)
        cur = conn.cursor()
        
        # Check total scraped embeddings
        cur.execute("""
            SELECT 
                COUNT(*) as total,
                COUNT(DISTINCT LEFT(content_text, 100)) as unique_content
            FROM document_embeddings
            WHERE table_name = 'scraped_content'
        """)
        
        result = cur.fetchone()
        logger.info(f"\nVerification Results:")
        logger.info(f"Total scraped embeddings: {result[0]}")
        logger.info(f"Unique content pieces: {result[1]}")
        
        # Sample search test
        cur.execute("""
            SELECT content_text
            FROM document_embeddings
            WHERE table_name = 'scraped_content'
            LIMIT 5
        """)
        
        logger.info("\nSample embedded content:")
        for row in cur.fetchall():
            logger.info(f"- {row[0][:100]}...")
        
        cur.close()
        conn.close()

def main():
    import argparse
    
    parser = argparse.ArgumentParser(description='Generate embeddings for scraped content')
    parser.add_argument('--batch-size', type=int, default=100, help='Batch size for processing')
    parser.add_argument('--verify', action='store_true', help='Verify embeddings after generation')
    
    args = parser.parse_args()
    
    generator = ScrapedEmbeddingGenerator()
    
    # Process scraped content
    generator.process_scraped_content(batch_size=args.batch_size)
    
    # Verify if requested
    if args.verify:
        generator.verify_embeddings()

if __name__ == "__main__":
    main()