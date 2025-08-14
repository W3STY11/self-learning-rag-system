-- Click tracking table for learning user preferences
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

-- Indexes for fast queries
CREATE INDEX IF NOT EXISTS idx_user_clicks_query ON user_clicks(query_text);
CREATE INDEX IF NOT EXISTS idx_user_clicks_document ON user_clicks(clicked_document_id, table_name);
CREATE INDEX IF NOT EXISTS idx_user_clicks_timestamp ON user_clicks(clicked_at);
CREATE INDEX IF NOT EXISTS idx_user_clicks_query_doc ON user_clicks(query_text, clicked_document_id, table_name);

-- View for popular results by query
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

-- View for query insights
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

COMMENT ON TABLE user_clicks IS 'Tracks user clicks on search results to improve ranking over time';
COMMENT ON VIEW popular_results IS 'Shows most clicked results for each query';
COMMENT ON VIEW query_analytics IS 'Analytics on search query patterns and click behavior';