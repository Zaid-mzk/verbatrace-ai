import { useAuth } from "../context/AuthContext";
import { Link } from "react-router-dom";

export default function Navbar() {
  const { user, logout } = useAuth();

  return (
    <aside className="flex w-full flex-col bg-ink px-5 py-6 text-white md:min-h-screen md:w-64 md:px-6">
      <Link to="/dashboard" className="flex items-center gap-3">
        <span className="flex h-10 w-10 items-center justify-center rounded-xl bg-accent text-lg font-bold">
          V
        </span>
        <span className="text-lg font-semibold tracking-tight">VerbaTrace AI</span>
      </Link>

      <div className="mt-10 flex items-center gap-3 rounded-xl bg-white/[0.07] p-3">
        <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-full bg-indigo-400/20 font-semibold text-indigo-200">
          {user?.name.charAt(0).toUpperCase()}
        </div>
        <div className="min-w-0">
          <p className="truncate text-sm font-medium">{user?.name}</p>
          <p className="truncate text-xs text-slate-400">{user?.email}</p>
        </div>
      </div>

      <div className="mt-8">
        <p className="px-3 text-[11px] font-semibold uppercase tracking-[0.16em] text-slate-500">
          Workspace
        </p>
        <div className="mt-3 flex items-center gap-3 rounded-lg bg-accent/20 px-3 py-2.5 text-sm font-medium text-indigo-100">
          <span className="h-2 w-2 rounded-full bg-indigo-300" />
          Overview
        </div>
      </div>

      <div className="mt-8 border-t border-white/10 pt-5 md:mt-auto">
        <button
          onClick={logout}
          className="w-full rounded-lg px-3 py-2.5 text-left text-sm text-slate-300 transition hover:bg-white/[0.07] hover:text-white"
        >
          Log out
        </button>
      </div>
    </aside>
  );
}
