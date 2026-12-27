import { useState } from 'react';
import { CheckCircle2, ChevronDown, ChevronRight, Loader2, Wrench, XCircle } from 'lucide-react';

export function ToolTrace({ trace }) {
  const [open, setOpen] = useState(false);
  if (!trace || trace.length === 0) return null;

  const hasError = trace.some((t) => t.status === 'error');
  const running = trace.some((t) => t.status === 'running');

  return (
    <div className="mb-2 rounded-lg border border-stone-200 bg-stone-50 text-xs">
      <button
        type="button"
        onClick={() => setOpen((v) => !v)}
        className="flex w-full items-center justify-between gap-2 px-3 py-2 text-left font-medium text-stone-700 hover:bg-stone-100 rounded-lg"
      >
        <span className="inline-flex items-center gap-1.5">
          {open ? <ChevronDown className="h-3.5 w-3.5" /> : <ChevronRight className="h-3.5 w-3.5" />}
          <Wrench className="h-3.5 w-3.5 text-orange-600" />
          MCP tool activity ({trace.length})
          {running && <Loader2 className="h-3 w-3 animate-spin text-orange-600" />}
          {!running && hasError && <span className="text-red-600 font-normal">· blocked/error</span>}
        </span>
        <span className="text-[11px] text-stone-500">{open ? 'Hide' : 'Details'}</span>
      </button>

      {open && (
        <div className="divide-y divide-stone-200 border-t border-stone-200 px-3 py-1">
          {trace.map((step, idx) => (
            <div key={`${step.name}-${idx}`} className="py-2">
              <div className="flex items-center justify-between gap-2">
                <span className="inline-flex items-center gap-1.5 font-mono text-[11px] font-semibold text-stone-800">
                  {step.status === 'running' ? (
                    <Loader2 className="h-3.5 w-3.5 animate-spin text-orange-500" />
                  ) : step.status === 'error' ? (
                    <XCircle className="h-3.5 w-3.5 text-red-500" />
                  ) : (
                    <CheckCircle2 className="h-3.5 w-3.5 text-emerald-600" />
                  )}
                  {step.name}
                </span>
                {step.duration_ms !== undefined && (
                  <span className="text-[10px] text-stone-500">{step.duration_ms} ms</span>
                )}
              </div>
              {step.arguments && Object.keys(step.arguments).length > 0 && (
                <pre className="mt-1 overflow-x-auto rounded bg-white border border-stone-200 p-1.5 text-[10px] text-stone-600">
                  {JSON.stringify(step.arguments)}
                </pre>
              )}
              {step.summary && (
                <p className={`mt-1 text-[11px] ${step.status === 'error' ? 'text-red-700' : 'text-stone-600'}`}>
                  {step.summary}
                </p>
              )}
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
