// Check if we're using Clerk (has valid publishable key)
const useClerk = process.env.REACT_APP_CLERK_PUBLISHABLE_KEY &&
                 process.env.REACT_APP_CLERK_PUBLISHABLE_KEY !== 'your-clerk-publishable-key';

import React from 'react';
import { Navigate, useLocation } from 'react-router-dom';
import { useAuth } from '@clerk/clerk-react';

interface ProtectedRouteProps {
  children: React.ReactNode;
}

const ProtectedRoute: React.FC<ProtectedRouteProps> = ({ children }) => {
  const location = useLocation();

  // Always call hooks first, then conditionally use their values
  const { isSignedIn, isLoaded } = useAuth();

  // If not using Clerk, allow access (demo mode)
  if (!useClerk) {
    return <>{children}</>;
  }

  // Use Clerk authentication

  // Show loading spinner while Clerk is loading
  if (!isLoaded) {
    return (
      <div className="min-h-screen flex items-center justify-center">
        <div className="spinner"></div>
      </div>
    );
  }

  // Redirect to login if not authenticated
  if (!isSignedIn) {
    return <Navigate to="/login" state={{ from: location }} replace />;
  }

  // Render protected content
  return <>{children}</>;
};

export default ProtectedRoute;