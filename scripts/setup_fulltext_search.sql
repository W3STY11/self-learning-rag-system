-- Setup full-text search for hybrid RAG
-- Run with: psql -U raguser -d rag_db -f scripts/setup_fulltext_search.sql

-- Add search vector column
ALTER TABLE document_embeddings ADD COLUMN IF NOT EXISTS search_vector tsvector;

-- Create GIN index for fast full-text search
CREATE INDEX IF NOT EXISTS idx_document_embeddings_search_vector 
ON document_embeddings USING gin(search_vector);

-- Update search vector with existing content
UPDATE document_embeddings 
SET search_vector = to_tsvector('english', content_text)
WHERE search_vector IS NULL;

-- Create trigger function to auto-update search vector
CREATE OR REPLACE FUNCTION update_search_vector()
RETURNS TRIGGER AS $$
BEGIN
    NEW.search_vector = to_tsvector('english', NEW.content_text);
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

-- Create trigger
DROP TRIGGER IF EXISTS trigger_update_search_vector ON document_embeddings;
CREATE TRIGGER trigger_update_search_vector
    BEFORE INSERT OR UPDATE OF content_text
    ON document_embeddings
    FOR EACH ROW
    EXECUTE FUNCTION update_search_vector();

-- Test the full-text search
SELECT 
    table_name,
    LEFT(content_text, 100) as preview,
    ts_rank(search_vector, to_tsquery('english', 'GPT | OpenAI')) as rank
FROM document_embeddings
WHERE search_vector @@ to_tsquery('english', 'GPT | OpenAI')
ORDER BY rank DESC
LIMIT 5;