#!/usr/bin/env python3
"""
Setup click tracking table for learning user preferences
"""

import os
import psycopg2
from psycopg2.extras import RealDictCursor
from dotenv import load_dotenv

load_dotenv()

def setup_click_tracking():
    """Create click tracking table and views"""
    
    # Database connection
    conn = psycopg2.connect(
        host=os.getenv('DB_HOST', 'localhost'),
        port=int(os.getenv('DB_PORT', 5432)),
        database=os.getenv('DB_NAME', 'rag_db'),
        user=os.getenv('DB_USER'),
        password=os.getenv('DB_PASSWORD')
    )
    
    try:
        with conn.cursor() as cur:
            # Create click tracking table
            cur.execute("""
                CREATE TABLE IF NOT EXISTS user_clicks (
                    id SERIAL PRIMARY KEY,
                    query_text TEXT NOT NULL,
                    clicked_document_id INTEGER NOT NULL,
                    table_name VARCHAR(255) NOT NULL,
                    source_url TEXT,
                    source_title TEXT,
                    search_type VARCHAR(50) DEFAULT 'hybrid',
                    clicked_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    session_id VARCHAR(255),
                    user_agent TEXT,
                    search_rank INTEGER -- Position in results when clicked
                );
            """)
            
            # Create indexes for fast queries
            cur.execute("CREATE INDEX IF NOT EXISTS idx_user_clicks_query ON user_clicks(query_text);")
            cur.execute("CREATE INDEX IF NOT EXISTS idx_user_clicks_document ON user_clicks(clicked_document_id, table_name);")
            cur.execute("CREATE INDEX IF NOT EXISTS idx_user_clicks_timestamp ON user_clicks(clicked_at);")
            cur.execute("CREATE INDEX IF NOT EXISTS idx_user_clicks_query_doc ON user_clicks(query_text, clicked_document_id, table_name);")
            
            # Create view for popular results by query
            cur.execute("""
                CREATE OR REPLACE VIEW popular_results AS
                SELECT 
                    query_text,
                    clicked_document_id,
                    table_name,
                    source_title,
                    COUNT(*) as click_count,
                    AVG(search_rank) as avg_rank,
                    MAX(clicked_at) as last_clicked
                FROM user_clicks 
                GROUP BY query_text, clicked_document_id, table_name, source_title
                ORDER BY click_count DESC;
            """)
            
            # Create view for query analytics
            cur.execute("""
                CREATE OR REPLACE VIEW query_analytics AS
                SELECT 
                    query_text,
                    COUNT(DISTINCT clicked_document_id) as unique_results_clicked,
                    COUNT(*) as total_clicks,
                    AVG(search_rank) as avg_clicked_rank,
                    MIN(clicked_at) as first_search,
                    MAX(clicked_at) as last_search
                FROM user_clicks
                GROUP BY query_text
                ORDER BY total_clicks DESC;
            """)
            
            # Add comments
            cur.execute("COMMENT ON TABLE user_clicks IS 'Tracks user clicks on search results to improve ranking over time';")
            cur.execute("COMMENT ON VIEW popular_results IS 'Shows most clicked results for each query';")
            cur.execute("COMMENT ON VIEW query_analytics IS 'Analytics on search query patterns and click behavior';")
            
            conn.commit()
            print("✓ Click tracking schema created successfully")
            
            # Test the setup
            cur.execute("SELECT COUNT(*) FROM user_clicks;")
            count = cur.fetchone()[0]
            print(f"✓ Click tracking table is ready ({count} existing clicks)")
            
    except Exception as e:
        print(f"❌ Error setting up click tracking: {e}")
        conn.rollback()
    finally:
        conn.close()

if __name__ == "__main__":
    setup_click_tracking()