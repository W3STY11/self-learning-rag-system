#!/usr/bin/env python3
"""
RAG System Data Preprocessing Pipeline - Using MCP PostgreSQL
Loads Excel data into PostgreSQL using MCP, cleans data, and extracts URLs
"""

import pandas as pd
import json
from pathlib import Path
import numpy as np
from datetime import datetime
from rich.console import Console
from rich.table import Table as RichTable
from rich.progress import track
import re
from typing import Dict, List, Tuple
import sys
import warnings

# Suppress warnings
warnings.filterwarnings('ignore')

console = Console()

class DataPreprocessorMCP:
    def __init__(self):
        """Initialize the data preprocessor"""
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
    
    def get_postgres_type(self, series):
        """Determine PostgreSQL data type for a pandas Series"""
        if series.empty or series.isna().all():
            return 'TEXT'
        
        # For simplicity, use TEXT for most data since we're converting everything to strings
        max_length = series.astype(str).str.len().max()
        if pd.isna(max_length) or max_length <= 255:
            return 'VARCHAR(1000)'  # Buffer for safety
        else:
            return 'TEXT'
    
    def load_and_analyze_sheets(self):
        """Load Excel and analyze all sheets without saving to DB yet"""
        console.print("\n[bold cyan]Loading Excel file and analyzing sheets...[/bold cyan]")
        
        try:
            xl = pd.ExcelFile(self.excel_path)
            console.print(f"[green]✓ Successfully opened Excel file[/green]")
            console.print(f"[cyan]Found {len(xl.sheet_names)} sheets[/cyan]")
            
            # Create summary table
            summary_table = RichTable(title="Sheet Analysis Results", show_header=True)
            summary_table.add_column("Sheet Name", style="cyan", max_width=30)
            summary_table.add_column("Rows", style="yellow")
            summary_table.add_column("Columns", style="yellow")
            summary_table.add_column("URL Columns", style="green")
            summary_table.add_column("URLs Found", style="magenta")
            summary_table.add_column("Status", style="white")
            
            total_rows = 0
            total_urls = 0
            
            for i, sheet_name in enumerate(xl.sheet_names, 1):
                console.print(f"\n[bold][{i}/{len(xl.sheet_names)}] Analyzing: {sheet_name}[/bold]")
                
                try:
                    # Read the sheet
                    df = xl.parse(sheet_name)
                    
                    # Skip empty sheets
                    if df.empty:
                        console.print(f"[yellow]  ⚠ Sheet '{sheet_name}' is empty, skipping...[/yellow]")
                        summary_table.add_row(sheet_name[:30], "0", "0", "0", "0", "⚠ Empty")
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
                    
                    # Store metadata for later DB creation
                    self.metadata[sheet_name] = {
                        'table_name': table_name,
                        'original_columns': original_columns,
                        'cleaned_columns': df.columns.tolist(),
                        'shape': df.shape,
                        'url_columns': url_columns_original,
                        'urls_found': len(sheet_urls),
                        'status': 'analyzed',
                        'dataframe': df  # Store for later use
                    }
                    
                    # Add to summary
                    summary_table.add_row(
                        sheet_name[:30],
                        str(df.shape[0]),
                        str(df.shape[1]),
                        str(len(url_columns_original)),
                        str(len(sheet_urls)),
                        "✅ Analyzed"
                    )
                    
                    total_rows += df.shape[0]
                    total_urls += len(sheet_urls)
                    self.processed_sheets += 1
                    
                except Exception as e:
                    console.print(f"[red]  ✗ Error analyzing sheet: {str(e)}[/red]")
                    summary_table.add_row(sheet_name[:30], "0", "0", "0", "0", "❌ Error")
                    self.failed_sheets += 1
                    
                    self.metadata[sheet_name] = {
                        'status': 'failed',
                        'error': str(e)
                    }
            
            # Display summary
            console.print("\n")
            console.print(summary_table)
            
            console.print(f"\n[bold green]ANALYSIS SUMMARY:[/bold green]")
            console.print(f"✅ Successfully analyzed: {self.processed_sheets} sheets")
            console.print(f"❌ Failed to analyze: {self.failed_sheets} sheets") 
            console.print(f"📊 Total rows found: {total_rows:,}")
            console.print(f"🔗 Total URLs found: {total_urls:,}")
            
            return True
            
        except Exception as e:
            console.print(f"[red]Critical error: {str(e)}[/red]")
            return False
    
    def save_urls_to_json(self):
        """Save URLs to JSON file for later MCP processing"""
        console.print("\n[bold cyan]Saving URLs to JSON...[/bold cyan]")
        
        if not self.all_urls:
            console.print("[yellow]No URLs found to save[/yellow]")
            return
        
        try:
            # Remove duplicates based on URL
            unique_urls = {}
            for url_data in self.all_urls:
                url = url_data['url']
                if url not in unique_urls:
                    unique_urls[url] = url_data
            
            urls_list = list(unique_urls.values())
            
            console.print(f"Found {len(self.all_urls)} total URLs, {len(urls_list)} unique")
            
            # Prepare URLs data
            urls_data = {
                'metadata': {
                    'total_urls': len(self.all_urls),
                    'unique_urls': len(urls_list),
                    'extracted_at': datetime.now().isoformat(),
                    'source_file': str(self.excel_path)
                },
                'urls': urls_list
            }
            
            # Create data directory if it doesn't exist
            Path('data').mkdir(exist_ok=True)
            
            # Save to JSON
            urls_file = Path('data/extracted_urls.json')
            with open(urls_file, 'w', encoding='utf-8') as f:
                json.dump(urls_data, f, indent=2, ensure_ascii=False)
            
            console.print(f"[green]✅ URLs saved to {urls_file}[/green]")
            
            # Show sample URLs
            if len(urls_list) > 0:
                sample_table = RichTable(title="Sample URLs Found", show_header=True)
                sample_table.add_column("URL", style="cyan", max_width=50)
                sample_table.add_column("Source Sheet", style="yellow", max_width=20)
                sample_table.add_column("Column", style="green", max_width=15)
                
                for url_data in urls_list[:10]:
                    sample_table.add_row(
                        url_data['url'][:50] + "..." if len(url_data['url']) > 50 else url_data['url'],
                        url_data['source_sheet'][:20],
                        url_data['source_column'][:15]
                    )
                
                console.print("\n")
                console.print(sample_table)
            
        except Exception as e:
            console.print(f"[red]Error saving URLs: {str(e)}[/red]")
    
    def save_sheet_data_to_json(self):
        """Save sheet data to JSON files for later MCP processing"""
        console.print("\n[bold cyan]Saving sheet data to JSON...[/bold cyan]")
        
        # Create data directory
        data_dir = Path('data/sheets_json')
        data_dir.mkdir(exist_ok=True)
        
        saved_count = 0
        
        for sheet_name, info in self.metadata.items():
            if info.get('status') == 'analyzed' and 'dataframe' in info:
                try:
                    df = info['dataframe']
                    table_name = info['table_name']
                    
                    # Convert DataFrame to records
                    records = df.to_dict('records')
                    
                    # Prepare sheet data
                    sheet_data = {
                        'metadata': {
                            'original_sheet_name': sheet_name,
                            'table_name': table_name,
                            'rows': info['shape'][0],
                            'columns': info['shape'][1],
                            'original_columns': info['original_columns'],
                            'cleaned_columns': info['cleaned_columns'],
                            'url_columns': info['url_columns'],
                            'urls_found': info['urls_found']
                        },
                        'data': records
                    }
                    
                    # Save to JSON file
                    filename = f"{table_name}.json"
                    filepath = data_dir / filename
                    
                    with open(filepath, 'w', encoding='utf-8') as f:
                        json.dump(sheet_data, f, indent=2, ensure_ascii=False)
                    
                    console.print(f"[green]  ✓ Saved {sheet_name} -> {filename}[/green]")
                    saved_count += 1
                    
                    # Remove dataframe from metadata to save memory
                    del info['dataframe']
                    
                except Exception as e:
                    console.print(f"[red]  ✗ Error saving {sheet_name}: {str(e)}[/red]")
        
        console.print(f"[green]✅ Saved {saved_count} sheets to JSON files[/green]")
    
    def save_metadata(self):
        """Save metadata to JSON file"""
        console.print("\n[bold cyan]Saving metadata...[/bold cyan]")
        
        # Create data directory if it doesn't exist
        Path('data').mkdir(exist_ok=True)
        
        # Prepare metadata for JSON serialization
        clean_metadata = {}
        for sheet, info in self.metadata.items():
            # Remove dataframe if it exists
            clean_info = {k: v for k, v in info.items() if k != 'dataframe'}
            
            if 'shape' in clean_info:
                clean_info['rows'] = clean_info['shape'][0]
                clean_info['columns'] = clean_info['shape'][1]
                del clean_info['shape']
            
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
        metadata_file = Path('data/preprocessing_metadata.json')
        with open(metadata_file, 'w', encoding='utf-8') as f:
            json.dump(summary, f, indent=2, ensure_ascii=False)
        
        console.print(f"[green]✅ Metadata saved to {metadata_file}[/green]")

