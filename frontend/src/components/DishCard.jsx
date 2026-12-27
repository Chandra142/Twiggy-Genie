import { useState } from 'react';
import { Clock, Plus, Star, UtensilsCrossed } from 'lucide-react';
import { AllergenList, DietBadge, SpiceMeter } from './Badges';

export function DishCard({ dish, onAddToCart, disabled = false }) {
  const [adding, setAdding] = useState(false);
  const [justAdded, setJustAdded] = useState(false);

  const handleAdd = async () => {
    if (!onAddToCart || adding) return;
    setAdding(true);
    try {
      await onAddToCart(dish.id);
      setJustAdded(true);
      setTimeout(() => setJustAdded(false), 1200);
    } finally {
      setAdding(false);
    }
  };

  return (
    <div className="rounded-xl border border-stone-200 bg-white p-3.5 shadow-sm hover:border-orange-300 transition-colors">
      <div className="flex items-start justify-between gap-3">
        <div className="flex items-start gap-2.5 min-w-0">
          {/* Tasteful neutral placeholder instead of fabricated food imagery */}
          <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-lg bg-orange-50 text-orange-600 border border-orange-100">
            <UtensilsCrossed className="h-4 w-4" />
          </div>
          <div className="min-w-0">
            <div className="flex flex-wrap items-center gap-1.5">
              <h4 className="font-semibold text-sm text-stone-900 truncate">{dish.name}</h4>
              <DietBadge vegType={dish.veg_type} jainFriendly={dish.jain_friendly} />
            </div>
            <p className="text-xs text-stone-500 truncate mt-0.5">
              {dish.restaurant_name}
              {dish.restaurant_cuisine ? ` · ${dish.restaurant_cuisine}` : ''}
            </p>
          </div>
        </div>
        <span className="text-sm font-bold text-stone-900 shrink-0">₹{dish.price}</span>
      </div>

      <div className="mt-2.5 flex flex-wrap items-center gap-3 text-xs text-stone-600">
        {dish.rating !== undefined && (
          <span className="inline-flex items-center gap-1 font-medium">
            <Star className="h-3.5 w-3.5 text-amber-500 fill-amber-400" />
            {Number(dish.rating).toFixed(1)}
          </span>
        )}
        {dish.eta_minutes !== undefined && (
          <span className="inline-flex items-center gap-1" title="Estimated prep + travel time">
            <Clock className="h-3.5 w-3.5 text-stone-400" />
            ~{dish.eta_minutes} min
          </span>
        )}
        <SpiceMeter level={dish.spice_level} />
      </div>

      <div className="mt-2.5 flex items-center justify-between gap-2 border-t border-stone-100 pt-2.5">
        <div className="min-w-0">
          <AllergenList allergens={dish.allergens} />
        </div>
        {onAddToCart && (
          <button
            type="button"
            disabled={disabled || adding || dish.eligible === false}
            onClick={handleAdd}
            className="inline-flex shrink-0 items-center gap-1 rounded-lg bg-orange-600 px-2.5 py-1.5 text-xs font-medium text-white hover:bg-orange-700 disabled:opacity-50 disabled:cursor-not-allowed transition-colors"
          >
            <Plus className="h-3.5 w-3.5" />
            {justAdded ? 'Added' : adding ? 'Adding…' : 'Add'}
          </button>
        )}
      </div>
    </div>
  );
}
