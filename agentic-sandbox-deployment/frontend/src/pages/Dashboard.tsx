import React, { useState, useEffect } from 'react';
import { Routes, Route, useNavigate } from 'react-router-dom';
import Layout from '../components/Layout';
import PortfoliosPage from './PortfoliosPage';
import ReportsPage from './ReportsPage';
import AnalyticsPage from './AnalyticsPage';
import SettingsPage from './SettingsPage';
import ApiService from '../services/api';
import { useAuthContext } from '../context/AuthContext';
import { Portfolio, MetricCard, Property } from '../types';
import { toast } from 'react-toastify';

// Metric Card Component
const MetricCardComponent: React.FC<{ metric: MetricCard }> = ({ metric }) => {
  return (
    <div className="metric-card">
      <div className="flex items-center">
        <div className="flex-shrink-0">
          <div className="text-2xl">{metric.icon}</div>
        </div>
        <div className="ml-4 w-0 flex-1">
          <dl>
            <dt className="text-sm font-medium text-gray-500 truncate">
              {metric.title}
            </dt>
            <dd className="flex items-baseline">
              <div className="text-2xl font-semibold text-gray-900">
                {metric.value}
              </div>
              {metric.change !== undefined && (
                <div className={`ml-2 flex items-baseline text-sm font-semibold ${
                  metric.changeType === 'increase'
                    ? 'text-green-600'
                    : metric.changeType === 'decrease'
                    ? 'text-red-600'
                    : 'text-gray-500'
                }`}>
                  <svg
                    className={`self-center flex-shrink-0 h-4 w-4 ${
                      metric.changeType === 'decrease' ? 'transform rotate-180' : ''
                    }`}
                    fill="currentColor"
                    viewBox="0 0 20 20"
                  >
                    <path
                      fillRule="evenodd"
                      d="M5.293 7.707a1 1 0 010-1.414l4-4a1 1 0 011.414 0l4 4a1 1 0 01-1.414 1.414L11 5.414V17a1 1 0 11-2 0V5.414L6.707 7.707a1 1 0 01-1.414 0z"
                      clipRule="evenodd"
                    />
                  </svg>
                  <span className="sr-only">
                    {metric.changeType === 'increase' ? 'Increased' : 'Decreased'} by
                  </span>
                  {metric.change}%
                </div>
              )}
            </dd>
          </dl>
        </div>
      </div>
      {metric.description && (
        <div className="mt-2 text-sm text-gray-600">
          {metric.description}
        </div>
      )}
    </div>
  );
};

