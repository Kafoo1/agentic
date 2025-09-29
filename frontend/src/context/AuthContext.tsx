import React, { createContext, useContext, useEffect, useState } from 'react';
import { User as ClerkUser, useAuth, useUser } from '@clerk/clerk-react';
import ApiService from '../services/api';
import { User, AuthState } from '../types';

interface AuthContextType extends AuthState {
  login: (email: string, password: string) => Promise<void>;
  signup: (userData: { name: string; email: string; password: string }) => Promise<void>;
  logout: () => Promise<void>;
  clerkUser: ClerkUser | null;
}

const AuthContext = createContext<AuthContextType | undefined>(undefined);

export const useAuthContext = () => {
  const context = useContext(AuthContext);
  if (context === undefined) {
    throw new Error('useAuthContext must be used within an AuthProvider');
  }
  return context;
};

interface AuthProviderProps {
  children: React.ReactNode;
}

export const AuthProvider: React.FC<AuthProviderProps> = ({ children }) => {
  const { user: clerkUser, isLoaded, isSignedIn, signOut } = useUser();
  const { getToken } = useAuth();
  const [user, setUser] = useState<User | null>(null);
  const [isLoading, setIsLoading] = useState(true);

  // Load user data when Clerk user changes
  useEffect(() => {
    const loadUser = async () => {
      if (isLoaded) {
        if (isSignedIn && clerkUser) {
          try {
            // Get JWT token from our backend
            const token = await getToken();
            if (token) {
              localStorage.setItem('auth_token', token);

              // Get user data from our backend
              const userData = await ApiService.getCurrentUser();
              setUser({
                id: userData.id,
                email: userData.email,
                name: userData.name,
                avatar: userData.avatar,
                createdAt: userData.created_at,
              });
            }
          } catch (error) {
            console.error('Failed to load user data:', error);
            // If backend call fails, use Clerk data as fallback
            setUser({
              id: clerkUser.id,
              email: clerkUser.primaryEmailAddress?.emailAddress || '',
              name: clerkUser.fullName || clerkUser.firstName || '',
              avatar: clerkUser.imageUrl,
              createdAt: clerkUser.createdAt?.toISOString() || new Date().toISOString(),
            });
          }
        } else {
          setUser(null);
          localStorage.removeItem('auth_token');
        }
        setIsLoading(false);
      }
    };

    loadUser();
  }, [isLoaded, isSignedIn, clerkUser, getToken]);

  const login = async (email: string, password: string) => {
    setIsLoading(true);
    try {
      const response = await ApiService.login(email, password);
      const token = response.token || response.access_token;

      if (token) {
        localStorage.setItem('auth_token', token);
        // Refresh user data
        const userData = await ApiService.getCurrentUser();
        setUser({
          id: userData.id,
          email: userData.email,
          name: userData.name,
          avatar: userData.avatar,
          createdAt: userData.created_at,
        });
      }
    } catch (error) {
      console.error('Login failed:', error);
      throw error;
    } finally {
      setIsLoading(false);
    }
  };

  const signup = async (userData: { name: string; email: string; password: string }) => {
    setIsLoading(true);
    try {
      const response = await ApiService.signup(userData);
      const token = response.token || response.access_token;

      if (token) {
        localStorage.setItem('auth_token', token);
        // Refresh user data
        const userInfo = await ApiService.getCurrentUser();
        setUser({
          id: userInfo.id,
          email: userInfo.email,
          name: userInfo.name,
          avatar: userInfo.avatar,
          createdAt: userInfo.created_at,
        });
      }
    } catch (error) {
      console.error('Signup failed:', error);
      throw error;
    } finally {
      setIsLoading(false);
    }
  };

  const logout = async () => {
    setIsLoading(true);
    try {
      await ApiService.logout();
      localStorage.removeItem('auth_token');
      setUser(null);
      await signOut();
    } catch (error) {
      console.error('Logout failed:', error);
      // Even if API call fails, clear local state
      localStorage.removeItem('auth_token');
      setUser(null);
      await signOut();
    } finally {
      setIsLoading(false);
    }
  };

  const value: AuthContextType = {
    user,
    isLoading,
    isAuthenticated: isSignedIn && user !== null,
    login,
    signup,
    logout,
    clerkUser,
  };

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
};