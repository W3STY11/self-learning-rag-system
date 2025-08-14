-- Update urls_to_scrape table schema for web scraping
-- Run this with: psql -U raguser -d rag_db -f scripts/update_urls_schema.sql

-- Add new columns for scraping
ALTER TABLE urls_to_scrape 
ADD COLUMN IF NOT EXISTS content_text TEXT,
ADD COLUMN IF NOT EXISTS content_length INTEGER,
ADD COLUMN IF NOT EXISTS content_hash VARCHAR(32),
ADD COLUMN IF NOT EXISTS scrape_status VARCHAR(50) DEFAULT 'pending',
ADD COLUMN IF NOT EXISTS scrape_attempts INTEGER DEFAULT 0,
ADD COLUMN IF NOT EXISTS error_message TEXT,
ADD COLUMN IF NOT EXISTS scraped_at TIMESTAMP;

-- Update existing rows to have pending status
UPDATE urls_to_scrape 
SET scrape_status = 'pending' 
WHERE scrape_status IS NULL;

-- Create index for efficient querying
CREATE INDEX IF NOT EXISTS idx_urls_scrape_status 
ON urls_to_scrape(scrape_status);

CREATE INDEX IF NOT EXISTS idx_urls_scraped_at 
ON urls_to_scrape(scraped_at);

-- Show statistics
SELECT 
    scrape_status,
    COUNT(*) as count
FROM urls_to_scrape
GROUP BY scrape_status
ORDER BY count DESC;