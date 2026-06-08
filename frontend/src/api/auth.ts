import apiClient from './axios';
import type { LoginResponse, User } from '../types/auth';

export async function loginAPI(username: string, password: string): Promise<LoginResponse> {
  // Backend uses OAuth2PasswordRequestForm (form-encoded)
  const formData = new URLSearchParams();
  formData.append('username', username);
  formData.append('password', password);

  const { data } = await apiClient.post<LoginResponse>('/auth/login', formData, {
    headers: { 'Content-Type': 'application/x-www-form-urlencoded' },
  });
  return data;
}

export async function getCurrentUser(): Promise<User> {
  const { data } = await apiClient.get<User>('/users/me');
  return data;
}
