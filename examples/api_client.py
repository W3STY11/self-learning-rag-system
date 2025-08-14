#!/usr/bin/env python3
"""
Example client for RAG System API
Shows how to use the API programmatically
"""

import requests
import json
from typing import List, Dict, Optional

class RAGClient:
    def __init__(self, base_url: str = "http://localhost:8000"):
        self.base_url = base_url
        self.session = requests.Session()
    
    def search(
        self, 
        query: str, 
        top_k: int = 5,
        min_similarity: float = 0.0,
        tables: Optional[List[str]] = None
    ) -> Dict:
        """Perform semantic search"""
        response = self.session.post(
            f"{self.base_url}/search",
            json={
                "query": query,
                "top_k": top_k,
                "min_similarity": min_similarity,
                "tables": tables
            }
        )
        response.raise_for_status()
        return response.json()
    
    def health(self) -> Dict:
        """Check API health"""
        response = self.session.get(f"{self.base_url}/health")
        response.raise_for_status()
        return response.json()
    
    def stats(self) -> Dict:
        """Get system statistics"""
        response = self.session.get(f"{self.base_url}/stats")
        response.raise_for_status()
        return response.json()

def main():
    # Initialize client
    client = RAGClient()
    
    # Check health
    print("🏥 Health Check:")
    health = client.health()
    print(f"  Status: {health['status']}")
    print(f"  Database: {health['database']}")
    print(f"  Redis: {health['redis']}")
    print(f"  Uptime: {health['uptime_seconds']}s\n")
    
    # Get stats
    print("📊 System Statistics:")
    stats = client.stats()
    print(f"  Total Embeddings: {stats['total_embeddings']}")
    print(f"  Tables: {stats['tables_count']}")
    print(f"  Top 3 tables:")
    for table in stats['tables'][:3]:
        print(f"    - {table['name']}: {table['embeddings_count']} embeddings")
    print()
    
    # Example searches
    queries = [
        ("machine learning frameworks", None),
        ("best AI tools for business", ["top_ai_tools", "youtube_videos"]),
        ("prompt engineering", None),
    ]
    
    for query, tables in queries:
        print(f"🔍 Query: '{query}'")
        if tables:
            print(f"   Filtered to tables: {', '.join(tables)}")
        
        result = client.search(query, top_k=3, tables=tables)
        
        print(f"   Results: {result['total_results']} (cached: {result['cached']})")
        print(f"   Processing time: {result['processing_time_ms']}ms")
        
        for i, res in enumerate(result['results'], 1):
            print(f"\n   {i}. [{res['table_name']}] Similarity: {res['similarity']:.3f}")
            if res.get('source_title'):
                print(f"      Title: {res['source_title']}")
            print(f"      Content: {res['content'][:100]}...")
            if res.get('source_url'):
                print(f"      URL: {res['source_url']}")
        print("\n" + "="*60 + "\n")

if __name__ == "__main__":
    main()