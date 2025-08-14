"""
🚀 Self-Learning RAG System
A production-ready search engine that learns from user behavior
"""

import streamlit as st
import requests
import json
import time
from datetime import datetime
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go

# Page config
st.set_page_config(
    page_title="Self-Learning RAG System",
    page_icon="🧠",
    layout="wide",
    initial_sidebar_state="expanded"
)

# Custom CSS
st.markdown("""
<style>
    .main {
        padding-top: 2rem;
    }
    .stButton>button {
        background-color: #3b82f6;
        color: white;
        border-radius: 0.5rem;
        padding: 0.5rem 2rem;
        font-weight: bold;
        border: none;
    }
    .stButton>button:hover {
        background-color: #2563eb;
    }
    .result-card {
        background-color: #f9fafb;
        padding: 1.5rem;
        border-radius: 0.5rem;
        margin-bottom: 1rem;
        border: 1px solid #e5e7eb;
    }
    .metric-card {
        background-color: white;
        padding: 1rem;
        border-radius: 0.5rem;
        box-shadow: 0 1px 3px rgba(0,0,0,0.1);
    }
</style>
""", unsafe_allow_html=True)

# Initialize session state
if 'search_history' not in st.session_state:
    st.session_state.search_history = []
if 'session_id' not in st.session_state:
    st.session_state.session_id = f"streamlit_{int(time.time())}_{hash(time.time())}"

# API configuration
API_BASE_URL = st.sidebar.text_input(
    "API Server URL",
    value="http://localhost:8000",
    help="URL of the RAG API server"
)

# Header
st.title("🧠 Self-Learning RAG System")
st.markdown("**Google-level intelligence** that learns from every search")

# Sidebar
with st.sidebar:
    st.header("⚙️ Search Settings")
    
    search_mode = st.selectbox(
        "Search Mode",
        ["hybrid", "semantic", "fulltext"],
        index=0,
        help="Hybrid combines semantic and keyword search"
    )
    
    top_k = st.slider(
        "Number of Results",
        min_value=1,
        max_value=20,
        value=5,
        help="How many results to return"
    )
    
    if search_mode == "hybrid":
        st.subheader("Hybrid Weights")
        semantic_weight = st.slider(
            "Semantic Weight",
            min_value=0.0,
            max_value=2.0,
            value=1.0,
            step=0.1
        )
        fulltext_weight = st.slider(
            "Keyword Weight",
            min_value=0.0,
            max_value=2.0,
            value=1.0,
            step=0.1
        )
    else:
        semantic_weight = 1.0
        fulltext_weight = 1.0
    
    st.divider()
    
    # System Status
    st.header("📊 System Status")
    
    try:
        health_response = requests.get(f"{API_BASE_URL}/health", timeout=2)
        if health_response.status_code == 200:
            st.success("✅ API Online")
            health_data = health_response.json()
            st.metric("Uptime", f"{health_data.get('uptime_seconds', 0) // 60} min")
        else:
            st.error("❌ API Offline")
    except:
        st.error("❌ Cannot connect to API")
    
    # Stats
    try:
        stats_response = requests.get(f"{API_BASE_URL}/stats", timeout=2)
        if stats_response.status_code == 200:
            stats = stats_response.json()
            st.metric("Total Embeddings", f"{stats.get('total_embeddings', 0):,}")
            st.metric("Data Tables", stats.get('tables_count', 0))
    except:
        pass

# Main search interface
col1, col2 = st.columns([5, 1])

with col1:
    query = st.text_input(
        "🔍 Search Query",
        placeholder="Try: 'YouTube AI tutorials' or 'GPT-4 features'",
        key="search_query"
    )

with col2:
    st.write("")  # Spacing
    search_button = st.button("Search", type="primary", use_container_width=True)