def main():
    """Main execution function"""
    console.print("[bold cyan]═══════════════════════════════════════════════════════════════[/bold cyan]")
    console.print("[bold cyan]              RAG System Data Preprocessing (MCP)               [/bold cyan]")
    console.print("[bold cyan]═══════════════════════════════════════════════════════════════[/bold cyan]")
    
    try:
        processor = DataPreprocessorMCP()
        
        # Analyze all sheets
        success = processor.load_and_analyze_sheets()
        
        if success:
            # Save URLs to JSON
            processor.save_urls_to_json()
            
            # Save sheet data to JSON files
            processor.save_sheet_data_to_json()
            
            # Save metadata
            processor.save_metadata()
            
            console.print("\n[bold green]🎉 PREPROCESSING COMPLETE! 🎉[/bold green]")
            console.print("\n[bold cyan]Files Created:[/bold cyan]")
            console.print("📄 data/extracted_urls.json - All URLs for scraping")
            console.print("📁 data/sheets_json/ - Individual sheet data")
            console.print("📊 data/preprocessing_metadata.json - Processing metadata")
            
            console.print("\n[bold cyan]Next Steps:[/bold cyan]")
            console.print("1. 💾 Load data to PostgreSQL using MCP")
            console.print("2. 🕷️  Scrape URLs with Puppeteer MCP")
            console.print("3. 🧠 Create vector embeddings")
            console.print("4. 🔗 Build knowledge graph")
        
        return 0 if success else 1
        
    except Exception as e:
        console.print(f"\n[red]💥 Critical error: {str(e)}[/red]")
        import traceback
        console.print(traceback.format_exc())
        return 1

if __name__ == "__main__":
    sys.exit(main())