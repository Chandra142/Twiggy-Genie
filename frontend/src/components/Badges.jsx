import { Flame } from 'lucide-react';

export function DietBadge({ vegType, jainFriendly }) {
  if (jainFriendly) {
    return (
      <span className="inline-flex items-center gap-1 rounded-full bg-emerald-50 border border-emerald-200 px-2 py-0.5 text-[11px] font-medium text-emerald-700">
        <span className="inline-block h-2 w-2 rounded-full bg-emerald-600" />
        Jain
      </span>
    );
  }
  const type = (vegType || 'veg').toLowerCase();
  if (type === 'veg') {
    return (
      <span className="inline-flex items-center gap-1 rounded-full bg-green-50 border border-green-200 px-2 py-0.5 text-[11px] font-medium text-green-700">
        <span className="inline-flex h-3 w-3 items-center justify-center rounded-[2px] border border-green-600">
          <span className="h-1.5 w-1.5 rounded-full bg-green-600" />
        </span>
        Veg
      </span>
    );
  }
  if (type === 'egg') {
    return (
      <span className="inline-flex items-center gap-1 rounded-full bg-amber-50 border border-amber-200 px-2 py-0.5 text-[11px] font-medium text-amber-800">
        <span className="inline-flex h-3 w-3 items-center justify-center rounded-[2px] border border-amber-600">
          <span className="h-1.5 w-1.5 rounded-full bg-amber-600" />
        </span>
        Egg
      </span>
    );
  }
  return (
    <span className="inline-flex items-center gap-1 rounded-full bg-red-50 border border-red-200 px-2 py-0.5 text-[11px] font-medium text-red-700">
      <span className="inline-flex h-3 w-3 items-center justify-center rounded-[2px] border border-red-600">
        <span className="h-1.5 w-1.5 rounded-full bg-red-600" />
      </span>
      Non-Veg
    </span>
  );
}

export function SpiceMeter({ level = 0 }) {
  const n = Math.max(0, Math.min(5, Number(level) || 0));
  if (n === 0) {
    return <span className="text-[11px] text-stone-500">No spice (0/5)</span>;
  }
  return (
    <span className="inline-flex items-center gap-0.5 text-[11px] text-stone-600" title={`Spice level ${n}/5`}>
      <Flame className={`h-3 w-3 ${n >= 3 ? 'text-orange-600 fill-orange-500' : 'text-amber-500'}`} />
      <span>{n}/5</span>
    </span>
  );
}

export function AllergenList({ allergens }) {
  if (allergens === null || allergens === undefined) {
    return (
      <span className="inline-block rounded bg-amber-50 border border-amber-200 px-1.5 py-0.5 text-[11px] text-amber-800">
        Allergens: unknown
      </span>
    );
  }
  if (allergens.length === 0) {
    return <span className="text-[11px] text-stone-500">No listed allergens*</span>;
  }
  return (
    <div className="flex flex-wrap gap-1">
      {allergens.map((a) => (
        <span
          key={a}
          className="rounded bg-stone-100 border border-stone-200 px-1.5 py-0.5 text-[10px] font-medium text-stone-600"
        >
          {a.replace('_', ' ')}
        </span>
      ))}
    </div>
  );
}
