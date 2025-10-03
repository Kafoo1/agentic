import React from 'react';
import { BrowserRouter as Router, Routes, Route, Navigate } from 'react-router-dom';
import { ClerkProvider } from '@clerk/clerk-react';
import { ToastContainer } from 'react-toastify';
import 'react-toastify/dist/ReactToastify.css';
import './index.css';

// Import pages
import LandingPage from './pages/LandingPage';
import LoginPage from './pages/LoginPage';
import SignupPage from './pages/SignupPage';
import Dashboard from './pages/Dashboard';
import ProtectedRoute from './components/ProtectedRoute';

// Import contexts
import { AuthProvider } from './context/AuthContext';

// Clerk configuration - Use demo mode if no valid key is provided
const clerkPubKey = process.env.REACT_APP_CLERK_PUBLISHABLE_KEY || 'your-clerk-publishable-key';
const useClerk = clerkPubKey && clerkPubKey !== 'your-clerk-publishable-key';

function App() {
  const appContent = (
    <AuthProvider>
      <Router>
        <div className="App min-h-screen bg-gray-50">
          <Routes>
            {/* Public routes */}
            <Route path="/" element={<LandingPage />} />
            <Route path="/login" element={<LoginPage />} />
            <Route path="/signup" element={<SignupPage />} />

            {/* Protected routes - bypass authentication in demo mode */}
            <Route
              path="/dashboard/*"
              element={
                useClerk ? (
                  <ProtectedRoute>
                    <Dashboard />
                  </ProtectedRoute>
                ) : (
                  <Dashboard />
                )
              }
            />

            {/* Catch all route - redirect to landing */}
            <Route path="*" element={<Navigate to="/" replace />} />
          </Routes>

          {/* Toast notifications */}
          <ToastContainer
            position="top-right"
            autoClose={5000}
            hideProgressBar={false}
            newestOnTop
            closeOnClick
            rtl={false}
            pauseOnFocusLoss
            draggable
            pauseOnHover
            theme="light"
          />
        </div>
      </Router>
    </AuthProvider>
  );

  // Only wrap with ClerkProvider if we have a valid key
  return useClerk ? (
    <ClerkProvider publishableKey={clerkPubKey}>
      {appContent}
    </ClerkProvider>
  ) : (
    appContent
  );
}

export default App;