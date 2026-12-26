import { useAuth } from "../context/AuthContext";
import { Link, NavLink } from "react-router-dom";

export default function Navbar() {
  const { user, logout } = useAuth();

  return (
    <aside className="w-full bg-ink px-4 py-4 text-white md:sticky md:top-0 md:flex md:h-screen md:min-h-0 md:w-56 md:shrink-0 md:flex-col md:px-4 md:py-6">
      <div className="flex min-w-0 items-center justify-between gap-2">
        <Link to="/dashboard" className="flex min-w-0 items-center gap-2.5">
          <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl bg-accent shadow-sm">
            <svg aria-hidden="true" viewBox="0 0 40 40" className="h-7 w-7" fill="none">
              <path d="M10 11 20 29" stroke="white" strokeWidth="3" strokeLinecap="round" />
              <path d="M20 29 30 11" stroke="white" strokeWidth="3" strokeLinecap="round" />
              <path d="M27 6h5v5" stroke="white" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round" />
              <circle cx="29.5" cy="8.5" r="1.5" fill="white" />
            </svg>
          </span>
          <span className="truncate text-base font-semibold tracking-tight sm:text-lg">VerbaTrace AI</span>
        </Link>

        <div className="flex min-w-0 shrink-0 items-center gap-2 md:hidden">
          <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-indigo-400/20 text-sm font-semibold text-indigo-200">
            {user?.name.charAt(0).toUpperCase()}
          </div>
          <span className="hidden max-w-[8rem] truncate text-xs font-medium sm:inline">{user?.name}</span>
          <button
            onClick={logout}
            className="rounded-lg px-2 py-2 text-xs text-slate-300 transition hover:bg-white/[0.07] hover:text-white"
          >
            Log out
          </button>
        </div>
      </div>

      <nav aria-label="Workspace" className="mt-4 flex max-w-full gap-2 overflow-x-auto pb-1 md:mt-10 md:flex-col md:overflow-visible md:pb-0">
        <p className="hidden px-3 text-[11px] font-semibold uppercase tracking-[0.16em] text-slate-500 md:block">
          Workspace
        </p>
        <NavLink
          to="/dashboard"
          className={({ isActive }) => `flex shrink-0 items-center gap-3 rounded-lg px-3 py-2.5 text-sm font-medium transition ${
            isActive
              ? "bg-accent text-white shadow-sm"
              : "text-slate-300 hover:bg-white/[0.08] hover:text-white"
          }`}
        >
          <span className="h-2 w-2 rounded-full bg-current opacity-80" />
          Overview
        </NavLink>
      </nav>

      <div className="mt-auto hidden border-t border-white/10 pt-5 md:block">
        <div className="hidden items-center gap-3 rounded-xl bg-white/[0.07] p-3 md:flex">
          <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-full bg-indigo-400/20 font-semibold text-indigo-200">
            {user?.name.charAt(0).toUpperCase()}
          </div>
          <div className="min-w-0">
            <p className="truncate text-sm font-medium">{user?.name}</p>
            <p className="truncate text-xs text-slate-400">{user?.email}</p>
          </div>
        </div>
        <button
          onClick={logout}
          className="mt-3 w-full rounded-lg px-3 py-2.5 text-left text-sm text-slate-300 transition hover:bg-white/[0.07] hover:text-white"
        >
          Log out
        </button>
      </div>
    </aside>
  );
}
