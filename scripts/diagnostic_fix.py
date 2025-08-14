#!/usr/bin/env python3
"""
Enhanced RAG Data Diagnostic and Fix Script
Thoroughly investigates data issues and fixes URL extraction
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
from rich.panel import Panel
from rich import print as rprint
import re
from typing import Dict, List, Tuple, Any
import sys
import requests
from urllib.parse import urlparse

console = Console()

class DataDiagnostic:
    def __init__(self):
        """Initialize diagnostic tool"""
        self.engine = create_engine('postgresql://raguser:secure_password_here@localhost:5432/rag_db')
        self.excel_path = Path('data/SAKES AI Database v2.xlsx')
        self.issues = []
        self.url_patterns = [
            r'https?://[^\s<>"{}|\\^`\[\]]+',  # Standard URL
            r'www\.[^\s<>"{}|\\^`\[\]]+',       # www without protocol
            r'[a-zA-Z0-9]+\.(com|org|net|edu|gov|io|ai|co|uk)[^\s]*',  # Domain patterns
        ]
        
    def deep_inspect_sheet(self, sheet_name: str, df: pd.DataFrame) -> Dict[str, Any]:
        """Deeply inspect a sheet for issues and hidden URLs"""
        console.print(f"\n[bold cyan]Deep inspection of: {sheet_name}[/bold cyan]")
        
        findings = {
            'sheet_name': sheet_name,
            'rows': len(df),
            'columns': len(df.columns),
            'empty_cells': 0,
            'potential_urls': {},
            'column_analysis': {},
            'issues': []
        }
        
        # Check each column thoroughly
        for col in df.columns:
            col_analysis = {
                'non_empty': 0,
                'unique_values': 0,
                'sample_values': [],
                'has_urls': False,
                'url_count': 0,
                'url_samples': []
            }
            
            # Get non-empty values
            non_empty = df[col].dropna().astype(str)
            non_empty = non_empty[non_empty.str.strip() != '']
            
            col_analysis['non_empty'] = len(non_empty)
            col_analysis['unique_values'] = non_empty.nunique()
            
            if len(non_empty) > 0:
                # Get sample values
                samples = non_empty.head(5).tolist()
                col_analysis['sample_values'] = samples[:3]  # Show first 3
                
                # Check for URLs using multiple patterns
                url_found = False
                all_urls = []
                
                for value in non_empty:
                    value_str = str(value).strip()
                    
                    # Check multiple URL patterns
                    for pattern in self.url_patterns:
                        matches = re.findall(pattern, value_str, re.IGNORECASE)
                        if matches:
                            url_found = True
                            all_urls.extend(matches)
                    
                    # Also check if the value itself looks like a domain
                    if '.' in value_str and len(value_str) < 100:
                        # Could be a domain without protocol
                        if any(ext in value_str.lower() for ext in ['.com', '.org', '.net', '.edu', '.ai', '.io']):
                            if value_str not in all_urls:
                                all_urls.append(value_str)
                                url_found = True
                
                if url_found:
                    col_analysis['has_urls'] = True
                    col_analysis['url_count'] = len(set(all_urls))
                    col_analysis['url_samples'] = list(set(all_urls))[:3]
                    findings['potential_urls'][col] = list(set(all_urls))
            
            findings['column_analysis'][col] = col_analysis
        
        # Special checks for suspicious sheets
        if 'website' in sheet_name.lower() or 'learning' in sheet_name.lower():
            if not findings['potential_urls']:
                findings['issues'].append(f"WARNING: Sheet '{sheet_name}' should contain URLs but none found!")
                self.issues.append(f"Missing URLs in {sheet_name}")
        
        # Count empty cells
        findings['empty_cells'] = df.isna().sum().sum() + (df == '').sum().sum()
        
        return findings
    
    def diagnose_all_sheets(self) -> Dict[str, Any]:
        """Run complete diagnostic on all sheets"""
        console.print("\n[bold magenta]Starting Complete Data Diagnostic[/bold magenta]")
        
        xl = pd.ExcelFile(self.excel_path)
        all_diagnostics = {}
        
        # Summary statistics
        total_urls_found = 0
        sheets_with_issues = []
        
        for sheet_name in xl.sheet_names:
            df = xl.parse(sheet_name)
            
            if df.empty:
                console.print(f"[yellow]⚠ Sheet '{sheet_name}' is empty[/yellow]")
                sheets_with_issues.append(sheet_name)
                continue
            
            # Run deep inspection
            findings = self.deep_inspect_sheet(sheet_name, df)
            all_diagnostics[sheet_name] = findings
            
            # Count URLs
            for col, urls in findings['potential_urls'].items():
                total_urls_found += len(urls)
            
            # Report issues immediately
            if findings['issues']:
                for issue in findings['issues']:
                    console.print(f"[red]❌ {issue}[/red]")
                sheets_with_issues.append(sheet_name)
        
        # Generate report
        self.generate_diagnostic_report(all_diagnostics, total_urls_found, sheets_with_issues)
        
        return all_diagnostics
    
    def generate_diagnostic_report(self, diagnostics: Dict, total_urls: int, issue_sheets: List):
        """Generate detailed diagnostic report"""
        console.print("\n" + "="*70)
        console.print("[bold cyan]DIAGNOSTIC REPORT[/bold cyan]")
        console.print("="*70)
        
        # Create summary table
        summary_table = Table(title="Sheet Analysis Summary", show_header=True)
        summary_table.add_column("Sheet Name", style="cyan", width=30)
        summary_table.add_column("Rows", style="yellow")
        summary_table.add_column("URLs Found", style="green")
        summary_table.add_column("Status", style="magenta")
        
        for sheet_name, findings in diagnostics.items():
            url_count = sum(len(urls) for urls in findings['potential_urls'].values())
            status = "✅ OK" if url_count > 0 or 'prompt' in sheet_name.lower() else "⚠️ Check"
            
            summary_table.add_row(
                sheet_name[:30],
                str(findings['rows']),
                str(url_count),
                status
            )
        
        console.print(summary_table)
        
        # Show problematic sheets in detail
        console.print("\n[bold red]CRITICAL ISSUES FOUND:[/bold red]")
        
        problem_sheets = ['Learning Websites', 'GPT Features Details', 'AI Glossary']
        for sheet in problem_sheets:
            if sheet in diagnostics:
                findings = diagnostics[sheet]
                console.print(f"\n[yellow]📋 {sheet}:[/yellow]")
                
                # Show sample data from each column
                for col, analysis in findings['column_analysis'].items():
                    if analysis['non_empty'] > 0:
                        console.print(f"  Column: {col}")
                        console.print(f"    Non-empty: {analysis['non_empty']}")
                        console.print(f"    Samples: {analysis['sample_values'][:2]}")
                        if analysis['has_urls']:
                            console.print(f"    [green]URLs found: {analysis['url_count']}[/green]")
        
        console.print(f"\n[bold]Total URLs found across all sheets: {total_urls}[/bold]")
        console.print(f"[bold]Sheets with issues: {len(issue_sheets)}[/bold]")
    
    def fix_url_extraction(self) -> pd.DataFrame:
        """Enhanced URL extraction with multiple detection methods"""
        console.print("\n[bold cyan]Running Enhanced URL Extraction[/bold cyan]")
        
        xl = pd.ExcelFile(self.excel_path)
        all_urls = []
        
        for sheet_name in xl.sheet_names:
            df = xl.parse(sheet_name)
            if df.empty:
                continue
            
            console.print(f"Processing: {sheet_name}")
            
            # Check EVERY column for URLs
            for col_idx, col in enumerate(df.columns):
                for row_idx, value in df[col].items():
                    if pd.isna(value):
                        continue
                    
                    value_str = str(value).strip()
                    
                    # Skip very long values (likely not URLs)
                    if len(value_str) > 500:
                        continue
                    
                    # Try multiple extraction methods
                    found_urls = set()
                    
                    # Method 1: Standard URL pattern
                    matches = re.findall(r'https?://[^\s<>"{}|\\^`\[\]]+', value_str, re.IGNORECASE)
                    found_urls.update(matches)
                    
                    # Method 2: www pattern (add https://)
                    www_matches = re.findall(r'www\.[^\s<>"{}|\\^`\[\]]+', value_str, re.IGNORECASE)
                    for match in www_matches:
                        found_urls.add(f"https://{match}")
                    
                    # Method 3: Check if entire cell is a domain
                    if '.' in value_str and len(value_str) < 100:
                        # Check for common TLDs
                        tlds = ['.com', '.org', '.net', '.edu', '.gov', '.io', '.ai', '.co', '.uk', '.app', '.dev']
                        for tld in tlds:
                            if tld in value_str.lower():
                                # Might be a bare domain
                                clean_url = value_str.strip()
                                if not clean_url.startswith('http'):
                                    # Add protocol if missing
                                    if clean_url.startswith('www.'):
                                        clean_url = f"https://{clean_url}"
                                    elif '/' not in clean_url:  # Likely just domain
                                        clean_url = f"https://{clean_url}"
                                
                                if self.is_valid_url(clean_url):
                                    found_urls.add(clean_url)
                                break
                    
                    # Add all found URLs
                    for url in found_urls:
                        all_urls.append({
                            'url': url.strip(),
                            'source_sheet': sheet_name,
                            'source_column': str(col),
                            'row_index': row_idx,
                            'original_value': value_str[:100]  # Keep original for reference
                        })
        
        # Create DataFrame and remove duplicates
        if all_urls:
            urls_df = pd.DataFrame(all_urls)
            
            # Clean and validate URLs
            urls_df['url'] = urls_df['url'].apply(self.clean_url)
            urls_df = urls_df[urls_df['url'] != '']  # Remove invalid URLs
            
            # Remove duplicates
            urls_df = urls_df.drop_duplicates(subset=['url'], keep='first')
            
            # Add metadata
            urls_df['extracted_at'] = datetime.now()
            urls_df['status'] = 'pending'
            urls_df['is_valid'] = urls_df['url'].apply(self.is_valid_url)
            
            console.print(f"[green]✅ Found {len(urls_df)} unique URLs (Enhanced extraction)[/green]")
            
            # Show breakdown by sheet
            sheet_counts = urls_df.groupby('source_sheet').size().sort_values(ascending=False)
            
            breakdown_table = Table(title="URLs by Sheet", show_header=True)
            breakdown_table.add_column("Sheet", style="cyan")
            breakdown_table.add_column("URL Count", style="yellow")
            
            for sheet, count in sheet_counts.items():
                breakdown_table.add_row(sheet, str(count))
            
            console.print(breakdown_table)
            
            # Save to database
            urls_df.to_sql(
                'urls_enhanced', 
                self.engine, 
                if_exists='replace', 
                index=True,
                index_label='url_id'
            )
            
            return urls_df
        else:
            console.print("[red]No URLs found even with enhanced extraction![/red]")
            return pd.DataFrame()
    
    def is_valid_url(self, url: str) -> bool:
        """Check if a URL is valid"""
        try:
            result = urlparse(url)
            return all([result.scheme, result.netloc])
        except:
            return False
    
    def clean_url(self, url: str) -> str:
        """Clean and standardize URL"""
        url = str(url).strip()
        
        # Remove common artifacts
        url = url.rstrip('.,;:)]}')
        url = url.lstrip('([{')
        
        # Ensure protocol
        if url and not url.startswith('http'):
            if url.startswith('www.'):
                url = f"https://{url}"
            elif '.' in url and '/' not in url:
                url = f"https://{url}"
        
        return url if self.is_valid_url(url) else ''
    
    def validate_urls_batch(self, urls_df: pd.DataFrame, sample_size: int = 10):
        """Validate a sample of URLs to check if they're alive"""
        console.print(f"\n[cyan]Validating sample of {sample_size} URLs...[/cyan]")
        
        sample = urls_df.head(sample_size)
        
        for idx, row in sample.iterrows():
            url = row['url']
            try:
                response = requests.head(url, timeout=5, allow_redirects=True)
                status = f"✅ {response.status_code}"
            except requests.exceptions.RequestException as e:
                status = f"❌ Failed: {str(e)[:30]}"
            
            console.print(f"{url[:50]}... {status}")