// Properties Table Component
const PropertiesTable: React.FC<{ properties: Property[] }> = ({ properties }) => {
  const [sortConfig, setSortConfig] = useState<{ key: string; direction: 'asc' | 'desc' }>({
    key: 'address',
    direction: 'asc',
  });
  const [currentPage, setCurrentPage] = useState(1);
  const [selectedProperties, setSelectedProperties] = useState<Set<number>>(new Set());
  const itemsPerPage = 10;

  const handleSort = (key: string) => {
    setSortConfig(prev => ({
      key,
      direction: prev.key === key && prev.direction === 'asc' ? 'desc' : 'asc',
    }));
  };

  const sortedProperties = [...properties].sort((a, b) => {
    const aValue = a[sortConfig.key as keyof Property];
    const bValue = b[sortConfig.key as keyof Property];

    // Handle undefined values
    if (aValue === undefined && bValue === undefined) return 0;
    if (aValue === undefined) return sortConfig.direction === 'asc' ? 1 : -1;
    if (bValue === undefined) return sortConfig.direction === 'asc' ? -1 : 1;

    if (aValue < bValue) return sortConfig.direction === 'asc' ? -1 : 1;
    if (aValue > bValue) return sortConfig.direction === 'asc' ? 1 : -1;
    return 0;
  });

  const paginatedProperties = sortedProperties.slice(
    (currentPage - 1) * itemsPerPage,
    currentPage * itemsPerPage
  );

  const totalPages = Math.ceil(properties.length / itemsPerPage);

  return (
    <div className="table-container">
      <div className="table-header">
        <h3 className="text-lg font-medium text-gray-900">Properties</h3>
        <div className="flex space-x-2">
          <button className="btn-secondary text-sm">
            Export CSV
          </button>
          <button className="btn-primary text-sm">
            Add Property
          </button>
        </div>
      </div>

      <div className="overflow-x-auto">
        <table className="min-w-full divide-y divide-gray-200">
          <thead className="bg-gray-50">
            <tr>
              <th className="px-6 py-3 text-left text-xs font-medium text-gray-500 uppercase tracking-wider">
                <input type="checkbox" className="rounded" />
              </th>
              <th
                className="px-6 py-3 text-left text-xs font-medium text-gray-500 uppercase tracking-wider cursor-pointer hover:bg-gray-100"
                onClick={() => handleSort('address')}
              >
                Address {sortConfig.key === 'address' && (sortConfig.direction === 'asc' ? '↑' : '↓')}
              </th>
              <th className="px-6 py-3 text-left text-xs font-medium text-gray-500 uppercase tracking-wider">
                Beds/Baths
              </th>
              <th
                className="px-6 py-3 text-left text-xs font-medium text-gray-500 uppercase tracking-wider cursor-pointer hover:bg-gray-100"
                onClick={() => handleSort('current_rent')}
              >
                Current Rent {sortConfig.key === 'current_rent' && (sortConfig.direction === 'asc' ? '↑' : '↓')}
              </th>
              <th className="px-6 py-3 text-left text-xs font-medium text-gray-500 uppercase tracking-wider">
                Suggested Rent
              </th>
              <th className="px-6 py-3 text-left text-xs font-medium text-gray-500 uppercase tracking-wider">
                Uplift %
              </th>
              <th className="px-6 py-3 text-left text-xs font-medium text-gray-500 uppercase tracking-wider">
                Actions
              </th>
            </tr>
          </thead>
          <tbody className="bg-white divide-y divide-gray-200">
            {paginatedProperties.map((property) => (
              <tr key={property.id} className="table-row">
                <td className="px-6 py-4 whitespace-nowrap">
                  <input
                    type="checkbox"
                    className="rounded"
                    checked={selectedProperties.has(property.id)}
                    onChange={(e) => {
                      const newSelected = new Set(selectedProperties);
                      if (e.target.checked) {
                        newSelected.add(property.id);
                      } else {
                        newSelected.delete(property.id);
                      }
                      setSelectedProperties(newSelected);
                    }}
                  />
                </td>
                <td className="px-6 py-4 whitespace-nowrap text-sm font-medium text-gray-900">
                  {property.address}
                </td>
                <td className="px-6 py-4 whitespace-nowrap text-sm text-gray-500">
                  {property.bedrooms}bd / {property.bathrooms}ba
                </td>
                <td className="px-6 py-4 whitespace-nowrap text-sm text-gray-900">
                  ${property.current_rent.toLocaleString()}
                </td>
                <td className="px-6 py-4 whitespace-nowrap text-sm text-gray-900">
                  {/* This would come from optimization results */}
                  <span className="text-gray-500">Calculate</span>
                </td>
                <td className="px-6 py-4 whitespace-nowrap text-sm text-gray-900">
                  {/* This would come from optimization results */}
                  <span className="text-gray-500">0%</span>
                </td>
                <td className="px-6 py-4 whitespace-nowrap text-sm font-medium">
                  <button className="text-primary-600 hover:text-primary-900 mr-2">
                    Edit
                  </button>
                  <button className="text-red-600 hover:text-red-900">
                    Delete
                  </button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      {/* Pagination */}
      {totalPages > 1 && (
        <div className="px-6 py-3 flex items-center justify-between border-t border-gray-200">
          <div className="flex-1 flex justify-between sm:hidden">
            <button className="btn-secondary">Previous</button>
            <button className="btn-secondary">Next</button>
          </div>
          <div className="hidden sm:flex-1 sm:flex sm:items-center sm:justify-between">
            <div>
              <p className="text-sm text-gray-700">
                Showing <span className="font-medium">{(currentPage - 1) * itemsPerPage + 1}</span> to{' '}
                <span className="font-medium">
                  {Math.min(currentPage * itemsPerPage, properties.length)}
                </span>{' '}
                of <span className="font-medium">{properties.length}</span> results
              </p>
            </div>
            <div>
              <nav className="relative z-0 inline-flex rounded-md shadow-sm -space-x-px">
                <button className="btn-secondary">Previous</button>
                <button className="btn-secondary">Next</button>
              </nav>
            </div>
          </div>
        </div>
      )}
    </div>
  );
};

// Main Dashboard Component
const Dashboard: React.FC = () => {
  const [portfolios, setPortfolios] = useState<Portfolio[]>([]);
  const [selectedPortfolio, setSelectedPortfolio] = useState<Portfolio | null>(null);
  const [properties, setProperties] = useState<Property[]>([]);
  const [metrics, setMetrics] = useState<MetricCard[]>([]);
  const [loading, setLoading] = useState(true);
  const [optimizing, setOptimizing] = useState(false);
  const { user } = useAuthContext();
  const navigate = useNavigate();

  useEffect(() => {
    loadDashboardData();
  }, []);

  const loadDashboardData = async () => {
    try {
      setLoading(true);

      // Load portfolios
      const portfoliosData = await ApiService.getPortfolios();
      setPortfolios(portfoliosData);

      if (portfoliosData.length > 0) {
        const portfolio = portfoliosData[0];
        setSelectedPortfolio(portfolio);

        // Load properties for selected portfolio
        const propertiesData = await ApiService.getPortfolioProperties(portfolio.id);
        setProperties(propertiesData);

        // Load metrics
        const metricsData = await ApiService.getDashboardMetrics(portfolio.id);
        setMetrics([
          {
            title: 'Total Units',
            value: metricsData.total_units || propertiesData.length,
            icon: '🏠',
            description: 'Properties in portfolio',
          },
          {
            title: 'Avg Uplift %',
            value: `${metricsData.avg_uplift || '0'}%`,
            change: metricsData.avg_uplift || 0,
            changeType: 'increase',
            icon: '📈',
            description: 'Average rent increase potential',
          },
          {
            title: 'Projected Gain $',
            value: `$${metricsData.projected_gain || '0'}`,
            change: 12.5,
            changeType: 'increase',
            icon: '💰',
            description: 'Annual revenue increase',
          },
          {
            title: 'Occupancy Rate',
            value: `${metricsData.occupancy_rate || '95'}%`,
            change: 2.1,
            changeType: 'increase',
            icon: '📊',
            description: 'Current occupancy rate',
          },
        ]);
      }
    } catch (error) {
      console.error('Failed to load dashboard data:', error);
      toast.error('Failed to load dashboard data');
    } finally {
      setLoading(false);
    }
  };

  const handleRunOptimization = async () => {
    if (!selectedPortfolio) {
      toast.error('Please select a portfolio first');
      return;
    }

    try {
      setOptimizing(true);
      const result = await ApiService.runOptimization(selectedPortfolio.id);

      toast.success('Optimization completed successfully!');
      // Reload data to show new recommendations
      loadDashboardData();
    } catch (error) {
      console.error('Optimization failed:', error);
      toast.error('Optimization failed. Please try again.');
    } finally {
      setOptimizing(false);
    }
  };

  if (loading) {
    return (
      <Layout>
        <div className="flex items-center justify-center h-64">
          <div className="spinner"></div>
        </div>
      </Layout>
    );
  }

  return (
    <Layout>
      <Routes>
        <Route path="/" element={<DashboardOverview
          portfolios={portfolios}
          selectedPortfolio={selectedPortfolio}
          onPortfolioSelect={setSelectedPortfolio}
          metrics={metrics}
          properties={properties}
          onRunOptimization={handleRunOptimization}
          optimizing={optimizing}
        />} />
        <Route path="/portfolios/*" element={<PortfoliosPage />} />
        <Route path="/reports" element={<ReportsPage />} />
        <Route path="/analytics" element={<AnalyticsPage />} />
        <Route path="/settings" element={<SettingsPage />} />
      </Routes>
    </Layout>
  );
};

// Dashboard Overview Component
interface DashboardOverviewProps {
  portfolios: Portfolio[];
  selectedPortfolio: Portfolio | null;
  onPortfolioSelect: (portfolio: Portfolio) => void;
  metrics: MetricCard[];
  properties: Property[];
  onRunOptimization: () => void;
  optimizing: boolean;
}

const DashboardOverview: React.FC<DashboardOverviewProps> = ({
  portfolios,
  selectedPortfolio,
  onPortfolioSelect,
  metrics,
  properties,
  onRunOptimization,
  optimizing,
}) => {
  return (
    <div className="space-y-6">
      {/* Portfolio Selector */}
      <div className="flex items-center justify-between">
        <div className="flex items-center space-x-4">
          <label htmlFor="portfolio-select" className="text-sm font-medium text-gray-700">
            Portfolio:
          </label>
          <select
            id="portfolio-select"
            value={selectedPortfolio?.id || ''}
            onChange={(e) => {
              const portfolio = portfolios.find(p => p.id === parseInt(e.target.value));
              if (portfolio) onPortfolioSelect(portfolio);
            }}
            className="input-field"
          >
            <option value="">Select a portfolio...</option>
            {portfolios.map((portfolio) => (
              <option key={portfolio.id} value={portfolio.id}>
                {portfolio.name} ({portfolio.property_count} properties)
              </option>
            ))}
          </select>
        </div>

        <button
          onClick={onRunOptimization}
          disabled={optimizing || !selectedPortfolio}
          className={`btn-primary ${optimizing ? 'opacity-50 cursor-not-allowed' : ''}`}
        >
          {optimizing ? (
            <>
              <div className="spinner mr-2"></div>
              Optimizing...
            </>
          ) : (
            <>
              🚀 Run Optimization
            </>
          )}
        </button>
      </div>

      {/* Metric Cards */}
      {selectedPortfolio && (
        <>
          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-6">
            {metrics.map((metric, index) => (
              <MetricCardComponent key={index} metric={metric} />
            ))}
          </div>

          {/* Properties Table */}
          <PropertiesTable properties={properties} />

          {/* Charts Section */}
          <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
            <div className="card">
              <h3 className="text-lg font-medium text-gray-900 mb-4">Rent Trends</h3>
              <div className="h-64 flex items-center justify-center text-gray-500">
                📈 Chart will be rendered here with Recharts
              </div>
            </div>

            <div className="card">
              <h3 className="text-lg font-medium text-gray-900 mb-4">Risk Distribution</h3>
              <div className="h-64 flex items-center justify-center text-gray-500">
                🥧 Chart will be rendered here with Recharts
              </div>
            </div>
          </div>

          {/* Recent Reports Carousel */}
          <div className="card">
            <h3 className="text-lg font-medium text-gray-900 mb-4">Recent Reports</h3>
            <div className="flex space-x-4 overflow-x-auto pb-4">
              {[1, 2, 3].map((report) => (
                <div key={report} className="flex-shrink-0 w-64 bg-gray-50 rounded-lg p-4">
                  <div className="aspect-w-16 aspect-h-9 bg-gray-200 rounded mb-3"></div>
                  <h4 className="font-medium text-gray-900">Weekly Report #{report}</h4>
                  <p className="text-sm text-gray-500">Generated 2 days ago</p>
                  <p className="text-sm text-primary-600">Uplift: 8%</p>
                  <button className="btn-primary text-sm mt-2 w-full">
                    Download PDF
                  </button>
                </div>
              ))}
            </div>
          </div>
        </>
      )}

      {!selectedPortfolio && (
        <div className="text-center py-12">
          <div className="text-gray-400 mb-4">
            <svg className="mx-auto h-24 w-24" fill="none" viewBox="0 0 24 24" stroke="currentColor">
              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={1} d="M19 21V5a2 2 0 00-2-2H7a2 2 0 00-2 2v16m14 0h2m-2 0h-5m-9 0H3m2 0h5M9 7h1m-1 4h1m4-4h1m-1 4h1m-5 10v-5a1 1 0 011-1h2a1 1 0 011 1v5m-4 0h4" />
            </svg>
          </div>
          <h3 className="text-lg font-medium text-gray-900 mb-2">No Portfolio Selected</h3>
          <p className="text-gray-500 mb-4">
            Select a portfolio from the dropdown above to view your properties and optimization results.
          </p>
          <button className="btn-primary">
            Create Your First Portfolio
          </button>
        </div>
      )}
    </div>
  );
};

export default Dashboard;