import api from './api';

const TOKEN_KEY = 'safeguardAccessToken';
const USER_KEY = 'safeguardAuthUser';

export interface AuthUser {
  id: number;
  email: string;
  auth_provider: string;
}

export interface AuthResponse {
  token: string;
  user: AuthUser;
}

const storeAuth = (payload: AuthResponse) => {
  localStorage.setItem(TOKEN_KEY, payload.token);
  localStorage.setItem(USER_KEY, JSON.stringify(payload.user));
  localStorage.setItem('safeguardDemoUserMode', 'authenticated_free');
};

export const auth = {
  tokenKey: TOKEN_KEY,

  getToken() {
    return localStorage.getItem(TOKEN_KEY);
  },

  getUser(): AuthUser | null {
    const raw = localStorage.getItem(USER_KEY);
    if (!raw) return null;
    try {
      return JSON.parse(raw) as AuthUser;
    } catch {
      return null;
    }
  },

  async signIn(email: string, password: string) {
    const { data } = await api.post<AuthResponse>('/auth/login', { email, password });
    storeAuth(data);
    return data.user;
  },

  async signUp(name: string, email: string, password: string) {
    const { data } = await api.post<AuthResponse>('/auth/register', { name, email, password });
    storeAuth(data);
    return data.user;
  },

  async createDevToken(email: string) {
    const { data } = await api.post<AuthResponse>('/auth/dev-token', { email });
    storeAuth(data);
    return data.user;
  },

  useToken(token: string) {
    localStorage.setItem(TOKEN_KEY, token.trim());
    localStorage.setItem('safeguardDemoUserMode', 'authenticated_free');
  },

  signOut() {
    localStorage.removeItem(TOKEN_KEY);
    localStorage.removeItem(USER_KEY);
  },
};
