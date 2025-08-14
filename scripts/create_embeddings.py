#!/usr/bin/env python3
"""
Create embeddings for all text content in PostgreSQL tables
Uses sentence-transformers for local embedding generation
"""

import psycopg2
from psycopg2.extras import RealDictCursor, execute_values
from pgvector.psycopg2 import register_vector
import numpy as np
from sentence_transformers import SentenceTransformer
from datetime import datetime
import json
from pathlib import Path
from typing import List, Dict, Tuple, Optional
from rich.console import Console
from rich.progress import Progress, SpinnerColumn, TextColumn, BarColumn, TaskProgressColumn
from rich.table import Table as RichTable
import sys
import hashlib

console = Console()

class EmbeddingGenerator:
    def __init__(self, model_name: str = 'all-MiniLM-L6-v2'):
        """Initialize the embedding generator"""
        self.model_name = model_name
        self.embedding_dim = 384  # MiniLM-L6-v2 produces 384-dimensional vectors
        self.batch_size = 32
        self.checkpoint_file = Path('data/embedding_checkpoint.json')
        
        # Database configuration
        self.db_config = {
            'host': 'localhost',
            'port': 5432,
            'database': 'rag_db',
            'user': 'raguser',
            'password': 'secure_password_here'
        }
        
        # Table configurations - define which columns to concatenate for each table
        self.table_configs = {
            'youtube_videos': {
                'text_columns': ['video_title', 'video_summary', 'topic', 'recommended_use'],
                'id_column': 'row_id',
                'description': 'YouTube video content'
            },
            'youtube_channels': {
                'text_columns': ['channel', 'content_focus', 'strengths', 'audience'],
                'id_column': 'row_id',
                'description': 'YouTube channel information'
            },
            'cert_courses_clean': {
                'text_columns': ['course_name', 'key_topics_covered', 'hosting_platform', 'why_it_s_highly_rated'],
                'id_column': 'row_id',
                'description': 'Certification courses'
            },
            'learning_platforms': {
                'text_columns': ['platform', 'course_topics_covered', 'best_known_ai_related_content'],
                'id_column': 'row_id',
                'description': 'Learning platform details'
            },
            'learning_websites': {
                'text_columns': ['website_name', 'description', 'category', 'best_for'],
                'id_column': 'row_id',
                'description': 'Educational websites'
            },
            'top_ai_tools': {
                'text_columns': ['tool_name', 'overview_summary', 'primary_capabilities', 'key_use_cases'],
                'id_column': 'row_id',
                'description': 'AI tools and their capabilities'
            },
            'ai_browser_extensions': {
                'text_columns': ['name', 'description_short', 'category', 'vendor'],
                'id_column': 'row_id',
                'description': 'Browser extension details'
            },
            'gpt_tool_comparison_matrix': {
                'text_columns': ['tool_name', 'core_strengths_business_relevant', 'best_use_cases_in_corporate_context'],
                'id_column': 'row_id',
                'description': 'GPT tool comparisons'
            },
            'gpt_features_details': {
                'text_columns': ['feature_name', 'feature_description', 'primary_use_cases'],
                'id_column': 'row_id',
                'description': 'GPT feature details'
            },
            'prompts_general': {
                'text_columns': ['prompt_title', 'prompt_text', 'business_application'],
                'id_column': 'row_id',
                'description': 'General business prompts'
            },
            'prompts_writing': {
                'text_columns': ['prompt_title', 'prompt_text', 'content_type', 'primary_use_case'],
                'id_column': 'row_id',
                'description': 'Writing prompts'
            },
            'prompts_treasury_finance': {
                'text_columns': ['prompt_title', 'prompt_text', 'finance_function'],
                'id_column': 'row_id',
                'description': 'Finance prompts'
            },
            'prompts_hr_operations': {
                'text_columns': ['prompt_title', 'prompt_text', 'department', 'primary_benefit'],
                'id_column': 'row_id',
                'description': 'HR operations prompts'
            },
            'prompts_marketing_sales': {
                'text_columns': ['prompt_title', 'prompt_text', 'marketing_sales_function', 'expected_outcome'],
                'id_column': 'row_id',
                'description': 'Marketing and sales prompts'
            },
            'ai_glossary': {
                'text_columns': ['term', 'definition'],
                'id_column': 'row_id',
                'description': 'AI terminology glossary'
            },
            'quick_start_guide': {
                'text_columns': ['resource_name', 'description', 'category', 'notes'],
                'id_column': 'row_id',
                'description': 'Quick start resources'
            }
        }
        
        # Initialize model
        console.print(f"[cyan]Loading embedding model: {model_name}...[/cyan]")
        try:
            self.model = SentenceTransformer(model_name)
            console.print(f"[green]✓ Model loaded successfully (dim={self.embedding_dim})[/green]")
        except Exception as e:
            console.print(f"[red]✗ Failed to load model: {str(e)}[/red]")
            sys.exit(1)
    
    def load_checkpoint(self) -> Dict:
        """Load checkpoint to resume processing"""
        if self.checkpoint_file.exists():
            with open(self.checkpoint_file, 'r') as f:
                return json.load(f)
        return {'processed_tables': [], 'last_table': None, 'last_row_id': 0}
    
    def save_checkpoint(self, checkpoint: Dict):
        """Save checkpoint for resuming"""
        self.checkpoint_file.parent.mkdir(exist_ok=True)
        with open(self.checkpoint_file, 'w') as f:
            json.dump(checkpoint, f, indent=2)
    
    def get_content_hash(self, content: str) -> str:
        """Generate hash for content to detect changes"""
        return hashlib.md5(content.encode()).hexdigest()
    
    def create_embeddings_table(self, conn):
        """Create the document_embeddings table if it doesn't exist"""
        console.print("[cyan]Creating embeddings table...[/cyan]")
        
        with conn.cursor() as cur:
            # Install pgvector extension if not already installed
            cur.execute("CREATE EXTENSION IF NOT EXISTS vector;")
            
            # Create embeddings table without index (will create after bulk insert)
            cur.execute("""
                CREATE TABLE IF NOT EXISTS document_embeddings (
                    id SERIAL PRIMARY KEY,
                    table_name VARCHAR(100) NOT NULL,
                    row_id INTEGER NOT NULL,
                    content_text TEXT NOT NULL,
                    content_hash VARCHAR(32) NOT NULL,
                    embedding vector(384) NOT NULL,
                    metadata JSONB,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    UNIQUE(table_name, row_id)
                );
                
                -- Create basic indexes (not vector index yet)
                CREATE INDEX IF NOT EXISTS idx_embeddings_table_row 
                ON document_embeddings(table_name, row_id);
                
                CREATE INDEX IF NOT EXISTS idx_embeddings_hash 
                ON document_embeddings(content_hash);
            """)
            
            conn.commit()
            console.print("[green]✓ Embeddings table ready[/green]")
    
    def create_vector_index(self, conn):
        """Create vector index after bulk insert for better performance"""
        console.print("[cyan]Creating vector similarity index...[/cyan]")
        
        with conn.cursor() as cur:
            # Drop existing index if exists
            cur.execute("DROP INDEX IF EXISTS idx_embeddings_vector;")
            
            # Create IVFFlat index for similarity search
            cur.execute("""
                CREATE INDEX idx_embeddings_vector 
                ON document_embeddings 
                USING ivfflat (embedding vector_cosine_ops)
                WITH (lists = 100);
            """)
            
            conn.commit()
            console.print("[green]✓ Vector index created[/green]")
    
    def get_table_columns(self, conn, table_name: str) -> List[str]:
        """Get all column names for a table"""
        with conn.cursor() as cur:
            cur.execute("""
                SELECT column_name 
                FROM information_schema.columns 
                WHERE table_name = %s 
                AND table_schema = 'public'
                ORDER BY ordinal_position;
            """, (table_name,))
            return [row[0] for row in cur.fetchall()]
    
    def concatenate_text_fields(self, row: Dict, text_columns: List[str]) -> str:
        """Concatenate specified text fields from a row"""
        texts = []
        for col in text_columns:
            if col in row and row[col]:
                # Clean and add the text
                text = str(row[col]).strip()
                if text and text.lower() not in ['none', 'null', 'nan', '']:
                    texts.append(text)
        
        # Join with separator for better context
        return " | ".join(texts)
    
    def process_table(self, conn, table_name: str, config: Dict) -> Tuple[int, int]:
        """Process a single table and generate embeddings"""
        console.print(f"\n[bold cyan]Processing table: {table_name}[/bold cyan]")
        
        # Get actual columns
        actual_columns = self.get_table_columns(conn, table_name)
        
        # Filter text columns to only those that exist
        text_columns = [col for col in config['text_columns'] if col in actual_columns]
        id_column = config['id_column']
        
        if not text_columns:
            console.print(f"[yellow]⚠ No valid text columns found for {table_name}, skipping[/yellow]")
            return 0, 0
        
        console.print(f"  Using columns: {', '.join(text_columns)}")
        
        # Check for existing embeddings
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute("""
                SELECT row_id, content_hash 
                FROM document_embeddings 
                WHERE table_name = %s
            """, (table_name,))
            existing_embeddings = {row['row_id']: row['content_hash'] for row in cur.fetchall()}
        
        # Fetch rows using streaming cursor for large tables
        to_embed = []
        skipped = 0
        total_rows = 0
        
        # Use streaming cursor for memory efficiency
        with conn.cursor(name=f"stream_{table_name}", cursor_factory=RealDictCursor) as cur:
            cur.itersize = 1000
            cur.execute(f"SELECT * FROM {table_name} ORDER BY {id_column}")
            
            while True:
                rows = cur.fetchmany(1000)
                if not rows:
                    break
                
                for row in rows:
                    total_rows += 1
                    row_id = row[id_column]
                    
                    # Concatenate text fields
                    content_text = self.concatenate_text_fields(row, text_columns)
                    
                    if not content_text or len(content_text.strip()) < 10:
                        skipped += 1
                        continue
                    
                    # Check if we need to update this embedding
                    content_hash = self.get_content_hash(content_text)
                    
                    if row_id in existing_embeddings and existing_embeddings[row_id] == content_hash:
                        skipped += 1
                        continue
                    
                    to_embed.append({
                        'table_name': table_name,
                        'row_id': row_id,
                        'content_text': content_text,
                        'content_hash': content_hash,
                        'metadata': {
                            'table_description': config['description'],
                            'source_columns': text_columns
                        }
                    })
        
        console.print(f"  Total rows: {total_rows}, To embed: {len(to_embed)}, Skipped: {skipped}")
        
        if not to_embed:
            console.print(f"[yellow]  ⚠ No new embeddings needed[/yellow]")
            return 0, skipped
        
        console.print(f"  Generating embeddings for {len(to_embed)} texts...")
        
        # Generate embeddings in batches
        embeddings_data = []
        with Progress(
            SpinnerColumn(),
            TextColumn("[progress.description]{task.description}"),
            BarColumn(),
            TaskProgressColumn(),
            console=console
        ) as progress:
            task = progress.add_task("Generating embeddings...", total=len(to_embed))
            
            for i in range(0, len(to_embed), self.batch_size):
                batch = to_embed[i:i + self.batch_size]
                texts = [item['content_text'] for item in batch]
                
                # Generate normalized embeddings for better similarity search
                embeddings = self.model.encode(
                    texts, 
                    normalize_embeddings=True,
                    show_progress_bar=False
                )
                
                # Prepare data for insertion
                for j, item in enumerate(batch):
                    embeddings_data.append((
                        item['table_name'],
                        item['row_id'],
                        item['content_text'],
                        item['content_hash'],
                        embeddings[j],  # Keep as numpy array, pgvector will handle it
                        json.dumps(item['metadata'])
                    ))
                
                progress.update(task, advance=len(batch))
        
        # Insert embeddings into database
        console.print(f"  Saving {len(embeddings_data)} embeddings to database...")
        
        with conn.cursor() as cur:
            execute_values(
                cur,
                """
                INSERT INTO document_embeddings 
                (table_name, row_id, content_text, content_hash, embedding, metadata)
                VALUES %s
                ON CONFLICT (table_name, row_id) 
                DO UPDATE SET 
                    content_text = EXCLUDED.content_text,
                    content_hash = EXCLUDED.content_hash,
                    embedding = EXCLUDED.embedding,
                    metadata = EXCLUDED.metadata,
                    updated_at = CURRENT_TIMESTAMP
                """,
                embeddings_data,
                template="(%s, %s, %s, %s, %s, %s::jsonb)"
            )
            conn.commit()
        
        console.print(f"[green]  ✓ Processed {len(embeddings_data)} embeddings[/green]")
        return len(embeddings_data), skipped
    
    def run(self):
        """Main processing function"""
        console.print("[bold cyan]═══════════════════════════════════════════════════════════════[/bold cyan]")
        console.print("[bold cyan]                 Document Embedding Generator                  [/bold cyan]")
        console.print("[bold cyan]═══════════════════════════════════════════════════════════════[/bold cyan]")
        
        # Load checkpoint
        checkpoint = self.load_checkpoint()
        if checkpoint['processed_tables']:
            console.print(f"[yellow]Resuming from checkpoint. Already processed: {', '.join(checkpoint['processed_tables'])}[/yellow]")
        
        try:
            # Connect to database
            console.print("\n[cyan]Connecting to PostgreSQL...[/cyan]")
            conn = psycopg2.connect(**self.db_config)
            register_vector(conn)  # Register pgvector adapter
            console.print("[green]✓ Connected to database with pgvector[/green]")
            
            # Create embeddings table
            self.create_embeddings_table(conn)
            
            # Process each table
            total_embedded = 0
            total_skipped = 0
            processed_tables = []
            
            summary_table = RichTable(title="Embedding Generation Summary", show_header=True)
            summary_table.add_column("Table", style="cyan")
            summary_table.add_column("New Embeddings", style="green")
            summary_table.add_column("Skipped", style="yellow")
            summary_table.add_column("Status", style="white")
            
            for table_name, config in self.table_configs.items():
                # Skip if already processed
                if table_name in checkpoint['processed_tables']:
                    summary_table.add_row(table_name, "0", "0", "✓ Checkpoint")
                    continue
                
                try:
                    embedded, skipped = self.process_table(conn, table_name, config)
                    total_embedded += embedded
                    total_skipped += skipped
                    processed_tables.append(table_name)
                    
                    # Update checkpoint
                    checkpoint['processed_tables'].append(table_name)
                    checkpoint['last_table'] = table_name
                    self.save_checkpoint(checkpoint)
                    
                    summary_table.add_row(
                        table_name,
                        str(embedded),
                        str(skipped),
                        "✅ Complete"
                    )
                    
                except Exception as e:
                    console.print(f"[red]  ✗ Error processing {table_name}: {str(e)}[/red]")
                    summary_table.add_row(
                        table_name,
                        "0",
                        "0",
                        f"❌ Error"
                    )
            
            # Create vector index after bulk insert for better performance
            if total_embedded > 0:
                self.create_vector_index(conn)
            
            # Display summary
            console.print("\n")
            console.print(summary_table)
            
            # Get total statistics
            with conn.cursor() as cur:
                cur.execute("SELECT COUNT(*) FROM document_embeddings")
                total_count = cur.fetchone()[0]
            
            console.print(f"\n[bold green]EMBEDDING GENERATION COMPLETE[/bold green]")
            console.print(f"✅ New embeddings created: {total_embedded}")
            console.print(f"⏭️  Existing embeddings skipped: {total_skipped}")
            console.print(f"📊 Total embeddings in database: {total_count}")
            
            # Clean up checkpoint if everything completed
            if len(checkpoint['processed_tables']) == len(self.table_configs):
                self.checkpoint_file.unlink(missing_ok=True)
                console.print(f"[green]✓ Checkpoint cleared (all tables processed)[/green]")
            
            # Close connection
            conn.close()
            
        except Exception as e:
            console.print(f"[red]Critical error: {str(e)}[/red]")
            import traceback
            console.print(traceback.format_exc())
            sys.exit(1)

