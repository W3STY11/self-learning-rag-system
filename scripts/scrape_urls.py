#!/usr/bin/env python3
"""
Web Scraping Pipeline for RAG System
Intelligently scrapes content from catalogued URLs with domain-specific handlers
"""

import os
import sys
import psycopg2
import psycopg2.extras
from dotenv import load_dotenv
import hashlib
import time
import re
import argparse
from typing import Dict, List, Optional, Tuple
from datetime import datetime
import requests
from bs4 import BeautifulSoup
from urllib.parse import urlparse
import logging
from concurrent.futures import ThreadPoolExecutor, as_completed
import json

# Third-party imports for enhanced scraping
try:
    from youtube_transcript_api import YouTubeTranscriptApi
    YOUTUBE_AVAILABLE = True
except ImportError:
    YOUTUBE_AVAILABLE = False
    print("Warning: youtube-transcript-api not installed. YouTube scraping limited.")

try:
    import PyPDF2
    from io import BytesIO
    PDF_AVAILABLE = True
except ImportError:
    PDF_AVAILABLE = False
    print("Warning: PyPDF2 not installed. PDF extraction disabled.")

try:
    from langdetect import detect
    LANGDETECT_AVAILABLE = True
except ImportError:
    LANGDETECT_AVAILABLE = False
    print("Warning: langdetect not installed. Language detection disabled.")

try:
    from urllib.robotparser import RobotFileParser
    ROBOTS_AVAILABLE = True
except ImportError:
    ROBOTS_AVAILABLE = False
    print("Warning: robotparser not available. robots.txt checking disabled.")

# Load environment variables
load_dotenv()

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler('logs/scraping.log'),
        logging.StreamHandler()
    ]
)
logger = logging.getLogger(__name__)

