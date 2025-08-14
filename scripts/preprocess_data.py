#!/usr/bin/env python3
"""
RAG System Data Preprocessing Pipeline
Loads Excel data into PostgreSQL, cleans data, and extracts URLs
"""

import pandas as pd
import json
from pathlib import Path
import psycopg2
from sqlalchemy import create_engine, text
import numpy as np
from datetime import datetime
from rich.console import Console
from rich.table import Table
from rich.progress import track
from rich import print as rprint
import re
from typing import Dict, List, Tuple
import sys

console = Console()

class DataPreprocessor:
    def __init__(self):
        """Initialize the data preprocessor with database connection"""
        self.engine = create_engine('postgresql://raguser:secure_password_here@localhost:5432/rag_db')
        self.excel_path = Path('data/SAKES AI Database v2.xlsx')
        self.metadata = {}
        self.all_urls = []
        
        # Check if Excel file exists
        if not self.excel_path.exists():
            console.print(f"[red]Error: Excel file not found at {self.excel_path}[/red]")
            console.print("[yellow]Please ensure 'SAKES AI Database v2.xlsx' is in the data/ directory[/yellow]")
            sys.exit(1)
        
        console.print(f"[green]✓ Found Excel file: {self.excel_path}[/green]")
        
    def clean_column_name(self, col_name):
        """Clean column names for PostgreSQL compatibility"""
        # Convert to string, lowercase, replace spaces with underscores
        cleaned = str(col_name).lower().strip()
        cleaned = re.sub(r'[^a-z0-9_]', '_', cleaned)
        cleaned = re.sub(r'_+', '_', cleaned)
        cleaned = cleaned.strip('_')
        
        # Ensure it doesn't start with a number
        if cleaned and cleaned[0].isdigit():
            cleaned = 'col_' + cleaned
            
        return cleaned or 'unnamed_column'
    
    def load_and_inspect(self):
        """Load Excel and examine all sheets"""
        console.print("\n[bold cyan]Loading Excel file and inspecting sheets...[/bold cyan]")
        
        try:
            xl = pd.ExcelFile(self.excel_path)
            console.print(f"[green]✓ Successfully opened Excel file[/green]")
            console.print(f"[cyan]Found {len(xl.sheet_names)} sheets[/cyan]")
            
            # Create a summary table
            summary_table = Table(title="Excel Sheets Overview", show_header=True)
            summary_table.add_column("Sheet Name", style="cyan")
            summary_table.add_column("Rows", style="yellow")
            summary_table.add_column("Columns", style="yellow")
            summary_table.add_column("URL Columns", style="green")
            summary_table.add_column("Total URLs", style="magenta")
            
            sheet_info = {}
            
            for sheet_name in track(xl.sheet_names, description="Processing sheets..."):
                console.print(f"\n[bold]Processing sheet: {sheet_name}[/bold]")
                
                # Read the sheet
                df = xl.parse(sheet_name)
                
                # Skip empty sheets
                if df.empty:
                    console.print(f"[yellow]  ⚠ Sheet '{sheet_name}' is empty, skipping...[/yellow]")
                    continue
                
                # Clean column names
                original_columns = df.columns.tolist()
                df.columns = [self.clean_column_name(col) for col in df.columns]
                
                # Create column mapping for reference
                column_mapping = dict(zip(original_columns, df.columns))
                
                # Handle missing values
                df = df.fillna('')
                
                # Convert all columns to string for consistency
                for col in df.columns:
                    df[col] = df[col].astype(str)
                
                # Find URL columns
                url_columns = []
                for col in df.columns:
                    # Check if column name suggests URLs
                    if any(keyword in col.lower() for keyword in ['url', 'link', 'website', 'site']):
                        url_columns.append(col)
                    # Also check if column contains URLs
                    elif df[col].str.contains(r'https?://', case=False, regex=True).any():
                        url_columns.append(col)
                
                # Count total URLs in this sheet
                total_urls = 0
                for col in url_columns:
                    url_count = df[col].str.contains(r'^https?://', case=False, regex=True).sum()
                    total_urls += url_count
                
                # Store sheet information
                sheet_info[sheet_name] = {
                    'shape': df.shape,
                    'columns': list(df.columns),
                    'original_columns': original_columns,
                    'column_mapping': column_mapping,
                    'url_columns': url_columns,
                    'total_urls': total_urls,
                    'sample_data': df.head(3).to_dict() if not df.empty else {}
                }
                
                # Clean table name for PostgreSQL
                table_name = self.clean_column_name(sheet_name)
                
                # Save to PostgreSQL
                try:
                    df.to_sql(
                        table_name, 
                        self.engine, 
                        if_exists='replace', 
                        index=True, 
                        index_label='row_id'
                    )
                    console.print(f"[green]  ✓ Saved to PostgreSQL table: {table_name}[/green]")
                    
                    # Add to summary table
                    summary_table.add_row(
                        sheet_name,
                        str(df.shape[0]),
                        str(df.shape[1]),
                        str(len(url_columns)),
                        str(total_urls)
                    )
                    
                except Exception as e:
                    console.print(f"[red]  ✗ Error saving sheet '{sheet_name}': {str(e)}[/red]")
            
            # Display summary
            console.print("\n")
            console.print(summary_table)
            
            self.metadata = sheet_info
            return sheet_info
            
        except Exception as e:
            console.print(f"[red]Error loading Excel file: {str(e)}[/red]")
            raise

    def extract_all_urls(self):
        """Extract all URLs from all sheets"""
        console.print("\n[bold cyan]Extracting URLs from all sheets...[/bold cyan]")
        
        try:
            xl = pd.ExcelFile(self.excel_path)
            all_urls = []
            
            for sheet_name in xl.sheet_names:
                df = xl.parse(sheet_name)
                
                if df.empty:
                    continue
                
                # Clean column names
                df.columns = [self.clean_column_name(col) for col in df.columns]
                
                # Convert all to string
                for col in df.columns:
                    df[col] = df[col].astype(str)
                
                # Look for URLs in all columns
                for col in df.columns:
                    # Find cells that contain URLs
                    mask = df[col].str.contains(r'https?://', case=False, regex=True, na=False)
                    urls_in_col = df.loc[mask, col]
                    
                    for idx, cell_value in urls_in_col.items():
                        # Extract all URLs from the cell (there might be multiple)
                        url_pattern = r'(https?://[^\s<>"{}|\\^`\[\]]+)'
                        found_urls = re.findall(url_pattern, cell_value)
                        
                        for url in found_urls:
                            # Clean the URL
                            url = url.strip().rstrip('.,;:)')
                            if url:
                                all_urls.append({
                                    'url': url,
                                    'source_sheet': sheet_name,
                                    'source_column': col,
                                    'row_index': idx
                                })
            
            # Create DataFrame and remove duplicates
            if all_urls:
                urls_df = pd.DataFrame(all_urls)
                
                # Remove duplicate URLs, keeping first occurrence
                urls_df = urls_df.drop_duplicates(subset=['url'], keep='first')
                
                # Add metadata
                urls_df['extracted_at'] = datetime.now()
                urls_df['status'] = 'pending'
                urls_df['scraped'] = False
                
                # Save to database
                urls_df.to_sql(
                    'urls_to_scrape', 
                    self.engine, 
                    if_exists='replace', 
                    index=True,
                    index_label='url_id'
                )
                
                console.print(f"[green]✓ Found {len(urls_df)} unique URLs[/green]")
                
                # Show sample URLs
                sample_table = Table(title="Sample URLs Found", show_header=True)
                sample_table.add_column("URL", style="cyan", max_width=50)
                sample_table.add_column("Source Sheet", style="yellow")
                sample_table.add_column("Column", style="green")
                
                for _, row in urls_df.head(10).iterrows():
                    sample_table.add_row(
                        row['url'][:50] + "..." if len(row['url']) > 50 else row['url'],
                        row['source_sheet'],
                        row['source_column']
                    )
                
                console.print("\n")
                console.print(sample_table)
                
                self.all_urls = urls_df
                return urls_df
                
            else:
                console.print("[yellow]No URLs found in the Excel file[/yellow]")
                return pd.DataFrame()
                
        except Exception as e:
            console.print(f"[red]Error extracting URLs: {str(e)}[/red]")
            raise
    
    def create_metadata_tables(self):
        """Create metadata tables for tracking"""
        console.print("\n[bold cyan]Creating metadata tables...[/bold cyan]")
        
        try:
            with self.engine.connect() as conn:
                # Create preprocessing metadata table
                conn.execute(text("""
                    CREATE TABLE IF NOT EXISTS preprocessing_metadata (
                        id SERIAL PRIMARY KEY,
                        run_date TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                        sheets_processed INTEGER,
                        total_rows INTEGER,
                        total_urls INTEGER,
                        metadata JSONB
                    )
                """))
                
                # Create sheet mapping table
                conn.execute(text("""
                    CREATE TABLE IF NOT EXISTS sheet_mapping (
                        sheet_name TEXT PRIMARY KEY,
                        table_name TEXT,
                        row_count INTEGER,
                        column_count INTEGER,
                        url_columns TEXT[],
                        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                    )
                """))
                
                conn.commit()
                
            console.print("[green]✓ Metadata tables created[/green]")
            
        except Exception as e:
            console.print(f"[red]Error creating metadata tables: {str(e)}[/red]")
    
    def save_metadata(self):
        """Save metadata to JSON file and database"""
        console.print("\n[bold cyan]Saving metadata...[/bold cyan]")
        
        # Save to JSON file
        metadata_file = Path('data/sheet_metadata.json')
        with open(metadata_file, 'w') as f:
            # Convert numpy types to native Python types for JSON serialization
            clean_metadata = {}
            for sheet, info in self.metadata.items():
                clean_info = {
                    'shape': list(info['shape']),
                    'columns': info['columns'],
                    'original_columns': info['original_columns'],
                    'url_columns': info['url_columns'],
                    'total_urls': int(info['total_urls'])
                }
                clean_metadata[sheet] = clean_info
            
            json.dump(clean_metadata, f, indent=2)
        
        console.print(f"[green]✓ Metadata saved to {metadata_file}[/green]")
        
        # Save summary to database
        try:
            total_rows = sum(info['shape'][0] for info in self.metadata.values())
            total_urls = len(self.all_urls) if isinstance(self.all_urls, pd.DataFrame) else 0
            
            with self.engine.connect() as conn:
                conn.execute(text("""
                    INSERT INTO preprocessing_metadata 
                    (sheets_processed, total_rows, total_urls, metadata)
                    VALUES (:sheets, :rows, :urls, :metadata)
                """), {
                    'sheets': len(self.metadata),
                    'rows': total_rows,
                    'urls': total_urls,
                    'metadata': json.dumps(clean_metadata)
                })
                
                # Save sheet mapping
                for sheet_name, info in self.metadata.items():
                    table_name = self.clean_column_name(sheet_name)
                    conn.execute(text("""
                        INSERT INTO sheet_mapping 
                        (sheet_name, table_name, row_count, column_count, url_columns)
                        VALUES (:sheet, :table, :rows, :cols, :urls)
                        ON CONFLICT (sheet_name) 
                        DO UPDATE SET 
                            table_name = EXCLUDED.table_name,
                            row_count = EXCLUDED.row_count,
                            column_count = EXCLUDED.column_count,
                            url_columns = EXCLUDED.url_columns
                    """), {
                        'sheet': sheet_name,
                        'table': table_name,
                        'rows': info['shape'][0],
                        'cols': info['shape'][1],
                        'urls': info['url_columns']
                    })
                
                conn.commit()
                
            console.print("[green]✓ Metadata saved to database[/green]")
            
        except Exception as e:
            console.print(f"[red]Error saving to database: {str(e)}[/red]")
    
    def generate_summary_report(self):
        """Generate a summary report of preprocessing"""
        console.print("\n" + "="*60)
        console.print("[bold magenta]PREPROCESSING COMPLETE[/bold magenta]")
        console.print("="*60)
        
        total_sheets = len(self.metadata)
        total_rows = sum(info['shape'][0] for info in self.metadata.values())
        total_columns = sum(info['shape'][1] for info in self.metadata.values())
        total_urls = len(self.all_urls) if isinstance(self.all_urls, pd.DataFrame) else 0
        
        summary = Table(show_header=False, box=None)
        summary.add_column("Metric", style="cyan")
        summary.add_column("Value", style="yellow")
        
        summary.add_row("📊 Sheets Processed", str(total_sheets))
        summary.add_row("📝 Total Rows", f"{total_rows:,}")
        summary.add_row("📋 Total Columns", str(total_columns))
        summary.add_row("🔗 Unique URLs Found", f"{total_urls:,}")
        summary.add_row("💾 Database", "rag_db")
        summary.add_row("📁 Metadata File", "data/sheet_metadata.json")
        
        console.print(summary)
        
        console.print("\n[bold green]Next Steps:[/bold green]")
        console.print("1. Run URL scraping with Puppeteer MCP")
        console.print("2. Create vector embeddings for content")
        console.print("3. Build knowledge graph from relationships")
        console.print("4. Initialize RAG pipeline")

def main():
    """Main execution function"""
    console.print(Panel.fit(
        "[bold cyan]RAG System Data Preprocessing Pipeline[/bold cyan]\n"
        "Loading Excel data into PostgreSQL for RAG implementation",
        border_style="cyan"
    ))
    
    try:
        processor = DataPreprocessor()
        
        # Create metadata tables
        processor.create_metadata_tables()
        
        # Load and inspect all sheets
        sheet_info = processor.load_and_inspect()
        
        # Extract all URLs
        urls = processor.extract_all_urls()
        
        # Save metadata
        processor.save_metadata()
        
        # Generate summary report
        processor.generate_summary_report()
        
        return 0
        
    except Exception as e:
        console.print(f"\n[red]Error during preprocessing: {str(e)}[/red]")
        import traceback
        console.print(traceback.format_exc())
        return 1

if __name__ == "__main__":
    from rich.panel import Panel
    sys.exit(main())
