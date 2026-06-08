import { LogOut, User } from 'lucide-react';
import { useAuthStore } from '../../stores/authStore';
import { useNavigate } from 'react-router-dom';

export function Header() {
  const user = useAuthStore((s) => s.user);
  const logout = useAuthStore((s) => s.logout);
  const navigate = useNavigate();

  const handleLogout = () => {
    logout();
    navigate('/login');
  };

  return (
    <header className="flex h-16 items-center justify-end gap-4 border-b border-slate-800 bg-slate-900 px-6">
      {user && (
        <div className="flex items-center gap-3">
          <div className="flex items-center gap-2 rounded-lg bg-slate-800 px-3 py-1.5">
            <User className="h-4 w-4 text-slate-400" />
            <span className="text-sm text-slate-300">{user.username}</span>
            <span className="rounded bg-indigo-500/20 px-1.5 py-0.5 text-xs text-indigo-400">
              {user.role}
            </span>
          </div>
          <button
            type="button"
            onClick={handleLogout}
            className="flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-sm text-slate-400 transition hover:bg-slate-800 hover:text-slate-200"
          >
            <LogOut className="h-4 w-4" />
            ログアウト
          </button>
        </div>
      )}
    </header>
  );
}
