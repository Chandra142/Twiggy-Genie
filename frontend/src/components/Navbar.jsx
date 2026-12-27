import { Link, useLocation, useNavigate } from 'react-router-dom';
import { LogOut, MessageSquare, Package, User, Utensils } from 'lucide-react';
import { useAuth } from '../context/AuthContext';

export function Navbar() {
  const { user, isAuthenticated, logout } = useAuth();
  const location = useLocation();
  const navigate = useNavigate();

  const handleLogout = async () => {
    await logout();
    navigate('/auth');
  };

  const navClass = (path) =>
    `inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-sm font-medium transition-colors ${
      location.pathname === path
        ? 'bg-orange-50 text-orange-700'
        : 'text-stone-600 hover:bg-stone-100 hover:text-stone-900'
    }`;

  return (
    <header className="sticky top-0 z-30 border-b border-stone-200 bg-white">
      <div className="mx-auto flex h-14 max-w-7xl items-center justify-between px-4">
        <Link to="/" className="flex items-center gap-2 font-bold text-stone-900">
          <span className="flex h-8 w-8 items-center justify-center rounded-lg bg-orange-600 text-white">
            <Utensils className="h-4 w-4" />
          </span>
          <span className="tracking-tight">Twiggy Genie</span>
        </Link>

        {isAuthenticated ? (
          <div className="flex items-center gap-1 sm:gap-2">
            <Link to="/chat" className={navClass('/chat')}>
              <MessageSquare className="h-4 w-4" />
              <span className="hidden sm:inline">Genie</span>
            </Link>
            <Link to="/orders" className={navClass('/orders')}>
              <Package className="h-4 w-4" />
              <span className="hidden sm:inline">Orders</span>
            </Link>
            <Link to="/profile" className={navClass('/profile')}>
              <User className="h-4 w-4" />
              <span className="hidden sm:inline">{user?.diet?.toUpperCase()}</span>
            </Link>
            <button
              type="button"
              onClick={handleLogout}
              className="inline-flex items-center gap-1 rounded-lg px-2.5 py-1.5 text-sm text-stone-500 hover:bg-stone-100 hover:text-stone-800"
              title="Log out"
            >
              <LogOut className="h-4 w-4" />
            </button>
          </div>
        ) : (
          <div className="flex items-center gap-2">
            <Link
              to="/auth"
              className="rounded-lg px-3 py-1.5 text-sm font-medium text-stone-700 hover:bg-stone-100"
            >
              Log in
            </Link>
            <Link
              to="/auth?mode=register"
              className="rounded-lg bg-orange-600 px-3.5 py-1.5 text-sm font-medium text-white hover:bg-orange-700"
            >
              Get started
            </Link>
          </div>
        )}
      </div>
    </header>
  );
}
