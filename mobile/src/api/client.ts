import axios, { AxiosError, AxiosInstance } from 'axios';

import { getApiBaseUrl } from '@/src/config/env';

let authToken: string | null = null;

export function setAuthToken(token: string | null) {
  authToken = token;
}

export function joinUrl(baseUrl: string, path: string): string {
  const normalizedPath = path.startsWith('/') ? path : `/${path}`;
  const normalizedBase = baseUrl.replace(/\/+$/, '');
  return `${normalizedBase}${normalizedPath}`;
}

function createClient(prefix: '/v1' | '/api'): AxiosInstance {
  const client = axios.create({
    baseURL: joinUrl(getApiBaseUrl(), prefix),
    headers: {
      'Content-Type': 'application/json',
    },
    timeout: 30000,
  });

  client.interceptors.request.use((config) => {
    if (authToken) {
      config.headers.Authorization = `Bearer ${authToken}`;
    }
    return config;
  });

  return client;
}

export const v1Client = createClient('/v1');
export const apiClient = createClient('/api');

export function getErrorMessage(error: unknown): string {
  if (axios.isAxiosError(error)) {
    const axiosError = error as AxiosError<{ detail?: string | { msg: string }[]; message?: string }>;
    const data = axiosError.response?.data;

    if (typeof data?.detail === 'string') {
      return data.detail;
    }

    if (Array.isArray(data?.detail) && data.detail[0]?.msg) {
      return data.detail[0].msg;
    }

    if (typeof data?.message === 'string') {
      return data.message;
    }

    if (axiosError.message) {
      return axiosError.message;
    }
  }

  if (error instanceof Error) {
    return error.message;
  }

  return 'Something went wrong';
}
