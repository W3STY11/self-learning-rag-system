#!/usr/bin/env python3
"""
Load preprocessed JSON data to PostgreSQL using MCP
Creates tables and loads data for all sheets + URLs
"""

import json
from pathlib import Path
import sys
from rich.console import Console
from rich.table import Table as RichTable
from rich.progress import Progress, SpinnerColumn, TextColumn
from datetime import datetime
import re

console = Console()

class PostgreSQLLoader:
    def __init__(self):
        """Initialize the PostgreSQL loader"""
        self.sheets_dir = Path('data/sheets_json')
        self.urls_file = Path('data/extracted_urls.json')
        self.created_tables = []
        self.failed_tables = []
        
        # Check if required files exist
        if not self.sheets_dir.exists():
            console.print(f"[red]Error: Directory not found: {self.sheets_dir}[/red]")
            console.print("[yellow]Run preprocess_with_mcp.py first[/yellow]")
            sys.exit(1)
            
        if not self.urls_file.exists():
            console.print(f"[red]Error: URLs file not found: {self.urls_file}[/red]")
            console.print("[yellow]Run preprocess_with_mcp.py first[/yellow]")
            sys.exit(1)
    
    def clean_column_name(self, col_name):
        """Clean column names for PostgreSQL compatibility"""
        if not col_name or col_name == '':
            return 'unnamed_column'
        
        # Convert to string, lowercase, replace special chars with underscores
        cleaned = str(col_name).lower().strip()
        cleaned = re.sub(r'[^a-z0-9_]', '_', cleaned)
        cleaned = re.sub(r'_+', '_', cleaned)
        cleaned = cleaned.strip('_')
        
        # Ensure it doesn't start with a number
        if cleaned and cleaned[0].isdigit():
            cleaned = 'col_' + cleaned
            
        return cleaned or 'unnamed_column'
    
    def get_postgres_type(self, value):
        """Determine PostgreSQL data type for a value"""
        if value is None or value == '' or str(value).strip() == '':
            return 'TEXT'
        
        # Check if it's a number
        try:
            if '.' in str(value):
                float(value)
                return 'NUMERIC'
            else:
                int(value)
                return 'INTEGER'
        except:
            pass
        
        # Check string length
        str_val = str(value)
        if len(str_val) <= 500:
            return 'VARCHAR(1000)'  # Buffer for safety
        else:
            return 'TEXT'
    
    def infer_column_types(self, data_rows):
        """Infer column types from data rows"""
        if not data_rows:
            return {}
        
        # Get all column names
        all_columns = set()
        for row in data_rows[:10]:  # Check first 10 rows
            all_columns.update(row.keys())
        
        column_types = {}
        
        for col in all_columns:
            # Collect sample values for this column
            sample_values = []
            for row in data_rows[:20]:  # Check more rows for type inference
                if col in row and row[col] is not None and str(row[col]).strip() != '':
                    sample_values.append(row[col])
            
            if not sample_values:
                column_types[col] = 'TEXT'
                continue
            
            # Try to determine the most appropriate type
            types_found = set()
            for val in sample_values:
                types_found.add(self.get_postgres_type(val))
            
            # Choose the most general type if mixed
            if 'TEXT' in types_found:
                column_types[col] = 'TEXT'
            elif 'VARCHAR(1000)' in types_found:
                column_types[col] = 'VARCHAR(1000)'
            elif 'NUMERIC' in types_found:
                column_types[col] = 'NUMERIC'
            else:
                column_types[col] = 'INTEGER'
        
        return column_types
    
    def create_table_sql(self, table_name, column_types):
        """Generate CREATE TABLE SQL"""
        columns = []
        
        for col_name, col_type in column_types.items():
            clean_col = self.clean_column_name(col_name)
            columns.append(f'    "{clean_col}" {col_type}')
        
        # Add metadata columns
        columns.extend([
            '    "id" SERIAL PRIMARY KEY',
            '    "created_at" TIMESTAMP DEFAULT CURRENT_TIMESTAMP',
            '    "updated_at" TIMESTAMP DEFAULT CURRENT_TIMESTAMP'
        ])
        
        sql = f'''CREATE TABLE IF NOT EXISTS "{table_name}" (
{',\n'.join(columns)}
);'''
        
        return sql
    
    def escape_sql_value(self, value):
        """Escape SQL values for safe insertion"""
        if value is None:
            return 'NULL'
        
        # Convert to string and escape single quotes
        str_val = str(value).replace("'", "''")
        return f"'{str_val}'"
    
    def create_insert_sql(self, table_name, data_rows):
        """Generate INSERT SQL for multiple rows"""
        if not data_rows:
            return ""
        
        # Get all unique columns from all rows
        all_columns = set()
        for row in data_rows:
            all_columns.update(row.keys())
        
        # Clean column names
        clean_columns = [self.clean_column_name(col) for col in sorted(all_columns)]
        
        # Prepare INSERT statement
        columns_sql = ', '.join(f'"{col}"' for col in clean_columns)
        
        # Prepare values for each row
        values_list = []
        for row in data_rows:
            row_values = []
            for col in sorted(all_columns):
                clean_col = self.clean_column_name(col)
                value = row.get(col, '')
                row_values.append(self.escape_sql_value(value))
            values_list.append(f"({', '.join(row_values)})")
        
        # Create INSERT statement
        insert_sql = f'''INSERT INTO "{table_name}" ({columns_sql})
VALUES {', '.join(values_list)};'''
        
        return insert_sql
    
    def load_sheet_data(self, json_file):
        """Load a single sheet's data to PostgreSQL"""
        console.print(f"\n[bold cyan]Loading {json_file.name}...[/bold cyan]")
        
        try:
            # Read JSON file
            with open(json_file, 'r', encoding='utf-8') as f:
                sheet_data = json.load(f)
            
            metadata = sheet_data.get('metadata', {})
            data_rows = sheet_data.get('data', [])
            
            table_name = metadata.get('table_name', json_file.stem)
            original_name = metadata.get('original_sheet_name', json_file.stem)
            
            console.print(f"  Sheet: {original_name}")
            console.print(f"  Table: {table_name}")
            console.print(f"  Rows: {len(data_rows)}")
            
            if not data_rows:
                console.print("[yellow]  ⚠ No data to load, skipping[/yellow]")
                return True
            
            # Infer column types
            column_types = self.infer_column_types(data_rows)
            console.print(f"  Columns: {len(column_types)}")
            
            # Create table
            create_sql = self.create_table_sql(table_name, column_types)
            console.print("  [dim]Creating table...[/dim]")
            
            # Insert data in batches
            batch_size = 100
            total_rows = len(data_rows)
            
            console.print("  [dim]Inserting data...[/dim]")
            
            for i in range(0, total_rows, batch_size):
                batch = data_rows[i:i + batch_size]
                insert_sql = self.create_insert_sql(table_name, batch)
                
                if i == 0:
                    # First batch: drop and create table
                    drop_sql = f'DROP TABLE IF EXISTS "{table_name}" CASCADE;'
                    full_sql = f"{drop_sql}\n{create_sql}\n{insert_sql}"
                else:
                    # Subsequent batches: just insert
                    full_sql = insert_sql
                
                # Note: We'll return these SQLs to be executed via MCP
                if i == 0:  # Store the first batch info
                    return {
                        'table_name': table_name,
                        'original_name': original_name,
                        'total_rows': total_rows,
                        'create_sql': create_sql,
                        'all_data': data_rows,
                        'column_types': column_types
                    }
            
        except Exception as e:
            console.print(f"[red]  ✗ Error loading {json_file.name}: {str(e)}[/red]")
            return None
    
    def load_urls_data(self):
        """Load URLs data to PostgreSQL"""
        console.print(f"\n[bold cyan]Loading URLs data...[/bold cyan]")
        
        try:
            # Read URLs file
            with open(self.urls_file, 'r', encoding='utf-8') as f:
                urls_data = json.load(f)
            
            metadata = urls_data.get('metadata', {})
            urls_list = urls_data.get('urls', [])
            
            console.print(f"  Total URLs: {metadata.get('total_urls', 0)}")
            console.print(f"  Unique URLs: {len(urls_list)}")
            
            if not urls_list:
                console.print("[yellow]  ⚠ No URLs to load[/yellow]")
                return None
            
            # Prepare URLs table schema
            urls_schema = {
                'url': 'TEXT NOT NULL',
                'source_sheet': 'VARCHAR(100)',
                'source_column': 'VARCHAR(100)',
                'row_index': 'INTEGER',
                'extracted_at': 'TIMESTAMP',
                'scraped_at': 'TIMESTAMP',
                'scrape_status': 'VARCHAR(50) DEFAULT \'pending\'',
                'content_hash': 'VARCHAR(64)',
                'content_text': 'TEXT',
                'error_message': 'TEXT'
            }
            
            return {
                'table_name': 'urls_to_scrape',
                'original_name': 'URLs to Scrape',
                'total_rows': len(urls_list),
                'schema': urls_schema,
                'data': urls_list
            }
            
        except Exception as e:
            console.print(f"[red]  ✗ Error loading URLs: {str(e)}[/red]")
            return None
    
    def generate_load_instructions(self):
        """Generate instructions for MCP loading"""
        console.print("[bold cyan]═══════════════════════════════════════════════════════════════[/bold cyan]")
        console.print("[bold cyan]              PostgreSQL MCP Loading Instructions              [/bold cyan]")
        console.print("[bold cyan]═══════════════════════════════════════════════════════════════[/bold cyan]")
        
        # Get all JSON files
        json_files = list(self.sheets_dir.glob('*.json'))
        
        if not json_files:
            console.print("[red]No JSON files found in data/sheets_json/[/red]")
            return
        
        console.print(f"\n[green]Found {len(json_files)} sheet files to load[/green]")
        
        # Analyze each sheet
        sheet_info = []
        for json_file in json_files:
            info = self.load_sheet_data(json_file)
            if info:
                sheet_info.append(info)
        
        # Analyze URLs
        urls_info = self.load_urls_data()
        
        # Create summary table
        summary_table = RichTable(title="Tables to Create", show_header=True)
        summary_table.add_column("Table Name", style="cyan")
        summary_table.add_column("Source", style="yellow")
        summary_table.add_column("Rows", style="green")
        summary_table.add_column("Columns", style="magenta")
        summary_table.add_column("Status", style="white")
        
        total_rows = 0
        
        # Add sheet tables
        for info in sheet_info:
            summary_table.add_row(
                info['table_name'],
                info['original_name'],
                str(info['total_rows']),
                str(len(info['column_types'])),
                "✅ Ready"
            )
            total_rows += info['total_rows']
        
        # Add URLs table
        if urls_info:
            summary_table.add_row(
                urls_info['table_name'],
                urls_info['original_name'],
                str(urls_info['total_rows']),
                str(len(urls_info['schema'])),
                "✅ Ready"
            )
            total_rows += urls_info['total_rows']
        
        console.print("\n")
        console.print(summary_table)
        
        console.print(f"\n[bold green]SUMMARY:[/bold green]")
        console.print(f"📊 Tables to create: {len(sheet_info) + (1 if urls_info else 0)}")
        console.print(f"📝 Total rows to load: {total_rows:,}")
        
        # Save detailed info for the actual loading script
        load_info = {
            'sheets': sheet_info,
            'urls': urls_info,
            'summary': {
                'total_tables': len(sheet_info) + (1 if urls_info else 0),
                'total_rows': total_rows,
                'generated_at': datetime.now().isoformat()
            }
        }
        
        # Save to file for the actual loader to use
        info_file = Path('data/postgres_load_info.json')
        with open(info_file, 'w', encoding='utf-8') as f:
            json.dump(load_info, f, indent=2, ensure_ascii=False, default=str)
        
        console.print(f"\n[cyan]Load info saved to: {info_file}[/cyan]")
        
        return load_info

def main():
    """Main execution function"""
    try:
        loader = PostgreSQLLoader()
        load_info = loader.generate_load_instructions()
        
        console.print("\n[bold yellow]🔄 Ready for MCP loading![/bold yellow]")
        console.print("[bold cyan]Next: Run the MCP loading commands[/bold cyan]")
        
        return 0
        
    except Exception as e:
        console.print(f"\n[red]💥 Error: {str(e)}[/red]")
        import traceback
        console.print(traceback.format_exc())
        return 1

if __name__ == "__main__":
    sys.exit(main())