def test_similarity_search(query: str = "How to learn prompt engineering", top_k: int = 5):
    """Test similarity search with the generated embeddings"""
    console.print(f"\n[bold cyan]Testing Similarity Search[/bold cyan]")
    console.print(f"Query: '{query}'")
    
    # Initialize model
    model = SentenceTransformer('all-MiniLM-L6-v2')
    
    # Generate normalized query embedding
    query_embedding = model.encode([query], normalize_embeddings=True)[0]
    
    # Connect to database
    db_config = {
        'host': 'localhost',
        'port': 5432,
        'database': 'rag_db',
        'user': 'raguser',
        'password': 'secure_password_here'
    }
    
    conn = psycopg2.connect(**db_config)
    register_vector(conn)  # Register pgvector adapter
    
    with conn.cursor(cursor_factory=RealDictCursor) as cur:
        # Set probes for better recall
        cur.execute("SET ivfflat.probes = 10")
        
        # Perform similarity search
        cur.execute("""
            SELECT 
                table_name,
                row_id,
                content_text,
                1 - (embedding <=> %s) as similarity
            FROM document_embeddings
            ORDER BY embedding <=> %s
            LIMIT %s
        """, (query_embedding, query_embedding, top_k))
        
        results = cur.fetchall()
    
    # Display results
    console.print(f"\n[green]Top {top_k} Similar Documents:[/green]")
    for i, result in enumerate(results, 1):
        console.print(f"\n[cyan]{i}. Table: {result['table_name']} (Row {result['row_id']})[/cyan]")
        console.print(f"   Similarity: {result['similarity']:.4f}")
        console.print(f"   Content: {result['content_text'][:200]}...")
    
    conn.close()

def main():
    """Main entry point"""
    import argparse
    
    parser = argparse.ArgumentParser(description='Generate embeddings for RAG system')
    parser.add_argument('--test', action='store_true', help='Run similarity search test after generation')
    parser.add_argument('--query', type=str, default="How to learn prompt engineering", help='Query for test search')
    parser.add_argument('--clear-checkpoint', action='store_true', help='Clear checkpoint and start fresh')
    
    args = parser.parse_args()
    
    if args.clear_checkpoint:
        checkpoint_file = Path('data/embedding_checkpoint.json')
        if checkpoint_file.exists():
            checkpoint_file.unlink()
            console.print("[yellow]✓ Checkpoint cleared[/yellow]")
    
    # Run embedding generation
    generator = EmbeddingGenerator()
    generator.run()
    
    # Run test if requested
    if args.test:
        test_similarity_search(args.query)

if __name__ == "__main__":
    main()