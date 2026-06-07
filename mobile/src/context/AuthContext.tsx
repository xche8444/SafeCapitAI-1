import * as SecureStore from 'expo-secure-store';
import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
  type ReactNode,
} from 'react';

import { getCurrentUser, login as loginRequest, logout as logoutRequest } from '@/src/api/auth';
import { setAuthToken } from '@/src/api/client';
import type { User } from '@/src/types/user';

const TOKEN_KEY = 'safecapitai_access_token';
const USERNAME_KEY = 'safecapitai_username';

type AuthContextValue = {
  user: User | null;
  accessToken: string | null;
  loading: boolean;
  login: (email: string, password: string) => Promise<void>;
  logout: () => Promise<void>;
};

const AuthContext = createContext<AuthContextValue | undefined>(undefined);

async function persistSession(token: string, username: string) {
  await SecureStore.setItemAsync(TOKEN_KEY, token);
  await SecureStore.setItemAsync(USERNAME_KEY, username);
}

async function clearSession() {
  await Promise.allSettled([
    SecureStore.deleteItemAsync(TOKEN_KEY),
    SecureStore.deleteItemAsync(USERNAME_KEY),
  ]);
}

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<User | null>(null);
  const [accessToken, setAccessToken] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);

  const restoreSession = useCallback(async () => {
    try {
      const savedToken = await SecureStore.getItemAsync(TOKEN_KEY);
      const savedUsername = await SecureStore.getItemAsync(USERNAME_KEY);

      if (!savedToken || !savedUsername) {
        return;
      }

      setAuthToken(savedToken);
      const currentUser = await getCurrentUser(savedUsername);
      setAccessToken(savedToken);
      setUser(currentUser);
    } catch {
      setAuthToken(null);
      setAccessToken(null);
      setUser(null);
      await clearSession();
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void restoreSession();
  }, [restoreSession]);

  const login = useCallback(async (email: string, password: string) => {
    const response = await loginRequest({ email, password });

    if (!response.success || !response.access_token || !response.user) {
      throw new Error(response.message || 'Login failed');
    }

    setAuthToken(response.access_token);
    setAccessToken(response.access_token);
    setUser(response.user);
    await persistSession(response.access_token, response.user.username);
  }, []);

  const logout = useCallback(async () => {
    const token = accessToken;

    // Clear local auth first so navigation can redirect immediately.
    setAuthToken(null);
    setAccessToken(null);
    setUser(null);
    await clearSession();

    if (!token) {
      return;
    }

    try {
      await logoutRequest();
    } catch {
      // Ignore network errors during logout.
    }
  }, [accessToken]);

  const value = useMemo(
    () => ({
      user,
      accessToken,
      loading,
      login,
      logout,
    }),
    [user, accessToken, loading, login, logout],
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth() {
  const context = useContext(AuthContext);

  if (!context) {
    throw new Error('useAuth must be used within an AuthProvider');
  }

  return context;
}
