import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { loginAPI, getCurrentUser } from '../api/auth';
import { useAuthStore } from '../stores/authStore';
import type { User } from '../types/auth';

export function useLoginMutation() {
  const setAuth = useAuthStore((s) => s.setAuth);
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: ({ username, password }: { username: string; password: string }) =>
      loginAPI(username, password),
    onSuccess: async (data) => {
      // Temporarily set token to fetch user
      useAuthStore.getState().setAuth(data.access_token, {} as User);
      const user = await getCurrentUser();
      setAuth(data.access_token, user);
      queryClient.invalidateQueries({ queryKey: ['me'] });
    },
  });
}

export function useCurrentUser() {
  const isAuthenticated = useAuthStore((s) => s.isAuthenticated);

  return useQuery({
    queryKey: ['me'],
    queryFn: getCurrentUser,
    enabled: isAuthenticated,
    staleTime: 5 * 60 * 1000,
  });
}
