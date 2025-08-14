import { useState } from 'react';
import axios from 'axios';
import { Search, Loader2, ExternalLink, Filter, Clock, Target, Zap } from 'lucide-react';
import SearchResults from './SearchResults';

const API_BASE_URL = 'http://localhost:8000';

const SEARCH_MODES = [
  {
    id: 'hybrid',
    name: 'Hybrid Search',
    icon: Zap,
    description: 'Best results using semantic + keyword search',
    color: 'bg-purple-100 text-purple-800',
  },
  {
    id: 'semantic',
    name: 'Semantic Search', 
    icon: Target,
    description: 'Find conceptually similar content',
    color: 'bg-blue-100 text-blue-800',
  },
  {
    id: 'fulltext',
    name: 'Keyword Search',
    icon: Search,
    description: 'Find exact keyword matches',
    color: 'bg-green-100 text-green-800',
  },
];

const TABLE_OPTIONS = [
  { id: 'all', name: 'All Sources', description: '864 embeddings across all tables' },
  { id: 'youtube_videos', name: 'YouTube Videos', description: '59 video transcripts and summaries' },
  { id: 'scraped_content', name: 'Scraped Content', description: '245 web-scraped articles and guides' },
  { id: 'top_ai_tools', name: 'AI Tools', description: 'Comprehensive AI tool database' },
  { id: 'learning_websites', name: 'Learning Resources', description: 'Educational websites and platforms' },
  { id: 'cert_courses_clean', name: 'Certification Courses', description: 'Online courses and certifications' },
];