class IntelligentScraper:
    def __init__(self):
        """Initialize the intelligent scraper with database connection"""
        self.db_config = {
            'host': os.getenv('DB_HOST', 'localhost'),
            'port': os.getenv('DB_PORT', '5432'),
            'database': os.getenv('DB_NAME', 'rag_db'),
            'user': os.getenv('DB_USER', 'raguser'),
            'password': os.getenv('DB_PASSWORD')
        }
        
        # Headers for requests
        self.headers = {
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36'
        }
        
        # Domain-specific handlers
        self.domain_handlers = {
            'youtube.com': self.scrape_youtube,
            'youtu.be': self.scrape_youtube,
            'github.com': self.scrape_github,
            'arxiv.org': self.scrape_arxiv,
            'medium.com': self.scrape_medium,
            'towardsdatascience.com': self.scrape_medium,
            'linkedin.com': self.scrape_linkedin
        }
        
        # Cache for robots.txt checkers
        self.robots_cache = {}
        
        # Statistics
        self.stats = {
            'total': 0,
            'success': 0,
            'failed': 0,
            'skipped': 0,
            'non_english': 0
        }
    
    def check_robots_txt(self, url: str) -> bool:
        """Check if scraping is allowed by robots.txt"""
        if not ROBOTS_AVAILABLE:
            return True
            
        parsed = urlparse(url)
        robots_url = f"{parsed.scheme}://{parsed.netloc}/robots.txt"
        
        if robots_url not in self.robots_cache:
            try:
                rp = RobotFileParser()
                rp.set_url(robots_url)
                rp.read()
                self.robots_cache[robots_url] = rp
            except:
                # If can't read robots.txt, assume allowed
                return True
        
        rp = self.robots_cache.get(robots_url)
        if rp:
            return rp.can_fetch(self.headers['User-Agent'], url)
        return True
    
    def is_english_content(self, text: str) -> bool:
        """Check if content is in English"""
        if not LANGDETECT_AVAILABLE:
            return True  # Assume English if can't detect
        
        try:
            # Sample first 1000 chars for speed
            sample = text[:1000] if len(text) > 1000 else text
            lang = detect(sample)
            return lang == 'en'
        except:
            # If detection fails, check for English keywords
            english_indicators = ['the', 'and', 'for', 'with', 'that', 'this']
            text_lower = text.lower()
            matches = sum(1 for word in english_indicators if word in text_lower)
            return matches >= 3
    
    def scrape_youtube(self, url: str) -> Tuple[Optional[str], Optional[str]]:
        """Scrape YouTube video with transcript API"""
        if not YOUTUBE_AVAILABLE:
            return self.scrape_generic(url)
        
        try:
            # Extract video ID
            video_id = None
            if 'youtube.com/watch' in url:
                video_id = re.search(r'v=([^&]+)', url)
                video_id = video_id.group(1) if video_id else None
            elif 'youtu.be/' in url:
                video_id = url.split('/')[-1].split('?')[0]
            
            if not video_id:
                logger.warning(f"Could not extract video ID from {url}")
                return self.scrape_generic(url)
            
            # Get transcript
            try:
                # Create API instance and fetch transcript
                api = YouTubeTranscriptApi()
                transcript_data = api.fetch(video_id)
                # transcript_data is a FetchedTranscript object with text attribute
                content = ' '.join([snippet.text for snippet in transcript_data])
                
                if content:
                    
                    # Also get video metadata from page
                    response = requests.get(url, headers=self.headers, timeout=10)
                    soup = BeautifulSoup(response.text, 'html.parser')
                    title = soup.find('meta', property='og:title')
                    title = title['content'] if title else 'YouTube Video'
                    
                    # Combine title and transcript
                    full_content = f"Title: {title}\n\nTranscript:\n{content}"
                    
                    logger.info(f"Successfully extracted YouTube transcript for {video_id}")
                    return full_content, None
                    
            except Exception as e:
                logger.warning(f"Could not get transcript for {video_id}: {e}")
                # Mark for manual review
                return None, f"YouTube video without transcript - needs manual review: {str(e)}"
                
        except Exception as e:
            logger.error(f"YouTube scraping failed for {url}: {e}")
            return None, str(e)
    
    def scrape_github(self, url: str) -> Tuple[Optional[str], Optional[str]]:
        """Scrape GitHub with raw content access"""
        try:
            # Convert to raw URL for code files
            if '/blob/' in url:
                raw_url = url.replace('github.com', 'raw.githubusercontent.com').replace('/blob/', '/')
                response = requests.get(raw_url, headers=self.headers, timeout=10)
                if response.status_code == 200:
                    content = response.text
                    # Add file path as context
                    file_path = url.split('/blob/')[-1]
                    content = f"GitHub File: {file_path}\n\n{content}"
                    return content, None
            
            # For repos, issues, etc., use regular scraping
            return self.scrape_generic(url)
            
        except Exception as e:
            logger.error(f"GitHub scraping failed for {url}: {e}")
            return None, str(e)
    
    def scrape_arxiv(self, url: str) -> Tuple[Optional[str], Optional[str]]:
        """Scrape arXiv papers (abstract + PDF if available)"""
        try:
            # Get abstract from HTML
            response = requests.get(url, headers=self.headers, timeout=10)
            soup = BeautifulSoup(response.text, 'html.parser')
            
            # Extract abstract
            abstract = soup.find('blockquote', class_='abstract')
            if abstract:
                abstract_text = abstract.get_text(strip=True).replace('Abstract:', '').strip()
            else:
                abstract_text = ""
            
            # Get title
            title = soup.find('h1', class_='title')
            title_text = title.get_text(strip=True) if title else ""
            
            # Try to get PDF content if available
            pdf_content = ""
            if PDF_AVAILABLE:
                pdf_url = url.replace('/abs/', '/pdf/') + '.pdf'
                try:
                    pdf_response = requests.get(pdf_url, headers=self.headers, timeout=15)
                    if pdf_response.status_code == 200:
                        pdf_file = BytesIO(pdf_response.content)
                        pdf_reader = PyPDF2.PdfReader(pdf_file)
                        # Extract first few pages for context
                        for page_num in range(min(5, len(pdf_reader.pages))):
                            page = pdf_reader.pages[page_num]
                            pdf_content += page.extract_text()
                except Exception as e:
                    logger.warning(f"Could not extract PDF for {url}: {e}")
            
            content = f"Title: {title_text}\n\nAbstract:\n{abstract_text}"
            if pdf_content:
                content += f"\n\nPaper Content (First 5 pages):\n{pdf_content[:5000]}"
            
            return content, None
            
        except Exception as e:
            logger.error(f"ArXiv scraping failed for {url}: {e}")
            return None, str(e)
    
    def scrape_medium(self, url: str) -> Tuple[Optional[str], Optional[str]]:
        """Scrape Medium articles with better content extraction"""
        try:
            response = requests.get(url, headers=self.headers, timeout=10)
            soup = BeautifulSoup(response.text, 'html.parser')
            
            # Try multiple selectors for article content
            article = None
            selectors = [
                'article',
                'div[class*="Post"]',
                'main',
                'div[class*="content"]'
            ]
            
            for selector in selectors:
                article = soup.select_one(selector)
                if article:
                    break
            
            if article:
                # Remove script and style elements
                for script in article(['script', 'style']):
                    script.decompose()
                
                # Get text
                content = article.get_text(separator='\n', strip=True)
                
                # Get title
                title = soup.find('h1')
                if title:
                    content = f"Title: {title.get_text(strip=True)}\n\n{content}"
                
                return content, None
            
            return self.scrape_generic(url)
            
        except Exception as e:
            logger.error(f"Medium scraping failed for {url}: {e}")
            return None, str(e)
    
    def scrape_linkedin(self, url: str) -> Tuple[Optional[str], Optional[str]]:
        """Scrape LinkedIn (limited due to authentication)"""
        # LinkedIn requires authentication for most content
        # We'll try basic scraping but mark for manual review
        try:
            response = requests.get(url, headers=self.headers, timeout=10)
            if response.status_code == 200:
                soup = BeautifulSoup(response.text, 'html.parser')
                
                # Try to get any visible content
                content = soup.get_text(separator='\n', strip=True)
                
                if len(content) < 500:
                    return None, "LinkedIn content requires authentication - marked for manual review"
                
                return content, None
            else:
                return None, f"LinkedIn returned status {response.status_code} - authentication required"
                
        except Exception as e:
            return None, f"LinkedIn scraping failed: {str(e)}"
    
    def scrape_generic(self, url: str) -> Tuple[Optional[str], Optional[str]]:
        """Generic scraping for any website"""
        try:
            response = requests.get(url, headers=self.headers, timeout=10)
            response.raise_for_status()
            
            soup = BeautifulSoup(response.text, 'html.parser')
            
            # Remove script and style elements
            for script in soup(['script', 'style', 'nav', 'header', 'footer']):
                script.decompose()
            
            # Try to find main content
            main_content = None
            content_selectors = [
                'main',
                'article',
                'div[class*="content"]',
                'div[class*="post"]',
                'div[class*="entry"]',
                'div[role="main"]'
            ]
            
            for selector in content_selectors:
                main_content = soup.select_one(selector)
                if main_content:
                    break
            
            if not main_content:
                main_content = soup.find('body')
            
            if main_content:
                content = main_content.get_text(separator='\n', strip=True)
                
                # Get title
                title = soup.find('title')
                if title:
                    content = f"Title: {title.get_text(strip=True)}\n\n{content}"
                
                return content, None
            
            return None, "Could not extract content from page"
            
        except requests.RequestException as e:
            return None, f"Request failed: {str(e)}"
        except Exception as e:
            return None, f"Scraping failed: {str(e)}"
    
    def scrape_url(self, url: str) -> Dict:
        """Main method to scrape a single URL"""
        self.stats['total'] += 1
        
        # Check robots.txt
        if not self.check_robots_txt(url):
            logger.warning(f"Robots.txt disallows scraping {url}")
            self.stats['skipped'] += 1
            return {
                'url': url,
                'status': 'blocked',
                'error': 'Blocked by robots.txt'
            }
        
        # Parse domain and choose handler
        parsed = urlparse(url)
        domain = parsed.netloc.replace('www.', '')
        
        # Find appropriate handler
        handler = self.scrape_generic
        for domain_pattern, domain_handler in self.domain_handlers.items():
            if domain_pattern in domain:
                handler = domain_handler
                break
        
        # Scrape content
        content, error = handler(url)
        
        if content:
            # Check language
            if not self.is_english_content(content):
                logger.info(f"Non-English content detected for {url}")
                self.stats['non_english'] += 1
                return {
                    'url': url,
                    'status': 'non_english',
                    'error': 'Non-English content'
                }
            
            # Generate content hash
            content_hash = hashlib.md5(content.encode()).hexdigest()
            
            self.stats['success'] += 1
            return {
                'url': url,
                'status': 'success',
                'content': content,
                'content_length': len(content),
                'content_hash': content_hash
            }
        else:
            self.stats['failed'] += 1
            return {
                'url': url,
                'status': 'failed',
                'error': error or 'Unknown error'
            }
    
    def update_database(self, results: List[Dict]):
        """Update database with scraping results"""
        conn = psycopg2.connect(**self.db_config)
        cur = conn.cursor()
        
        for result in results:
            try:
                if result['status'] == 'success':
                    cur.execute("""
                        UPDATE urls_to_scrape 
                        SET content_text = %s,
                            content_length = %s,
                            content_hash = %s,
                            scrape_status = %s,
                            scraped_at = %s,
                            scrape_attempts = scrape_attempts + 1
                        WHERE url = %s
                    """, (
                        result['content'],
                        result['content_length'],
                        result['content_hash'],
                        'success',
                        datetime.now(),
                        result['url']
                    ))
                else:
                    cur.execute("""
                        UPDATE urls_to_scrape 
                        SET scrape_status = %s,
                            error_message = %s,
                            scrape_attempts = scrape_attempts + 1
                        WHERE url = %s
                    """, (
                        result['status'],
                        result.get('error'),
                        result['url']
                    ))
                
                conn.commit()
                
            except Exception as e:
                logger.error(f"Database update failed for {result['url']}: {e}")
                conn.rollback()
        
        cur.close()
        conn.close()
    
    def get_urls_to_scrape(self, limit: int = None, domain: str = None) -> List[str]:
        """Get URLs from database that need scraping"""
        conn = psycopg2.connect(**self.db_config)
        cur = conn.cursor()
        
        query = """
            SELECT url 
            FROM urls_to_scrape 
            WHERE scrape_status IN ('pending', 'failed')
            AND scrape_attempts < 3
        """
        
        params = []
        
        if domain:
            query += " AND url LIKE %s"
            params.append(f'%{domain}%')
        
        query += " ORDER BY scrape_attempts ASC, url"
        
        if limit:
            query += " LIMIT %s"
            params.append(limit)
        
        cur.execute(query, params)
        urls = [row[0] for row in cur.fetchall()]
        
        cur.close()
        conn.close()
        
        return urls
    
    def run(self, limit: int = None, domain: str = None, parallel: int = 5):
        """Run the scraping pipeline"""
        logger.info(f"Starting scraping pipeline (limit={limit}, domain={domain})")
        
        # Get URLs to scrape
        urls = self.get_urls_to_scrape(limit, domain)
        logger.info(f"Found {len(urls)} URLs to scrape")
        
        if not urls:
            logger.info("No URLs to scrape")
            return
        
        # Scrape URLs in parallel
        results = []
        with ThreadPoolExecutor(max_workers=parallel) as executor:
            future_to_url = {executor.submit(self.scrape_url, url): url for url in urls}
            
            for future in as_completed(future_to_url):
                url = future_to_url[future]
                try:
                    result = future.result(timeout=30)
                    results.append(result)
                    
                    # Log progress
                    status_emoji = '✅' if result['status'] == 'success' else '❌'
                    logger.info(f"{status_emoji} {url}: {result['status']}")
                    
                except Exception as e:
                    logger.error(f"Exception for {url}: {e}")
                    results.append({
                        'url': url,
                        'status': 'failed',
                        'error': str(e)
                    })
        
        # Update database
        logger.info("Updating database with results...")
        self.update_database(results)
        
        # Print statistics
        logger.info("\n" + "="*50)
        logger.info("SCRAPING STATISTICS")
        logger.info("="*50)
        logger.info(f"Total URLs processed: {self.stats['total']}")
        logger.info(f"Successful: {self.stats['success']}")
        logger.info(f"Failed: {self.stats['failed']}")
        logger.info(f"Skipped (robots.txt): {self.stats['skipped']}")
        logger.info(f"Non-English: {self.stats['non_english']}")
        logger.info(f"Success rate: {self.stats['success']/max(1, self.stats['total'])*100:.1f}%")
        
        return results

