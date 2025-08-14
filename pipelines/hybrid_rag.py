#!/usr/bin/env python3
"""
Hybrid RAG Pipeline Implementation - FIXED VERSION
Works with your actual setup and installed packages
"""

from sqlalchemy import create_engine, text
from typing import List, Dict, Any
import pandas as pd
import numpy as np
from rich.console import Console
from rich.table import Table
from rich.panel import Panel
import json
from pathlib import Path

console = Console()

class HybridRAGPipeline:
    def __init__(self):
        """Initialize the hybrid RAG pipeline"""
        console.print("[cyan]Initializing Hybrid RAG Pipeline...[/cyan]")
        
        # Database connection
        self.sql_engine = create_engine('postgresql://raguser:secure_password_here@localhost:5432/rag_db')
        
        # Load metadata to know what tables we have
        self.load_metadata()
        
        console.print("[green]✓ Pipeline initialized with PostgreSQL[/green]")
        
    def load_metadata(self):
        """Load metadata about available tables"""
        try:
            # Get list of tables
            query = """
            SELECT tablename 
            FROM pg_tables 
            WHERE schemaname = 'public' 
            AND tablename NOT LIKE 'pg_%'
            ORDER BY tablename
            """
            df = pd.read_sql_query(query, self.sql_engine)
            self.available_tables = df['tablename'].tolist()
            
            console.print(f"[green]Found {len(self.available_tables)} tables in database[/green]")
            
        except Exception as e:
            console.print(f"[yellow]Warning loading metadata: {str(e)}[/yellow]")
            self.available_tables = []
    
    def sql_query(self, query: str) -> str:
        """Execute SQL query on PostgreSQL database"""
        try:
            df = pd.read_sql_query(query, self.sql_engine)
            if df.empty:
                return "No results found"
            
            # Limit results for readability
            if len(df) > 10:
                return f"Showing first 10 of {len(df)} results:\n{df.head(10).to_string()}"
            return df.to_string()
            
        except Exception as e:
            return f"SQL Error: {str(e)}"
    
    def search_urls(self, keyword: str) -> str:
        """Search through extracted URLs"""
        query = f"""
        SELECT url, source_sheet, source_column 
        FROM urls_enhanced 
        WHERE url ILIKE '%{keyword}%' 
        OR source_sheet ILIKE '%{keyword}%'
        LIMIT 10
        """
        return self.sql_query(query)
    
    def search_glossary(self, term: str) -> str:
        """Search AI glossary for definitions"""
        query = f"""
        SELECT term, definition 
        FROM ai_glossary 
        WHERE LOWER(term) LIKE LOWER('%{term}%')
        OR LOWER(definition) LIKE LOWER('%{term}%')
        LIMIT 5
        """
        result = self.sql_query(query)
        
        if "No results" not in result:
            return f"📚 AI Glossary Results:\n{result}"
        return result
    
    def search_prompts(self, category: str = None) -> str:
        """Search for prompt templates"""
        prompt_tables = [
            'prompts_general', 
            'prompts_writing', 
            'prompts_treasury_finance', 
            'prompts_hr_operations', 
            'prompts_marketing_sales'
        ]
        
        results = []
        for table in prompt_tables:
            if table in self.available_tables:
                try:
                    # Get column names first
                    col_query = f"""
                    SELECT column_name 
                    FROM information_schema.columns 
                    WHERE table_name = '{table}'
                    LIMIT 5
                    """
                    
                    # Get sample prompts
                    query = f"SELECT * FROM {table} LIMIT 2"
                    df = pd.read_sql_query(query, self.sql_engine)
                    
                    if not df.empty:
                        results.append(f"\n📝 From {table}:")
                        results.append(df.to_string())
                except Exception as e:
                    console.print(f"[yellow]Warning with {table}: {str(e)}[/yellow]")
        
        return "\n".join(results) if results else "No prompts found"
    
    def search_courses(self, topic: str) -> str:
        """Search certification courses"""
        # Check column names first
        check_cols = """
        SELECT column_name 
        FROM information_schema.columns 
        WHERE table_name = 'cert_courses_clean'
        """
        
        try:
            cols_df = pd.read_sql_query(check_cols, self.sql_engine)
            columns = cols_df['column_name'].tolist()
            
            # Build query based on available columns
            query = f"SELECT * FROM cert_courses_clean WHERE "
            conditions = []
            
            for col in columns:
                conditions.append(f"CAST({col} AS TEXT) ILIKE '%{topic}%'")
            
            query += " OR ".join(conditions) + " LIMIT 10"
            
            return self.sql_query(query)
            
        except Exception as e:
            return f"Error searching courses: {str(e)}"
    
    def search_youtube(self, keyword: str) -> str:
        """Search YouTube videos and channels"""
        results = []
        
        # Search videos
        if 'youtube_videos' in self.available_tables:
            video_query = f"""
            SELECT title, channel, views, video_url 
            FROM youtube_videos 
            WHERE LOWER(title) LIKE LOWER('%{keyword}%')
            OR LOWER(channel) LIKE LOWER('%{keyword}%')
            LIMIT 5
            """
            video_result = self.sql_query(video_query)
            if "No results" not in video_result:
                results.append(f"📹 YouTube Videos:\n{video_result}")
        
        # Search channels
        if 'youtube_channels' in self.available_tables:
            channel_query = f"""
            SELECT channel_name, subscribers, total_views, channel_url 
            FROM youtube_channels 
            WHERE LOWER(channel_name) LIKE LOWER('%{keyword}%')
            OR LOWER(description) LIKE LOWER('%{keyword}%')
            LIMIT 5
            """
            channel_result = self.sql_query(channel_query)
            if "No results" not in channel_result:
                results.append(f"\n📺 YouTube Channels:\n{channel_result}")
        
        return "\n".join(results) if results else "No YouTube content found"
    
    def search_ai_tools(self, keyword: str) -> str:
        """Search AI tools and browser extensions"""
        results = []
        
        # Search top AI tools
        if 'top_ai_tools' in self.available_tables:
            tools_query = f"""
            SELECT tool_name, category, description, website_url 
            FROM top_ai_tools 
            WHERE LOWER(tool_name) LIKE LOWER('%{keyword}%')
            OR LOWER(category) LIKE LOWER('%{keyword}%')
            OR LOWER(description) LIKE LOWER('%{keyword}%')
            LIMIT 5
            """
            tools_result = self.sql_query(tools_query)
            if "No results" not in tools_result:
                results.append(f"🛠️ AI Tools:\n{tools_result}")
        
        # Search browser extensions
        if 'ai_browser_extensions' in self.available_tables:
            ext_query = f"""
            SELECT * FROM ai_browser_extensions 
            WHERE CAST(ai_browser_extensions AS TEXT) ILIKE '%{keyword}%'
            LIMIT 5
            """
            ext_result = self.sql_query(ext_query)
            if "No results" not in ext_result:
                results.append(f"\n🔌 Browser Extensions:\n{ext_result}")
        
        return "\n".join(results) if results else "No AI tools found"
    
    def show_available_data(self):
        """Show what data is available in the system"""
        table = Table(title="Available Data Sources", show_header=True)
        table.add_column("Table Name", style="cyan")
        table.add_column("Description", style="yellow")
        
        descriptions = {
            'youtube_videos': '61 YouTube videos about AI/ML',
            'youtube_channels': '43 AI-focused YouTube channels',
            'cert_courses_clean': '65 certification courses',
            'learning_platforms': '14 learning platforms',
            'top_ai_tools': '32 AI tools and services',
            'ai_glossary': '79 AI/ML term definitions',
            'ai_browser_extensions': '19 browser extensions',
            'prompts_general': '50 general prompts',
            'prompts_writing': '40 writing prompts',
            'prompts_treasury_finance': '40 finance prompts',
            'prompts_hr_operations': '30 HR prompts',
            'prompts_marketing_sales': '40 marketing prompts',
            'urls_enhanced': '301 extracted URLs'
        }
        
        for table_name in self.available_tables:
            desc = descriptions.get(table_name, 'Data table')
            table.add_row(table_name, desc)
        
        console.print(table)
    
    def process_query(self, query: str) -> str:
        """Main entry point for queries"""
        console.print(f"\n[cyan]Processing: {query}[/cyan]\n")
        
        query_lower = query.lower()
        results = []
        
        # Route based on query content
        if any(word in query_lower for word in ['definition', 'what is', 'define']):
            # Extract the term to define
            term = query.replace('what is', '').replace('definition of', '').replace('define', '').strip()
            results.append(self.search_glossary(term))
        
        if any(word in query_lower for word in ['course', 'learn', 'certification', 'training']):
            results.append(self.search_courses(query))
        
        if any(word in query_lower for word in ['youtube', 'video', 'channel']):
            results.append(self.search_youtube(query))
        
        if any(word in query_lower for word in ['tool', 'extension', 'app', 'software']):
            results.append(self.search_ai_tools(query))
        
        if 'prompt' in query_lower:
            results.append(self.search_prompts())
        
        if 'url' in query_lower or 'link' in query_lower:
            results.append(self.search_urls(query))
        
        # If no specific category matched, do a general search
        if not results or all("No results" in r for r in results):
            results = [
                self.search_glossary(query),
                self.search_youtube(query),
                self.search_ai_tools(query),
                self.search_courses(query)
            ]
        
        # Filter out empty results
        valid_results = [r for r in results if r and "No results" not in r]
        
        if valid_results:
            return "\n\n".join(valid_results)
        else:
            return f"No results found for '{query}'. Try different keywords or check available data with 'show data'."
    
    def test_pipeline(self):
        """Test the pipeline with sample queries"""
        test_queries = [
            "what is machine learning",
            "python courses",
            "youtube ai videos",
            "chatgpt tools",
            "marketing prompts"
        ]
        
        console.print("\n[bold cyan]Testing Pipeline with Sample Queries[/bold cyan]\n")
        
        for query in test_queries:
            console.print(f"[bold yellow]Query: {query}[/bold yellow]")
            result = self.process_query(query)
            
            # Show truncated result
            if len(result) > 500:
                console.print(f"{result[:500]}...\n[dim](truncated)[/dim]")
            else:
                console.print(result)
            console.print("-" * 60)

def main():
    """Main execution"""
    console.print(Panel.fit(
        "[bold cyan]Hybrid RAG Pipeline - Working Version[/bold cyan]\n"
        "Using PostgreSQL with your preprocessed data",
        border_style="cyan"
    ))
    
    try:
        # Initialize pipeline
        pipeline = HybridRAGPipeline()
        
        # Show available data
        console.print("\n[bold]Available Data:[/bold]")
        pipeline.show_available_data()
        
        # Run tests
        console.print("\n[bold]Running Tests:[/bold]")
        pipeline.test_pipeline()
        
        # Interactive mode
        console.print("\n[bold green]Pipeline Ready![/bold green]")
        console.print("Commands: 'show data', 'exit', or enter any query\n")
        
        while True:
            query = input("\n> ").strip()
            
            if query.lower() == 'exit':
                break
            elif query.lower() == 'show data':
                pipeline.show_available_data()
            elif query:
                result = pipeline.process_query(query)
                console.print(result)
        
    except Exception as e:
        console.print(f"[red]Error: {str(e)}[/red]")
        import traceback
        console.print(traceback.format_exc())

if __name__ == "__main__":
    main()
