export type User = {
  user_id: number;
  username: string;
  email: string;
  full_name: string;
  is_active: boolean;
  user_type?: string;
  influencer_code?: string | null;
};

export type AuthResponse = {
  success: boolean;
  message?: string;
  access_token: string;
  user: User;
};