def main():
    parser = argparse.ArgumentParser(description='Intelligent Web Scraper for RAG System')
    parser.add_argument('--limit', type=int, help='Limit number of URLs to scrape')
    parser.add_argument('--domain', type=str, help='Filter URLs by domain (e.g., youtube)')
    parser.add_argument('--parallel', type=int, default=5, help='Number of parallel workers')
    parser.add_argument('--check-deps', action='store_true', help='Check and install dependencies')
    
    args = parser.parse_args()
    
    if args.check_deps:
        print("Checking dependencies...")
        deps = {
            'youtube-transcript-api': YOUTUBE_AVAILABLE,
            'PyPDF2': PDF_AVAILABLE,
            'langdetect': LANGDETECT_AVAILABLE,
            'robotparser': ROBOTS_AVAILABLE
        }
        
        missing = [dep for dep, available in deps.items() if not available]
        if missing:
            print(f"\nMissing dependencies: {', '.join(missing)}")
            print("Install with: pip install youtube-transcript-api PyPDF2 langdetect")
        else:
            print("All dependencies installed!")
        return
    
    # Create logs directory if needed
    os.makedirs('logs', exist_ok=True)
    
    # Run scraper
    scraper = IntelligentScraper()
    scraper.run(limit=args.limit, domain=args.domain, parallel=args.parallel)

if __name__ == "__main__":
    main()