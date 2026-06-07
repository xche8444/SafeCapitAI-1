import { v1Client } from '@/src/api/client';
import type { AuthResponse, User } from '@/src/types/user';

type LoginPayload = {
  email: string;
  password: string;
  influencerCode?: string;
};

export async function login(payload: LoginPayload): Promise<AuthResponse> {
  const { data } = await v1Client.post<AuthResponse>('/login', {
    email: payload.email,
    password: payload.password,
    influencer_code: payload.influencerCode ?? null,
  });

  return data;
}

export async function getCurrentUser(username: string): Promise<User> {
  const { data } = await v1Client.get<User>(`/users/${username}`);
  return data;
}

export async function logout(): Promise<void> {
  await v1Client.post('/logout');
}
