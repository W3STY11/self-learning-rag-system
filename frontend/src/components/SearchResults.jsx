import { ExternalLink, Clock, Target, Search, Zap, AlertCircle, CheckCircle } from 'lucide-react';

function SearchResults({ results, searchMode }) {
  if (results.error) {
    return (
      <div className="bg-red-50 border border-red-200 rounded-lg p-6">
        <div className="flex items-center space-x-2">
          <AlertCircle className="w-5 h-5 text-red-600" />
          <h3 className="text-lg font-medium text-red-800">Search Failed</h3>
        </div>
        <p className="text-red-700 mt-2">{results.error}</p>
      </div>
    );
  }

  const getModeIcon = () => {
    switch (searchMode) {
      case 'hybrid': return Zap;
      case 'semantic': return Target;
      case 'fulltext': return Search;
      default: return Search;
    }
  };

  const getModeColor = () => {
    switch (searchMode) {
      case 'hybrid': return 'text-purple-600';
      case 'semantic': return 'text-blue-600';
      case 'fulltext': return 'text-green-600';
      default: return 'text-gray-600';
    }
  };

  const highlightSearchTerms = (text, query) => {
    if (!query || searchMode === 'semantic') return text;
    
    const terms = query.split(' ').filter(term => term.length > 2);
    let highlightedText = text;
    
    terms.forEach(term => {
      const regex = new RegExp(`(${term})`, 'gi');
      highlightedText = highlightedText.replace(regex, '<mark class="bg-yellow-200 px-1 rounded">$1</mark>');
    });
    
    return highlightedText;
  };

  const formatScore = (score, type) => {
    if (type === 'semantic') {
      return `${(score * 100).toFixed(1)}%`;
    }
    return score.toFixed(4);
  };

  const getSourceTypeColor = (tableName) => {
    const colors = {
      'youtube_videos': 'bg-red-100 text-red-800',
      'scraped_content': 'bg-blue-100 text-blue-800', 
      'top_ai_tools': 'bg-green-100 text-green-800',
      'learning_websites': 'bg-purple-100 text-purple-800',
      'cert_courses_clean': 'bg-orange-100 text-orange-800',
      'ai_browser_extensions': 'bg-indigo-100 text-indigo-800',
    };
    return colors[tableName] || 'bg-gray-100 text-gray-800';
  };

  const formatTableName = (tableName) => {
    const names = {
      'youtube_videos': 'YouTube',
      'scraped_content': 'Web Content',
      'top_ai_tools': 'AI Tools',
      'learning_websites': 'Learning',
      'cert_courses_clean': 'Courses',
      'ai_browser_extensions': 'Extensions',
      'gpt_features_details': 'GPT Features',
      'prompts_general': 'Prompts',
    };
    return names[tableName] || tableName.replace(/_/g, ' ').replace(/\b\w/g, l => l.toUpperCase());
  };

  const ModeIcon = getModeIcon();

  return (
    <div className="bg-white rounded-lg shadow-sm">
      {/* Results Header */}
      <div className="px-6 py-4 border-b">
        <div className="flex items-center justify-between">
          <div className="flex items-center space-x-3">
            <ModeIcon className={`w-5 h-5 ${getModeColor()}`} />
            <div>
              <h3 className="text-lg font-semibold">Search Results</h3>
              <div className="flex items-center space-x-4 text-sm text-gray-600">
                <span>"{results.query}"</span>
                <div className="flex items-center space-x-1">
                  <Clock className="w-3 h-3" />
                  <span>{results.processing_time_ms}ms</span>
                </div>
                <div className="flex items-center space-x-1">
                  <CheckCircle className="w-3 h-3" />
                  <span>{results.total_results} results</span>
                </div>
                {results.cached && (
                  <div className="flex items-center space-x-1 text-green-600">
                    <div className="w-2 h-2 bg-green-500 rounded-full"></div>
                    <span className="text-xs">Cached</span>
                  </div>
                )}
              </div>
            </div>
          </div>
        </div>
      </div>

      {/* Results List */}
      <div className="divide-y divide-gray-100">
        {results.results?.map((result, index) => (
          <div key={`${result.id}-${index}`} className="p-6 hover:bg-gray-50 transition-colors duration-150">
            <div className="flex items-start justify-between mb-3">
              <div className="flex items-center space-x-3 min-w-0 flex-1">
                <div className="flex-shrink-0">
                  <span className="inline-flex items-center justify-center w-6 h-6 bg-primary-100 text-primary-800 text-sm font-medium rounded-full">
                    {index + 1}
                  </span>
                </div>
                <div className="min-w-0 flex-1">
                  {result.source_title && (
                    <h4 className="text-lg font-medium text-gray-900 mb-1 truncate">
                      {result.source_title}
                    </h4>
                  )}
                  <div className="flex items-center space-x-2 text-sm">
                    <span className={`inline-flex items-center px-2.5 py-0.5 rounded-full text-xs font-medium ${getSourceTypeColor(result.table_name)}`}>
                      {formatTableName(result.table_name)}
                    </span>
                    <span className="text-gray-500">•</span>
                    <span className="text-gray-600">
                      Score: {formatScore(result.score, searchMode)}
                    </span>
                    {result.search_type && (
                      <>
                        <span className="text-gray-500">•</span>
                        <span className="text-gray-600 capitalize">{result.search_type}</span>
                      </>
                    )}
                  </div>
                </div>
              </div>
              
              {result.source_url && (
                <a
                  href={result.source_url}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="flex-shrink-0 text-primary-600 hover:text-primary-800 ml-4"
                >
                  <ExternalLink className="w-4 h-4" />
                </a>
              )}
            </div>

            {/* Content with highlighting */}
            <div className="prose prose-sm max-w-none">
              <p 
                className="text-gray-700 leading-relaxed"
                dangerouslySetInnerHTML={{
                  __html: highlightSearchTerms(result.content, results.query)
                }}
              />
            </div>

            {/* Metadata */}
            {result.metadata && (
              <div className="mt-4 pt-3 border-t border-gray-100">
                <details className="text-xs text-gray-500">
                  <summary className="cursor-pointer hover:text-gray-700">
                    Metadata
                  </summary>
                  <div className="mt-2 bg-gray-50 rounded p-2">
                    <pre className="whitespace-pre-wrap">
                      {JSON.stringify(result.metadata, null, 2)}
                    </pre>
                  </div>
                </details>
              </div>
            )}
          </div>
        ))}
      </div>

      {/* Empty State */}
      {results.results?.length === 0 && (
        <div className="p-12 text-center">
          <Search className="w-12 h-12 text-gray-400 mx-auto mb-4" />
          <h3 className="text-lg font-medium text-gray-900 mb-2">No results found</h3>
          <p className="text-gray-600">
            Try adjusting your search query or changing the search mode.
          </p>
        </div>
      )}
    </div>
  );
}

export default SearchResults;