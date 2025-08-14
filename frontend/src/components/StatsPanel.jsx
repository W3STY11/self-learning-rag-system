import { useState, useEffect } from 'react';
import axios from 'axios';
import { BarChart3, Database, Clock, Users, Zap, TrendingUp, Loader2 } from 'lucide-react';

const API_BASE_URL = 'http://localhost:8000';

function StatsPanel() {
  const [stats, setStats] = useState(null);
  const [health, setHealth] = useState(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    const fetchData = async () => {
      try {
        const [statsResponse, healthResponse] = await Promise.all([
          axios.get(`${API_BASE_URL}/stats`),
          axios.get(`${API_BASE_URL}/health`)
        ]);
        
        setStats(statsResponse.data);
        setHealth(healthResponse.data);
      } catch (error) {
        console.error('Failed to fetch stats:', error);
      } finally {
        setLoading(false);
      }
    };

    fetchData();
  }, []);

  if (loading) {
    return (
      <div className="flex items-center justify-center h-64">
        <Loader2 className="w-8 h-8 animate-spin text-primary-600" />
      </div>
    );
  }

  const formatUptime = (seconds) => {
    const hours = Math.floor(seconds / 3600);
    const minutes = Math.floor((seconds % 3600) / 60);
    return `${hours}h ${minutes}m`;
  };

  const getStatusColor = (status) => {
    switch (status) {
      case 'healthy': return 'text-green-600 bg-green-100';
      case 'degraded': return 'text-yellow-600 bg-yellow-100';
      case 'unhealthy': return 'text-red-600 bg-red-100';
      default: return 'text-gray-600 bg-gray-100';
    }
  };

  return (
    <div className="space-y-6">
      {/* System Health */}
      <div className="bg-white rounded-lg shadow-sm p-6">
        <h3 className="text-lg font-semibold mb-4 flex items-center space-x-2">
          <BarChart3 className="w-5 h-5 text-primary-600" />
          <span>System Health</span>
        </h3>
        
        {health && (
          <div className="grid grid-cols-1 md:grid-cols-4 gap-4">
            <div className="text-center">
              <div className={`inline-flex items-center px-3 py-1 rounded-full text-sm font-medium ${getStatusColor(health.status)}`}>
                {health.status}
              </div>
              <div className="text-sm text-gray-600 mt-1">Overall Status</div>
            </div>
            
            <div className="text-center">
              <div className={`inline-flex items-center px-3 py-1 rounded-full text-sm font-medium ${getStatusColor(health.database)}`}>
                {health.database}
              </div>
              <div className="text-sm text-gray-600 mt-1">Database</div>
            </div>
            
            <div className="text-center">
              <div className={`inline-flex items-center px-3 py-1 rounded-full text-sm font-medium ${getStatusColor(health.redis)}`}>
                {health.redis}
              </div>
              <div className="text-sm text-gray-600 mt-1">Cache</div>
            </div>
            
            <div className="text-center">
              <div className="text-2xl font-bold text-gray-900">
                {formatUptime(health.uptime_seconds)}
              </div>
              <div className="text-sm text-gray-600">Uptime</div>
            </div>
          </div>
        )}
      </div>

      {/* Data Overview */}
      {stats && (
        <div className="bg-white rounded-lg shadow-sm p-6">
          <h3 className="text-lg font-semibold mb-4 flex items-center space-x-2">
            <Database className="w-5 h-5 text-primary-600" />
            <span>Data Overview</span>
          </h3>
          
          <div className="grid grid-cols-1 md:grid-cols-3 gap-6 mb-6">
            <div className="text-center">
              <div className="text-3xl font-bold text-primary-600">
                {stats.total_embeddings?.toLocaleString() || 0}
              </div>
              <div className="text-sm text-gray-600">Total Embeddings</div>
            </div>
            
            <div className="text-center">
              <div className="text-3xl font-bold text-green-600">
                {stats.tables_count || 0}
              </div>
              <div className="text-sm text-gray-600">Data Tables</div>
            </div>
            
            <div className="text-center">
              <div className="text-3xl font-bold text-purple-600">
                245
              </div>
              <div className="text-sm text-gray-600">Scraped Pages</div>
            </div>
          </div>

          {/* Tables Breakdown */}
          <h4 className="font-medium mb-3">Content Sources</h4>
          <div className="space-y-3">
            {stats.tables?.slice(0, 8).map((table, index) => (
              <div key={index} className="flex items-center justify-between p-3 bg-gray-50 rounded-lg">
                <div className="flex items-center space-x-3">
                  <div className="w-2 h-2 rounded-full bg-primary-500"></div>
                  <div>
                    <div className="font-medium text-sm capitalize">
                      {table.name.replace(/_/g, ' ')}
                    </div>
                    <div className="text-xs text-gray-600">
                      {table.table_description || 'Content source'}
                    </div>
                  </div>
                </div>
                <div className="text-right">
                  <div className="font-semibold text-sm">
                    {table.embeddings_count?.toLocaleString() || 0}
                  </div>
                  <div className="text-xs text-gray-600">embeddings</div>
                </div>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* Performance Metrics */}
      <div className="bg-white rounded-lg shadow-sm p-6">
        <h3 className="text-lg font-semibold mb-4 flex items-center space-x-2">
          <Zap className="w-5 h-5 text-primary-600" />
          <span>Performance Metrics</span>
        </h3>
        
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-4">
          <div className="text-center p-4 bg-blue-50 rounded-lg">
            <div className="text-2xl font-bold text-blue-600">~50ms</div>
            <div className="text-sm text-gray-600">Avg Query Time</div>
          </div>
          
          <div className="text-center p-4 bg-green-50 rounded-lg">
            <div className="text-2xl font-bold text-green-600">99.8%</div>
            <div className="text-sm text-gray-600">Search Success</div>
          </div>
          
          <div className="text-center p-4 bg-purple-50 rounded-lg">
            <div className="text-2xl font-bold text-purple-600">3</div>
            <div className="text-sm text-gray-600">Search Modes</div>
          </div>
          
          <div className="text-center p-4 bg-orange-50 rounded-lg">
            <div className="text-2xl font-bold text-orange-600">
              {stats?.cache_stats?.hit_rate || 'N/A'}
            </div>
            <div className="text-sm text-gray-600">Cache Hit Rate</div>
          </div>
        </div>
      </div>

      {/* Recent Activity */}
      <div className="bg-white rounded-lg shadow-sm p-6">
        <h3 className="text-lg font-semibold mb-4 flex items-center space-x-2">
          <TrendingUp className="w-5 h-5 text-primary-600" />
          <span>Recent Activity</span>
        </h3>
        
        <div className="space-y-3">
          <div className="flex items-center justify-between p-3 border rounded-lg">
            <div className="flex items-center space-x-3">
              <div className="w-8 h-8 bg-purple-100 rounded-full flex items-center justify-center">
                <Zap className="w-4 h-4 text-purple-600" />
              </div>
              <div>
                <div className="font-medium text-sm">Hybrid Search Query</div>
                <div className="text-xs text-gray-600">Master Any AI 2025 Ultimate Comparison Guide</div>
              </div>
            </div>
            <div className="text-xs text-gray-500">2 min ago</div>
          </div>
          
          <div className="flex items-center justify-between p-3 border rounded-lg">
            <div className="flex items-center space-x-3">
              <div className="w-8 h-8 bg-green-100 rounded-full flex items-center justify-center">
                <Database className="w-4 h-4 text-green-600" />
              </div>
              <div>
                <div className="font-medium text-sm">Content Indexed</div>
                <div className="text-xs text-gray-600">245 new embeddings from scraped content</div>
              </div>
            </div>
            <div className="text-xs text-gray-500">1 hour ago</div>
          </div>
          
          <div className="flex items-center justify-between p-3 border rounded-lg">
            <div className="flex items-center space-x-3">
              <div className="w-8 h-8 bg-blue-100 rounded-full flex items-center justify-center">
                <BarChart3 className="w-4 h-4 text-blue-600" />
              </div>
              <div>
                <div className="font-medium text-sm">System Optimization</div>
                <div className="text-xs text-gray-600">Full-text search indexes created</div>
              </div>
            </div>
            <div className="text-xs text-gray-500">2 hours ago</div>
          </div>
        </div>
      </div>
    </div>
  );
}

export default StatsPanel;