function SearchInterface() {
  const [query, setQuery] = useState('');
  const [searchMode, setSearchMode] = useState('hybrid');
  const [selectedTables, setSelectedTables] = useState(['all']);
  const [results, setResults] = useState(null);
  const [loading, setLoading] = useState(false);
  const [showFilters, setShowFilters] = useState(false);
  const [topK, setTopK] = useState(5);
  const [semanticWeight, setSemanticWeight] = useState(1.0);
  const [fulltextWeight, setFulltextWeight] = useState(1.0);

  const handleSearch = async (e) => {
    e.preventDefault();
    if (!query.trim()) return;

    setLoading(true);
    setResults(null);

    try {
      const searchData = {
        query: query.trim(),
        top_k: topK,
        search_type: searchMode,
      };

      // Add table filtering if not "all"
      if (!selectedTables.includes('all') && selectedTables.length > 0) {
        searchData.tables = selectedTables;
      }

      // Add weights for hybrid search
      if (searchMode === 'hybrid') {
        searchData.semantic_weight = semanticWeight;
        searchData.fulltext_weight = fulltextWeight;
      }

      const endpoint = searchMode === 'hybrid' ? '/hybrid-search' : '/search';
      const response = await axios.post(`${API_BASE_URL}${endpoint}`, searchData);
      
      setResults(response.data);
    } catch (error) {
      console.error('Search failed:', error);
      setResults({
        error: error.response?.data?.detail || 'Search failed. Please try again.',
        query,
      });
    } finally {
      setLoading(false);
    }
  };

  const toggleTableSelection = (tableId) => {
    if (tableId === 'all') {
      setSelectedTables(['all']);
    } else {
      setSelectedTables(prev => {
        const newSelection = prev.filter(id => id !== 'all');
        if (newSelection.includes(tableId)) {
          const updated = newSelection.filter(id => id !== tableId);
          return updated.length === 0 ? ['all'] : updated;
        } else {
          return [...newSelection, tableId];
        }
      });
    }
  };

  return (
    <div className="space-y-6">
      {/* Search Mode Selection */}
      <div className="bg-white rounded-lg shadow-sm p-6">
        <h3 className="text-lg font-semibold mb-4">Search Mode</h3>
        <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
          {SEARCH_MODES.map((mode) => {
            const Icon = mode.icon;
            return (
              <button
                key={mode.id}
                onClick={() => setSearchMode(mode.id)}
                className={`p-4 rounded-lg border-2 text-left transition-all duration-200 ${
                  searchMode === mode.id
                    ? 'border-primary-500 bg-primary-50'
                    : 'border-gray-200 hover:border-gray-300'
                }`}
              >
                <div className="flex items-center space-x-3">
                  <div className={`p-2 rounded-lg ${mode.color}`}>
                    <Icon className="w-4 h-4" />
                  </div>
                  <div>
                    <h4 className="font-medium">{mode.name}</h4>
                    <p className="text-sm text-gray-600 mt-1">{mode.description}</p>
                  </div>
                </div>
              </button>
            );
          })}
        </div>
      </div>

      {/* Search Form */}
      <div className="bg-white rounded-lg shadow-sm p-6">
        <form onSubmit={handleSearch} className="space-y-4">
          <div className="flex space-x-4">
            <div className="flex-1">
              <input
                type="text"
                value={query}
                onChange={(e) => setQuery(e.target.value)}
                placeholder={`Enter your search query (e.g., "${searchMode === 'semantic' ? 'latest AI models' : searchMode === 'fulltext' ? 'GPT-4 features' : 'YouTube AI tutorials'}")`}
                className="search-input"
                disabled={loading}
              />
            </div>
            <button
              type="button"
              onClick={() => setShowFilters(!showFilters)}
              className={`px-4 py-3 rounded-lg border font-medium transition-colors duration-200 ${
                showFilters
                  ? 'bg-gray-100 border-gray-300'
                  : 'bg-white border-gray-300 hover:bg-gray-50'
              }`}
            >
              <Filter className="w-4 h-4" />
            </button>
            <button
              type="submit"
              disabled={loading || !query.trim()}
              className="search-button disabled:opacity-50 disabled:cursor-not-allowed"
            >
              {loading ? (
                <Loader2 className="w-4 h-4 animate-spin" />
              ) : (
                <Search className="w-4 h-4" />
              )}
            </button>
          </div>

          {/* Advanced Filters */}
          {showFilters && (
            <div className="border-t pt-4 space-y-4">
              <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
                <div>
                  <label className="block text-sm font-medium text-gray-700 mb-2">
                    Number of Results
                  </label>
                  <select
                    value={topK}
                    onChange={(e) => setTopK(Number(e.target.value))}
                    className="w-full px-3 py-2 border border-gray-300 rounded-md focus:ring-primary-500 focus:border-primary-500"
                  >
                    <option value={3}>3 results</option>
                    <option value={5}>5 results</option>
                    <option value={10}>10 results</option>
                    <option value={20}>20 results</option>
                  </select>
                </div>

                {searchMode === 'hybrid' && (
                  <>
                    <div>
                      <label className="block text-sm font-medium text-gray-700 mb-2">
                        Semantic Weight
                      </label>
                      <input
                        type="range"
                        min="0"
                        max="2"
                        step="0.1"
                        value={semanticWeight}
                        onChange={(e) => setSemanticWeight(Number(e.target.value))}
                        className="w-full"
                      />
                      <div className="text-xs text-gray-500 text-center">{semanticWeight}</div>
                    </div>
                    <div>
                      <label className="block text-sm font-medium text-gray-700 mb-2">
                        Keyword Weight
                      </label>
                      <input
                        type="range"
                        min="0"
                        max="2"
                        step="0.1"
                        value={fulltextWeight}
                        onChange={(e) => setFulltextWeight(Number(e.target.value))}
                        className="w-full"
                      />
                      <div className="text-xs text-gray-500 text-center">{fulltextWeight}</div>
                    </div>
                  </>
                )}
              </div>

              {/* Table Selection */}
              <div>
                <label className="block text-sm font-medium text-gray-700 mb-2">
                  Data Sources
                </label>
                <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-2">
                  {TABLE_OPTIONS.map((table) => (
                    <label
                      key={table.id}
                      className="flex items-start space-x-2 p-2 rounded hover:bg-gray-50 cursor-pointer"
                    >
                      <input
                        type="checkbox"
                        checked={selectedTables.includes(table.id)}
                        onChange={() => toggleTableSelection(table.id)}
                        className="mt-1 w-4 h-4 text-primary-600 border-gray-300 rounded focus:ring-primary-500"
                      />
                      <div className="min-w-0 flex-1">
                        <div className="text-sm font-medium text-gray-900">{table.name}</div>
                        <div className="text-xs text-gray-500">{table.description}</div>
                      </div>
                    </label>
                  ))}
                </div>
              </div>
            </div>
          )}
        </form>
      </div>

      {/* Search Results */}
      {results && <SearchResults results={results} searchMode={searchMode} />}
    </div>
  );
}

export default SearchInterface;