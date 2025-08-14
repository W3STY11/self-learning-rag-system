#!/usr/bin/env python3
"""
RAG System Data Preprocessing Pipeline - Fixed Version
Loads Excel data into PostgreSQL, cleans data, and extracts URLs
"""

import pandas as pd
import json
from pathlib import Path
import psycopg2
from sqlalchemy import create_engine, text, MetaData, Table, Column, Integer, String, DateTime
import numpy as np
from datetime import datetime
from rich.console import Console
from rich.table import Table as RichTable
from rich.progress import track
from rich import print as rprint
import re
from typing import Dict, List, Tuple
import sys
import warnings

# Suppress warnings
warnings.filterwarnings('ignore')

console = Console()

class DataPreprocessor:
    def __init__(self):
        """Initialize the data preprocessor with database connection"""
        self.db_url = 'postgresql://raguser:secure_password_here@localhost:5432/rag_db'
        self.excel_path = Path('data/SAKES AI Database v2.xlsx')
        self.metadata = {}
        self.all_urls = []
        self.processed_sheets = 0
        self.failed_sheets = 0
        
        # Check if Excel file exists
        if not self.excel_path.exists():
            console.print(f"[red]Error: Excel file not found at {self.excel_path}[/red]")
            console.print("[yellow]Please ensure 'SAKES AI Database v2.xlsx' is in the data/ directory[/yellow]")
            sys.exit(1)
        
        console.print(f"[green]✓ Found Excel file: {self.excel_path}[/green]")
        
        # Test database connection
        try:
            self.engine = create_engine(self.db_url)
            with self.engine.connect() as conn:
                conn.execute(text("SELECT 1"))
            console.print("[green]✓ Database connection successful[/green]")
        except Exception as e:
            console.print(f"[red]Database connection failed: {str(e)}[/red]")
            sys.exit(1)
        
    def clean_column_name(self, col_name):
        """Clean column names for PostgreSQL compatibility"""
        if pd.isna(col_name) or col_name == '':
            return 'unnamed_column'
            
        # Convert to string, lowercase, replace spaces with underscores
        cleaned = str(col_name).lower().strip()
        cleaned = re.sub(r'[^a-z0-9_]', '_', cleaned)
        cleaned = re.sub(r'_+', '_', cleaned)
        cleaned = cleaned.strip('_')
        
        # Ensure it doesn't start with a number
        if cleaned and cleaned[0].isdigit():
            cleaned = 'col_' + cleaned
            
        return cleaned or 'unnamed_column'
    
    def clean_table_name(self, sheet_name):
        """Clean sheet names for PostgreSQL table names"""
        cleaned = str(sheet_name).lower().strip()
        cleaned = re.sub(r'[^a-z0-9_]', '_', cleaned)
        cleaned = re.sub(r'_+', '_', cleaned)
        cleaned = cleaned.strip('_')
        
        if cleaned and cleaned[0].isdigit():
            cleaned = 'sheet_' + cleaned
            
        return cleaned or 'unnamed_sheet'
    
    def identify_url_columns(self, df):
        """Identify columns that likely contain URLs"""
        url_columns = []
        url_keywords = ['url', 'link', 'website', 'site', 'href']
        
        for col in df.columns:
            col_lower = str(col).lower()
            if any(keyword in col_lower for keyword in url_keywords):
                url_columns.append(col)
                continue
            # Also check if column contains URLs
            try:
                if df[col].astype(str).str.contains(r'https?://', case=False, regex=True, na=False).any():
                    url_columns.append(col)
            except:
                pass
        
        return url_columns
    
    def extract_urls_from_column(self, series, sheet_name, col_name):
        """Extract URLs from a pandas Series"""
        urls = []
        url_pattern = r'(https?://[^\s<>"{}|\\^`\[\]]+)'
        
        for idx, cell_value in series.items():
            if pd.notna(cell_value):
                cell_str = str(cell_value)
                found_urls = re.findall(url_pattern, cell_str)
                
                for url in found_urls:
                    # Clean the URL
                    url = url.strip().rstrip('.,;:)')
                    if url and len(url) > 10:  # Basic validation
                        urls.append({
                            'url': url,
                            'source_sheet': sheet_name,
                            'source_column': col_name,
                            'row_index': idx,
                            'extracted_at': datetime.now().isoformat()
                        })
        
        return urls
    
    def load_and_process_sheets(self):
        """Load Excel and process all sheets"""
        console.print("\n[bold cyan]Loading Excel file and processing sheets...[/bold cyan]")
        
        try:
            xl = pd.ExcelFile(self.excel_path)
            console.print(f"[green]✓ Successfully opened Excel file[/green]")
            console.print(f"[cyan]Found {len(xl.sheet_names)} sheets[/cyan]")
            
            # Create summary table
            summary_table = RichTable(title="Sheet Processing Results", show_header=True)
            summary_table.add_column("Sheet Name", style="cyan", max_width=30)
            summary_table.add_column("Status", style="yellow")
            summary_table.add_column("Rows", style="yellow")
            summary_table.add_column("Columns", style="yellow")
            summary_table.add_column("URL Columns", style="green")
            summary_table.add_column("URLs Found", style="magenta")
            
            total_rows = 0
            total_urls = 0
            
            for i, sheet_name in enumerate(xl.sheet_names, 1):
                console.print(f"\n[bold][{i}/{len(xl.sheet_names)}] Processing: {sheet_name}[/bold]")
                
                try:
                    # Read the sheet
                    df = xl.parse(sheet_name)
                    
                    # Skip empty sheets
                    if df.empty:
                        console.print(f"[yellow]  ⚠ Sheet '{sheet_name}' is empty, skipping...[/yellow]")
                        summary_table.add_row(sheet_name, "⚠ Empty", "0", "0", "0", "0")
                        continue
                    
                    # Clean column names
                    original_columns = df.columns.tolist()
                    df.columns = [self.clean_column_name(col) for col in df.columns]
                    
                    # Handle duplicate columns
                    if df.columns.duplicated().any():
                        df.columns = pd.io.common.dedup_names(df.columns, is_potential_multiindex=False)
                    
                    # Clean table name
                    table_name = self.clean_table_name(sheet_name)
                    
                    # Fill NaN values
                    df = df.fillna('')
                    
                    # Convert to strings for consistency
                    for col in df.columns:
                        df[col] = df[col].astype(str)
                    
                    # Find URL columns using original column names for better detection
                    original_df = xl.parse(sheet_name)
                    url_columns_original = self.identify_url_columns(original_df)
                    url_columns_clean = [self.clean_column_name(col) for col in url_columns_original]
                    
                    # Extract URLs
                    sheet_urls = []
                    for orig_col, clean_col in zip(url_columns_original, url_columns_clean):
                        if clean_col in df.columns:
                            urls = self.extract_urls_from_column(df[clean_col], sheet_name, orig_col)
                            sheet_urls.extend(urls)
                    
                    self.all_urls.extend(sheet_urls)
                    
                    # Save to PostgreSQL using connection string
                    try:
                        df.to_sql(
                            table_name, 
                            self.db_url,  # Use connection string directly
                            if_exists='replace', 
                            index=True, 
                            index_label='row_id',
                            method='multi'
                        )
                        
                        console.print(f"[green]  ✓ Saved to table: {table_name}[/green]")
                        status = "✅ Success"
                        self.processed_sheets += 1
                        
                    except Exception as save_error:
                        console.print(f"[red]  ✗ Error saving to database: {str(save_error)}[/red]")
                        status = "❌ DB Error"
                        self.failed_sheets += 1
                    
                    # Store metadata
                    self.metadata[sheet_name] = {
                        'table_name': table_name,
                        'original_columns': original_columns,
                        'cleaned_columns': df.columns.tolist(),
                        'shape': df.shape,
                        'url_columns': url_columns_original,
                        'urls_found': len(sheet_urls),
                        'status': 'success' if 'Success' in status else 'failed'
                    }
                    
                    # Add to summary
                    summary_table.add_row(
                        sheet_name[:30],
                        status,
                        str(df.shape[0]),
                        str(df.shape[1]),
                        str(len(url_columns_original)),
                        str(len(sheet_urls))
                    )
                    
                    total_rows += df.shape[0]
                    total_urls += len(sheet_urls)
                    
                except Exception as e:
                    console.print(f"[red]  ✗ Error processing sheet: {str(e)}[/red]")
                    summary_table.add_row(sheet_name[:30], "❌ Error", "0", "0", "0", "0")
                    self.failed_sheets += 1
                    
                    self.metadata[sheet_name] = {
                        'status': 'failed',
                        'error': str(e)
                    }
            
            # Display summary
            console.print("\n")
            console.print(summary_table)
            
            console.print(f"\n[bold green]SUMMARY:[/bold green]")
            console.print(f"✅ Successfully processed: {self.processed_sheets} sheets")
            console.print(f"❌ Failed: {self.failed_sheets} sheets") 
            console.print(f"📊 Total rows loaded: {total_rows:,}")
            console.print(f"🔗 Total URLs found: {total_urls:,}")
            
            return True
            
        except Exception as e:
            console.print(f"[red]Critical error: {str(e)}[/red]")
            return False
    
    def create_urls_table(self):
        """Create consolidated URLs table"""
        console.print("\n[bold cyan]Creating URLs table...[/bold cyan]")
        
        if not self.all_urls:
            console.print("[yellow]No URLs found to save[/yellow]")
            return
        
        try:
            # Create DataFrame from URLs
            urls_df = pd.DataFrame(self.all_urls)
            
            # Remove duplicates based on URL
            original_count = len(urls_df)
            urls_df = urls_df.drop_duplicates(subset=['url'], keep='first')
            unique_count = len(urls_df)
            
            console.print(f"Found {original_count} total URLs, {unique_count} unique")
            
            # Add metadata columns
            urls_df['scraped_at'] = None
            urls_df['scrape_status'] = 'pending'
            urls_df['content_hash'] = None
            urls_df['error_message'] = None
            urls_df['created_at'] = datetime.now()
            
            # Save to database
            urls_df.to_sql(
                'urls_to_scrape',
                self.db_url,
                if_exists='replace',
                index=True,
                index_label='url_id',
                method='multi'
            )
            
            console.print(f"[green]✅ Created urls_to_scrape table with {unique_count} URLs[/green]")
            
            # Show sample URLs
            if len(urls_df) > 0:
                sample_table = RichTable(title="Sample URLs Found", show_header=True)
                sample_table.add_column("URL", style="cyan", max_width=50)
                sample_table.add_column("Source Sheet", style="yellow", max_width=20)
                sample_table.add_column("Column", style="green", max_width=15)
                
                for _, row in urls_df.head(10).iterrows():
                    sample_table.add_row(
                        row['url'][:50] + "..." if len(row['url']) > 50 else row['url'],
                        row['source_sheet'][:20],
                        row['source_column'][:15]
                    )
                
                console.print("\n")
                console.print(sample_table)
            
        except Exception as e:
            console.print(f"[red]Error creating URLs table: {str(e)}[/red]")
    
    def save_metadata(self):
        """Save metadata to JSON file"""
        console.print("\n[bold cyan]Saving metadata...[/bold cyan]")
        
        # Create data directory if it doesn't exist
        Path('data').mkdir(exist_ok=True)
        
        # Prepare metadata for JSON serialization
        clean_metadata = {}
        for sheet, info in self.metadata.items():
            if 'shape' in info:
                clean_info = {
                    'table_name': info.get('table_name', ''),
                    'original_columns': info.get('original_columns', []),
                    'cleaned_columns': info.get('cleaned_columns', []),
                    'rows': info['shape'][0],
                    'columns': info['shape'][1],
                    'url_columns': info.get('url_columns', []),
                    'urls_found': info.get('urls_found', 0),
                    'status': info.get('status', 'unknown')
                }
            else:
                clean_info = info
            clean_metadata[sheet] = clean_info
        
        # Add summary
        summary = {
            'processing_summary': {
                'total_sheets': len(self.metadata),
                'processed_sheets': self.processed_sheets,
                'failed_sheets': self.failed_sheets,
                'total_urls_found': len(self.all_urls),
                'unique_urls': len(set(url['url'] for url in self.all_urls)),
                'processed_at': datetime.now().isoformat()
            },
            'sheets': clean_metadata
        }
        
        # Save to JSON
        metadata_file = Path('data/sheet_metadata.json')
        with open(metadata_file, 'w', encoding='utf-8') as f:
            json.dump(summary, f, indent=2, ensure_ascii=False)
        
        console.print(f"[green]✅ Metadata saved to {metadata_file}[/green]")

def main():
    """Main execution function"""
    console.print("[bold cyan]═══════════════════════════════════════════════════════════════[/bold cyan]")
    console.print("[bold cyan]              RAG System Data Preprocessing Pipeline            [/bold cyan]")
    console.print("[bold cyan]═══════════════════════════════════════════════════════════════[/bold cyan]")
    
    try:
        processor = DataPreprocessor()
        
        # Process all sheets
        success = processor.load_and_process_sheets()
        
        if success:
            # Create URLs table
            processor.create_urls_table()
            
            # Save metadata
            processor.save_metadata()
            
            console.print("\n[bold green]🎉 PREPROCESSING COMPLETE! 🎉[/bold green]")
            console.print("\n[bold cyan]Next Steps:[/bold cyan]")
            console.print("1. 🕷️  Scrape URLs with Puppeteer MCP")
            console.print("2. 🧠 Create vector embeddings")
            console.print("3. 🔗 Build knowledge graph")
            console.print("4. ⚡ Initialize RAG pipeline")
        
        return 0 if success else 1
        
    except Exception as e:
        console.print(f"\n[red]💥 Critical error: {str(e)}[/red]")
        import traceback
        console.print(traceback.format_exc())
        return 1

if __name__ == "__main__":
    sys.exit(main())