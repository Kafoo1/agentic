import axios, { AxiosInstance, AxiosResponse } from 'axios';

// API Base URL - will be set based on environment
const API_BASE_URL = process.env.REACT_APP_API_URL || 'http://localhost:8000/api/v1';

// Create axios instance with default configuration
const apiClient: AxiosInstance = axios.create({
  baseURL: API_BASE_URL,
  timeout: 10000,
  headers: {
    'Content-Type': 'application/json',
  },
});

// Request interceptor to add auth token
apiClient.interceptors.request.use(
  (config) => {
    const token = localStorage.getItem('auth_token');
    if (token) {
      config.headers.Authorization = `Bearer ${token}`;
    }
    return config;
  },
  (error) => {
    return Promise.reject(error);
  }
);

// Response interceptor for error handling
apiClient.interceptors.response.use(
  (response: AxiosResponse) => response,
  (error) => {
    if (error.response?.status === 401) {
      // Token expired or invalid, redirect to login
      localStorage.removeItem('auth_token');
      window.location.href = '/login';
    }
    return Promise.reject(error);
  }
);

// API Service Class
export class ApiService {
  // Authentication endpoints
  static async login(email: string, password: string) {
    const response = await apiClient.post('/auth/login', { email, password });
    return response.data;
  }

  static async signup(userData: { name: string; email: string; password: string }) {
    const response = await apiClient.post('/auth/signup', userData);
    return response.data;
  }

  static async logout() {
    const response = await apiClient.post('/auth/logout');
    return response.data;
  }

  static async getCurrentUser() {
    const response = await apiClient.get('/auth/me');
    return response.data;
  }

  // Portfolio endpoints
  static async getPortfolios() {
    const response = await apiClient.get('/portfolio/portfolios');
    return response.data;
  }

  static async getPortfolio(portfolioId: number) {
    const response = await apiClient.get(`/portfolio/portfolios/${portfolioId}`);
    return response.data;
  }

  static async createPortfolio(portfolioData: any) {
    const response = await apiClient.post('/portfolio/portfolios', portfolioData);
    return response.data;
  }

  static async uploadPortfolioCSV(file: File, portfolioName: string) {
    const formData = new FormData();
    formData.append('file', file);
    formData.append('portfolio_name', portfolioName);

    const response = await apiClient.post('/portfolio/onboard/portfolio', formData, {
      headers: {
        'Content-Type': 'multipart/form-data',
      },
    });
    return response.data;
  }

  static async getPortfolioProperties(portfolioId: number) {
    const response = await apiClient.get(`/portfolio/portfolios/${portfolioId}/properties`);
    return response.data;
  }

  static async addPropertyToPortfolio(portfolioId: number, propertyData: any) {
    const response = await apiClient.post(`/portfolio/portfolios/${portfolioId}/properties`, propertyData);
    return response.data;
  }

  // Optimization endpoints
  static async runOptimization(portfolioId: number) {
    const response = await apiClient.post('/portfolio/run-optimization', { portfolio_id: portfolioId });
    return response.data;
  }

  static async getOptimizationRecommendations(portfolioId: number) {
    const response = await apiClient.get(`/portfolio/portfolios/${portfolioId}/recommendations`);
    return response.data;
  }

  static async getOptimizationStatus(runId: number) {
    const response = await apiClient.get(`/portfolio/optimization-runs/${runId}`);
    return response.data;
  }

  // Reporting endpoints
  static async generateReport(portfolioId: number, format: 'pdf' | 'html' = 'pdf') {
    const response = await apiClient.post('/reports/generate-report', {
      portfolio_id: portfolioId,
      format,
      include_charts: true,
    });
    return response.data;
  }

  static async emailReport(portfolioId: number, email: string, format: 'pdf' | 'html' = 'pdf') {
    const response = await apiClient.post('/reports/email-report', {
      portfolio_id: portfolioId,
      recipient_email: email,
      format,
    });
    return response.data;
  }

  static async downloadReport(reportId: string) {
    const response = await apiClient.get(`/reports/${reportId}/download`, {
      responseType: 'blob',
    });
    return response.data;
  }

  static async getReportPreview(portfolioId: number, format: 'pdf' | 'html' = 'html') {
    const response = await apiClient.get(`/portfolio/portfolios/${portfolioId}/report-preview`, {
      params: { format },
    });
    return response.data;
  }

  // Dashboard data endpoints
  static async getDashboardMetrics(portfolioId?: number) {
    const params = portfolioId ? { portfolio_id: portfolioId } : {};
    const response = await apiClient.get('/dashboard/metrics', { params });
    return response.data;
  }

  static async getRentTrends(portfolioId: number, months: number = 12) {
    const response = await apiClient.get(`/portfolio/portfolios/${portfolioId}/rent-trends`, {
      params: { months },
    });
    return response.data;
  }

  static async getRecentReports(limit: number = 5) {
    const response = await apiClient.get('/reports/recent', {
      params: { limit },
    });
    return response.data;
  }

  // Scheduler endpoints
  static async getSchedulerStatus() {
    const response = await apiClient.get('/scheduler/status');
    return response.data;
  }

  static async scheduleOptimization(portfolioId: number, scheduleTime?: string) {
    const response = await apiClient.post('/scheduler/schedule-optimization', {
      portfolio_id: portfolioId,
      schedule_time: scheduleTime,
    });
    return response.data;
  }

  static async getScheduledJobs() {
    const response = await apiClient.get('/scheduler/jobs');
    return response.data;
  }

  static async deleteScheduledJob(jobId: string) {
    const response = await apiClient.delete(`/scheduler/jobs/${jobId}`);
    return response.data;
  }

  // Health check
  static async healthCheck() {
    const response = await apiClient.get('/health');
    return response.data;
  }
}

// Export the configured axios instance for direct use if needed
export { apiClient };
export default ApiService;