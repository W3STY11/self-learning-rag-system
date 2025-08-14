import { useState } from 'react';
import SearchInterface from './components/SearchInterface';
import StatsPanel from './components/StatsPanel';
import { Search, BarChart3, Database } from 'lucide-react';

function App() {
  const [activeTab, setActiveTab] = useState('search');

  const tabs = [
    { id: 'search', name: 'Search', icon: Search },
    { id: 'stats', name: 'Analytics', icon: BarChart3 },
    { id: 'data', name: 'Data Sources', icon: Database },
  ];

  return (
    <div className="min-h-screen bg-gray-50">
      {/* Header */}
      <header className="bg-white shadow-sm border-b">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8">
          <div className="flex justify-between items-center py-4">
            <div className="flex items-center space-x-4">
              <div className="bg-primary-600 p-2 rounded-lg">
                <Search className="w-6 h-6 text-white" />
              </div>
              <div>
                <h1 className="text-2xl font-bold text-gray-900">RAG System Dashboard</h1>
                <p className="text-gray-600">AI-Powered Knowledge Search & Analytics</p>
              </div>
            </div>
            <div className="flex items-center space-x-2 text-sm text-gray-500">
              <div className="w-2 h-2 bg-green-500 rounded-full"></div>
              <span>API Online</span>
            </div>
          </div>
        </div>
      </header>

      {/* Navigation Tabs */}
      <nav className="bg-white border-b">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8">
          <div className="flex space-x-1">
            {tabs.map((tab) => {
              const Icon = tab.icon;
              return (
                <button
                  key={tab.id}
                  onClick={() => setActiveTab(tab.id)}
                  className={`flex items-center space-x-2 px-4 py-3 rounded-t-lg font-medium transition-colors duration-200 ${
                    activeTab === tab.id
                      ? 'tab-active border-b-2 border-primary-600'
                      : 'tab-inactive'
                  }`}
                >
                  <Icon className="w-4 h-4" />
                  <span>{tab.name}</span>
                </button>
              );
            })}
          </div>
        </div>
      </nav>

      {/* Main Content */}
      <main className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-8">
        {activeTab === 'search' && <SearchInterface />}
        {activeTab === 'stats' && <StatsPanel />}
        {activeTab === 'data' && (
          <div className="bg-white rounded-lg shadow-sm p-6">
            <h3 className="text-lg font-semibold mb-4">Data Sources</h3>
            <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
              <div className="border rounded-lg p-4">
                <h4 className="font-medium text-gray-900">YouTube Videos</h4>
                <p className="text-sm text-gray-600 mt-1">AI tutorial videos and transcripts</p>
                <div className="mt-2 text-xs text-gray-500">59 videos indexed</div>
              </div>
              <div className="border rounded-lg p-4">
                <h4 className="font-medium text-gray-900">Documentation</h4>
                <p className="text-sm text-gray-600 mt-1">API docs and technical guides</p>
                <div className="mt-2 text-xs text-gray-500">150+ pages scraped</div>
              </div>
              <div className="border rounded-lg p-4">
                <h4 className="font-medium text-gray-900">AI Tools Database</h4>
                <p className="text-sm text-gray-600 mt-1">Comprehensive tool listings</p>
                <div className="mt-2 text-xs text-gray-500">200+ tools catalogued</div>
              </div>
              <div className="border rounded-lg p-4">
                <h4 className="font-medium text-gray-900">Courses & Training</h4>
                <p className="text-sm text-gray-600 mt-1">Educational resources</p>
                <div className="mt-2 text-xs text-gray-500">50+ courses listed</div>
              </div>
              <div className="border rounded-lg p-4">
                <h4 className="font-medium text-gray-900">Browser Extensions</h4>
                <p className="text-sm text-gray-600 mt-1">AI-powered browser tools</p>
                <div className="mt-2 text-xs text-gray-500">30+ extensions</div>
              </div>
              <div className="border rounded-lg p-4">
                <h4 className="font-medium text-gray-900">Scraped Content</h4>
                <p className="text-sm text-gray-600 mt-1">Web-scraped articles and guides</p>
                <div className="mt-2 text-xs text-gray-500">245 embeddings generated</div>
              </div>
            </div>
          </div>
        )}
      </main>
    </div>
  );
}

export default App;