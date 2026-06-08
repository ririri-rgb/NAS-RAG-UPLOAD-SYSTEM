import { NavLink } from 'react-router-dom';
import {
  LayoutDashboard,
  Upload,
  FileText,
  MessageSquare,
  Shield,
} from 'lucide-react';
import { useAuthStore } from '../../stores/authStore';

const navItems = [
  { to: '/', icon: LayoutDashboard, label: 'ダッシュボード' },
  { to: '/upload', icon: Upload, label: 'アップロード' },
  { to: '/documents', icon: FileText, label: '文書一覧' },
  { to: '/chat', icon: MessageSquare, label: 'RAGチャット' },
];

export function Sidebar() {
  const user = useAuthStore((state) => state.user);
  const visibleNavItems = user?.role === 'admin'
    ? [...navItems, { to: '/admin/deleted-documents', icon: Shield, label: '削除済み文書' }]
    : navItems;

  return (
    <aside className="flex w-60 flex-col border-r border-slate-800 bg-slate-900">
      <div className="flex h-16 items-center gap-2 border-b border-slate-800 px-5">
        <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-indigo-500/20">
          <FileText className="h-4 w-4 text-indigo-400" />
        </div>
        <span className="text-sm font-bold tracking-tight text-slate-100">
          DocManager
        </span>
      </div>

      <nav className="flex-1 space-y-1 p-3">
        {visibleNavItems.map((item) => (
          <NavLink
            key={item.to}
            to={item.to}
            end={item.to === '/'}
            className={({ isActive }) =>
              `flex items-center gap-3 rounded-lg px-3 py-2.5 text-sm font-medium transition ${
                isActive
                  ? 'bg-indigo-500/10 text-indigo-400'
                  : 'text-slate-400 hover:bg-slate-800 hover:text-slate-200'
              }`
            }
          >
            <item.icon className="h-4 w-4" />
            {item.label}
          </NavLink>
        ))}
      </nav>
    </aside>
  );
}