# Search execution
if search_button and query:
    with st.spinner("Searching..."):
        start_time = time.time()
        
        # Prepare search request
        search_data = {
            "query": query,
            "top_k": top_k,
            "search_type": search_mode
        }
        
        if search_mode == "hybrid":
            search_data["semantic_weight"] = semantic_weight
            search_data["fulltext_weight"] = fulltext_weight
        
        # Perform search
        try:
            endpoint = "/hybrid-search" if search_mode == "hybrid" else "/search"
            response = requests.post(
                f"{API_BASE_URL}{endpoint}",
                json=search_data,
                timeout=10
            )
            
            if response.status_code == 200:
                results = response.json()
                processing_time = (time.time() - start_time) * 1000
                
                # Add to search history
                st.session_state.search_history.append({
                    'query': query,
                    'results_count': len(results.get('results', [])),
                    'timestamp': datetime.now(),
                    'processing_time': processing_time
                })
                
                # Display metrics
                col1, col2, col3, col4 = st.columns(4)
                with col1:
                    st.metric("Results Found", len(results.get('results', [])))
                with col2:
                    st.metric("Response Time", f"{int(processing_time)}ms")
                with col3:
                    st.metric("Search Mode", search_mode.capitalize())
                with col4:
                    st.metric("Cached", "Yes" if results.get('cached') else "No")
                
                # Display results
                st.divider()
                
                if results.get('results'):
                    for idx, result in enumerate(results['results'], 1):
                        with st.container():
                            col1, col2 = st.columns([10, 1])
                            
                            with col1:
                                # Result title and metadata
                                title = result.get('source_title', f"Result {idx}")
                                st.markdown(f"### {idx}. {title}")
                                
                                # Metadata badges
                                metadata_cols = st.columns(4)
                                with metadata_cols[0]:
                                    st.caption(f"📊 Score: {result.get('score', 0):.4f}")
                                with metadata_cols[1]:
                                    st.caption(f"📁 {result.get('table_name', 'Unknown')}")
                                with metadata_cols[2]:
                                    st.caption(f"🔢 ID: {result.get('row_id', 'N/A')}")
                                with metadata_cols[3]:
                                    if result.get('search_type'):
                                        st.caption(f"🔍 {result['search_type']}")
                                
                                # Content
                                content = result.get('content', 'No content available')
                                st.text_area(
                                    "Content",
                                    value=content[:500] + "..." if len(content) > 500 else content,
                                    height=100,
                                    disabled=True,
                                    key=f"content_{idx}"
                                )
                            
                            with col2:
                                st.write("")  # Spacing
                                if result.get('source_url'):
                                    if st.button("🔗", key=f"link_{idx}", help="Open source"):
                                        # Track click
                                        click_data = {
                                            "query_text": query,
                                            "clicked_document_id": result.get('row_id', 0),
                                            "table_name": result.get('table_name', ''),
                                            "source_url": result.get('source_url', ''),
                                            "source_title": result.get('source_title', ''),
                                            "search_type": search_mode,
                                            "search_rank": idx,
                                            "session_id": st.session_state.session_id
                                        }
                                        
                                        try:
                                            requests.post(
                                                f"{API_BASE_URL}/track-click",
                                                json=click_data,
                                                timeout=2
                                            )
                                            st.success("Click tracked!")
                                        except:
                                            pass
                                        
                                        # Open link
                                        st.markdown(f"[Open Link]({result['source_url']})")
                            
                            st.divider()
                else:
                    st.warning("No results found. Try a different query or search mode.")
            else:
                st.error(f"Search failed: {response.status_code}")
        except Exception as e:
            st.error(f"Search error: {str(e)}")

# Analytics section
if st.session_state.search_history:
    st.divider()
    st.header("📈 Search Analytics")
    
    # Convert to DataFrame
    df = pd.DataFrame(st.session_state.search_history)
    
    col1, col2 = st.columns(2)
    
    with col1:
        # Response time chart
        fig = px.line(
            df,
            x='timestamp',
            y='processing_time',
            title='Response Time Trend',
            labels={'processing_time': 'Time (ms)', 'timestamp': 'Time'}
        )
        st.plotly_chart(fig, use_container_width=True)
    
    with col2:
        # Results count chart
        fig = px.bar(
            df,
            x='query',
            y='results_count',
            title='Results per Query',
            labels={'results_count': 'Results', 'query': 'Query'}
        )
        st.plotly_chart(fig, use_container_width=True)
    
    # Recent searches
    st.subheader("🔍 Recent Searches")
    recent_df = df[['query', 'results_count', 'processing_time', 'timestamp']].tail(5)
    recent_df['processing_time'] = recent_df['processing_time'].round(0).astype(int)
    recent_df.columns = ['Query', 'Results', 'Time (ms)', 'Timestamp']
    st.dataframe(recent_df, use_container_width=True, hide_index=True)

# Footer
st.divider()
st.markdown("""
<div style='text-align: center; color: #6b7280; padding: 2rem;'>
    <p>🧠 Self-Learning RAG System</p>
    <p>Built with FastAPI, PostgreSQL, and Sentence Transformers</p>
    <p>The system learns from your clicks to improve future searches!</p>
</div>
""", unsafe_allow_html=True)