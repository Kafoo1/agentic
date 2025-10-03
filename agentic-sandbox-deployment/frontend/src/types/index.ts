// API Response Types
import React from 'react';
export interface ApiResponse<T> {
  data?: T;
  message?: string;
  error?: string;
  status: number;
}

// Authentication Types
export interface User {
  id: string;
  email: string;
  name?: string;
  avatar?: string;
  createdAt: string;
}

export interface AuthState {
  user: User | null;
  isLoading: boolean;
  isAuthenticated: boolean;
}

// Portfolio Types
export interface Portfolio {
  id: number;
  name: string;
  description?: string;
  target_uplift: number;
  current_occupancy: number;
  is_active: boolean;
  property_count: number;
  created_at: string;
}

export interface Property {
  id: number;
  address: string;
  bedrooms: number;
  bathrooms: number;
  square_feet?: number;
  property_type: string;
  current_rent: number;
  portfolio_id: number;
  created_at: string;
}

// Optimization Types
export interface OptimizationRecommendation {
  recommendation_id: number;
  property_id: number;
  property_address: string;
  current_rent: number;
  recommended_rent: number;
  uplift_percentage: number;
  risk_level: 'low' | 'medium' | 'high';
  implementation_timeline: string;
  is_approved: boolean;
  is_implemented: boolean;
  created_at: string;
}

export interface OptimizationRun {
  run_id: number;
  portfolio_id: number;
  status: 'pending' | 'running' | 'completed' | 'failed';
  started_at?: string;
  completed_at?: string;
  progress?: number;
  error_message?: string;
  recommendation_count: number;
}

// Report Types
export interface Report {
  report_id: string;
  portfolio_id: number;
  format: 'pdf' | 'html';
  size_bytes: number;
  generated_at: string;
  download_url?: string;
}

export interface EmailReportRequest {
  portfolio_id: number;
  recipient_email: string;
  format: 'pdf' | 'html';
  custom_message?: string;
}

// Dashboard Types
export interface MetricCard {
  title: string;
  value: string | number;
  change?: number;
  changeType?: 'increase' | 'decrease' | 'neutral';
  icon: string;
  description?: string;
}

export interface ChartData {
  name: string;
  current: number;
  recommended: number;
  uplift: number;
}

// API Request Types
export interface CreatePortfolioRequest {
  name: string;
  description?: string;
  target_uplift?: number;
  current_occupancy?: number;
  properties?: CreatePropertyRequest[];
}

export interface CreatePropertyRequest {
  address: string;
  bedrooms: number;
  bathrooms: number;
  square_feet?: number;
  property_type?: string;
  current_rent: number;
}

export interface OptimizePortfolioRequest {
  portfolio_id: number;
}

// Form Types
export interface LoginFormData {
  email: string;
  password: string;
}

export interface SignupFormData {
  name: string;
  email: string;
  password: string;
  confirmPassword: string;
}

export interface PortfolioFormData {
  name: string;
  description?: string;
  target_uplift: number;
  current_occupancy: number;
}

export interface ContactFormData {
  name: string;
  email: string;
  message: string;
}

// Table Types
export interface TableColumn<T> {
  key: keyof T;
  label: string;
  sortable?: boolean;
  render?: (value: any, item: T) => React.ReactNode;
}

export interface SortConfig {
  key: string;
  direction: 'asc' | 'desc';
}

export interface PaginationConfig {
  currentPage: number;
  totalPages: number;
  totalItems: number;
  itemsPerPage: number;
}

// Navigation Types
export interface NavItem {
  id: string;
  label: string;
  icon: string;
  path: string;
  badge?: number;
}

// Notification Types
export interface NotificationData {
  id: string;
  type: 'success' | 'error' | 'warning' | 'info';
  title: string;
  message: string;
  timestamp: string;
  read?: boolean;
}

// CSV Upload Types
export interface CSVValidationError {
  row: number;
  field?: string;
  message: string;
}

export interface CSVUploadResult {
  success: boolean;
  portfolio?: Portfolio;
  errors?: CSVValidationError[];
  warnings?: string[];
}

// Chart Types
export interface RentTrendData {
  date: string;
  current_rent: number;
  market_average: number;
  occupancy_rate: number;
}

export interface RiskDistributionData {
  risk_level: string;
  count: number;
  percentage: number;
}

// Settings Types
export interface UserSettings {
  notifications: {
    email_reports: boolean;
    optimization_complete: boolean;
    weekly_digest: boolean;
  };
  preferences: {
    default_uplift_target: number;
    risk_tolerance: 'low' | 'medium' | 'high';
    report_format: 'pdf' | 'html';
  };
}

// Hook Types
export interface UseApiState<T> {
  data: T | null;
  loading: boolean;
  error: string | null;
  refetch: () => Promise<void>;
}

// Component Prop Types
export interface BaseComponentProps {
  className?: string;
  children?: React.ReactNode;
}

export interface ModalProps extends BaseComponentProps {
  isOpen: boolean;
  onClose: () => void;
  title?: string;
}

export interface ConfirmDialogProps extends ModalProps {
  message: string;
  confirmText?: string;
  cancelText?: string;
  onConfirm: () => void;
  variant?: 'danger' | 'warning' | 'info';
}