def main():
    """Main execution"""
    console.print(Panel.fit(
        "[bold red]Enhanced Data Diagnostic & Fix Tool[/bold red]\n"
        "Investigating data issues and fixing URL extraction",
        border_style="red"
    ))
    
    try:
        diagnostic = DataDiagnostic()
        
        # Run complete diagnostic
        console.print("\n[bold]Step 1: Running diagnostic...[/bold]")
        diagnostics = diagnostic.diagnose_all_sheets()
        
        # Fix URL extraction
        console.print("\n[bold]Step 2: Enhanced URL extraction...[/bold]")
        urls_df = diagnostic.fix_url_extraction()
        
        # Validate sample URLs
        if len(urls_df) > 0:
            console.print("\n[bold]Step 3: Validating URLs...[/bold]")
            diagnostic.validate_urls_batch(urls_df)
        
        # Save diagnostic report
        with open('data/diagnostic_report.json', 'w') as f:
            json.dump(diagnostics, f, indent=2, default=str)
        
        console.print("\n[green]✅ Diagnostic complete! Check data/diagnostic_report.json[/green]")
        
        return 0
        
    except Exception as e:
        console.print(f"\n[red]Error: {str(e)}[/red]")
        import traceback
        console.print(traceback.format_exc())
        return 1

if __name__ == "__main__":
    sys.exit(main())
