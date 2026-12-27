import { Link } from 'react-router-dom';
import { ArrowRight, CheckCircle2, Lock, MessageSquare, ShieldAlert, UtensilsCrossed } from 'lucide-react';
import { Navbar } from '../components/Navbar';
import { useAuth } from '../context/AuthContext';

export function LandingPage() {
  const { isAuthenticated } = useAuth();

  return (
    <div className="min-h-screen bg-stone-50 flex flex-col">
      <Navbar />

      <main className="flex-1">
        <section className="border-b border-stone-200 bg-white">
          <div className="mx-auto max-w-6xl px-4 py-14 sm:py-20 grid gap-10 lg:grid-cols-2 lg:items-center">
            <div>
              <span className="inline-flex items-center gap-1.5 rounded-full border border-orange-200 bg-orange-50 px-3 py-1 text-xs font-medium text-orange-700">
                India AI Open · Round 2 Build
              </span>
              <h1 className="mt-4 text-3xl sm:text-5xl font-bold tracking-tight text-stone-900 leading-tight">
                Order food naturally.{' '}
                <span className="text-orange-600">Stay safe by design.</span>
              </h1>
              <p className="mt-4 text-base text-stone-600 leading-relaxed max-w-xl">
                Twiggy Genie combines a FastAPI commerce backend, an authenticated Model Context Protocol
                (MCP) server, and a tool-calling AI assistant. Describe what you want to eat—diet,
                allergens, budget, and confirmations are enforced in backend code.
              </p>

              <div className="mt-6 flex flex-wrap gap-3">
                <Link
                  to={isAuthenticated ? '/chat' : '/auth?mode=register'}
                  className="inline-flex items-center gap-2 rounded-xl bg-orange-600 px-5 py-3 text-sm font-semibold text-white hover:bg-orange-700 transition-colors"
                >
                  {isAuthenticated ? 'Open Genie Chat' : 'Start Ordering'}
                  <ArrowRight className="h-4 w-4" />
                </Link>
                <Link
                  to="/auth"
                  className="inline-flex items-center gap-2 rounded-xl border border-stone-300 bg-white px-5 py-3 text-sm font-semibold text-stone-800 hover:bg-stone-50 transition-colors"
                >
                  Demo Login
                </Link>
              </div>
            </div>

            <div className="rounded-2xl border border-stone-200 bg-stone-50 p-5 shadow-sm">
              <div className="rounded-xl bg-white border border-stone-200 p-4 space-y-3">
                <div className="flex justify-end">
                  <div className="rounded-2xl rounded-tr-sm bg-orange-600 px-3.5 py-2 text-xs text-white max-w-[85%]">
                    Order something spicy under ₹300 that arrives in 30 minutes, no peanuts, I&apos;m vegetarian.
                  </div>
                </div>
                <div className="rounded-lg border border-stone-200 bg-stone-50 px-3 py-2 text-[11px] font-mono text-stone-600">
                  MCP tool: <span className="font-semibold text-stone-900">search_restaurants</span> → filtered veg, no peanut, spice ≥ 3, ETA ≤ 30 min
                </div>
                <div className="rounded-2xl rounded-tl-sm border border-stone-200 bg-white px-3.5 py-2.5 text-xs text-stone-700">
                  I found matching vegetarian dishes without listed peanuts and left headroom for delivery &amp; GST so the final total stays under ₹300. Ready to preview before placing?
                </div>
              </div>
              <div className="mt-4 grid grid-cols-3 gap-3 text-center">
                <div className="rounded-xl border border-stone-200 bg-white py-3">
                  <p className="text-lg font-bold text-stone-900">120</p>
                  <p className="text-[11px] text-stone-500">Restaurants</p>
                </div>
                <div className="rounded-xl border border-stone-200 bg-white py-3">
                  <p className="text-lg font-bold text-stone-900">3,000</p>
                  <p className="text-[11px] text-stone-500">Dishes</p>
                </div>
                <div className="rounded-xl border border-stone-200 bg-white py-3">
                  <p className="text-lg font-bold text-stone-900">6</p>
                  <p className="text-[11px] text-stone-500">Cities</p>
                </div>
              </div>
            </div>
          </div>
        </section>

        <section className="mx-auto max-w-6xl px-4 py-12">
          <h2 className="text-xl font-bold text-stone-900">How Twiggy Genie stays trustworthy</h2>
          <div className="mt-6 grid gap-4 md:grid-cols-3">
            <div className="rounded-xl border border-stone-200 bg-white p-5">
              <ShieldAlert className="h-5 w-5 text-orange-600" />
              <h3 className="mt-3 font-semibold text-sm text-stone-900">Code-level guardrails</h3>
              <p className="mt-1.5 text-xs text-stone-600 leading-relaxed">
                Allergen aliases, veg/jain/eggetarian diets, budgets, and closed-restaurant checks
                run centrally inside backend services—even prompt injections in descriptions cannot bypass them.
              </p>
            </div>
            <div className="rounded-xl border border-stone-200 bg-white p-5">
              <Lock className="h-5 w-5 text-orange-600" />
              <h3 className="mt-3 font-semibold text-sm text-stone-900">Single-use confirmations</h3>
              <p className="mt-1.5 text-xs text-stone-600 leading-relaxed">
                Every order requires a server-issued, expiring confirmation ID bound to your exact cart hash.
                Orders above ₹2,000 require a separate second approval step.
              </p>
            </div>
            <div className="rounded-xl border border-stone-200 bg-white p-5">
              <MessageSquare className="h-5 w-5 text-orange-600" />
              <h3 className="mt-3 font-semibold text-sm text-stone-900">Real Streamable HTTP MCP</h3>
              <p className="mt-1.5 text-xs text-stone-600 leading-relaxed">
                Both Genie and external MCP-compatible assistants connect to the authenticated{' '}
                <code className="rounded bg-stone-100 px-1 py-0.5 text-[11px]">/mcp</code> endpoint using the same 8 required tools.
              </p>
            </div>
          </div>

          <div className="mt-8 rounded-xl border border-stone-200 bg-white p-5 flex flex-wrap items-center justify-between gap-4">
            <div className="flex items-start gap-3">
              <UtensilsCrossed className="h-5 w-5 text-orange-600 shrink-0 mt-0.5" />
              <div>
                <h3 className="font-semibold text-sm text-stone-900">Supported diets &amp; order tracking</h3>
                <div className="mt-1.5 flex flex-wrap gap-3 text-xs text-stone-600">
                  <span className="inline-flex items-center gap-1"><CheckCircle2 className="h-3.5 w-3.5 text-emerald-600" /> Veg, Jain, Eggetarian, Non-Veg</span>
                  <span className="inline-flex items-center gap-1"><CheckCircle2 className="h-3.5 w-3.5 text-emerald-600" /> 7 normalized allergens + aliases</span>
                  <span className="inline-flex items-center gap-1"><CheckCircle2 className="h-3.5 w-3.5 text-emerald-600" /> Live SSE order progress</span>
                </div>
              </div>
            </div>
            <p className="text-[11px] text-stone-500">Built by Ram Chandra Gupta · B.Tech CSE, LPU (2027)</p>
          </div>
        </section>
      </main>
    </div>
  );
}
