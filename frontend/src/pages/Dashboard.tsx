import Navbar from "../components/Navbar";
import { useAuth } from "../context/AuthContext";

export default function Dashboard() {
  const { user } = useAuth();

  return (
    <div className="min-h-screen bg-canvas md:flex">
      <Navbar />
      <main className="flex-1 px-5 py-8 sm:px-8 lg:px-12 lg:py-12">
        <div className="mx-auto max-w-5xl">
          <div className="border-b border-slate-200 pb-7">
            <p className="text-sm font-medium text-accent">Your workspace</p>
            <h1 className="mt-2 text-3xl font-semibold tracking-tight text-ink">
              Good to have you here, {user?.name}.
            </h1>
            <p className="mt-2 text-sm text-slate-500">
              Your VerbaTrace AI account is ready.
            </p>
          </div>

          <section className="mt-8 rounded-2xl border border-slate-200/80 bg-white p-6 shadow-panel sm:p-8">
            <p className="text-xs font-semibold uppercase tracking-[0.14em] text-slate-400">
              Account
            </p>
            <h2 className="mt-2 text-lg font-semibold text-ink">Profile details</h2>
            <dl className="mt-6 grid gap-5 sm:grid-cols-2">
              <div>
                <dt className="text-sm text-slate-500">Name</dt>
                <dd className="mt-1 font-medium text-slate-800">{user?.name}</dd>
              </div>
              <div>
                <dt className="text-sm text-slate-500">Email address</dt>
                <dd className="mt-1 font-medium text-slate-800">{user?.email}</dd>
              </div>
            </dl>
          </section>
        </div>
      </main>
    </div>
  );
}
