import { AlertTriangle, Minus, Plus, ShoppingBag, Trash2 } from 'lucide-react';
import { DietBadge } from './Badges';

export function CartPanel({
  cart,
  busy = false,
  error = '',
  onUpdateQty,
  onRemove,
  onClear,
  onPreviewOrder,
}) {
  const items = cart?.items || [];

  return (
    <div className="flex h-full flex-col bg-white">
      <div className="flex items-center justify-between border-b border-stone-200 px-4 py-3">
        <div className="flex items-center gap-2">
          <ShoppingBag className="h-4 w-4 text-orange-600" />
          <h3 className="font-semibold text-sm text-stone-900">Your Cart</h3>
          {cart?.item_count > 0 && (
            <span className="rounded-full bg-orange-100 px-2 py-0.5 text-[11px] font-semibold text-orange-700">
              {cart.item_count}
            </span>
          )}
        </div>
        {items.length > 0 && (
          <button
            type="button"
            disabled={busy}
            onClick={onClear}
            className="text-xs text-stone-500 hover:text-red-600 disabled:opacity-50"
          >
            Clear
          </button>
        )}
      </div>

      <div className="flex-1 overflow-y-auto scrollbar-thin p-4">
        {error && (
          <div className="mb-3 rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-xs text-red-700">
            {error}
          </div>
        )}

        {items.length === 0 ? (
          <div className="flex flex-col items-center justify-center py-12 text-center">
            <div className="flex h-12 w-12 items-center justify-center rounded-full bg-stone-100 text-stone-400">
              <ShoppingBag className="h-5 w-5" />
            </div>
            <p className="mt-3 text-sm font-medium text-stone-700">Cart is empty</p>
            <p className="mt-1 text-xs text-stone-500 max-w-[200px]">
              Ask Genie for food ideas or click Add on any dish card.
            </p>
          </div>
        ) : (
          <div className="space-y-3">
            {items.map((item) => (
              <div
                key={item.dish_id}
                className={`rounded-xl border p-3 ${
                  item.eligible === false
                    ? 'border-red-300 bg-red-50/40'
                    : 'border-stone-200 bg-stone-50/50'
                }`}
              >
                <div className="flex items-start justify-between gap-2">
                  <div className="min-w-0">
                    <div className="flex items-center gap-1.5 flex-wrap">
                      <p className="font-medium text-xs text-stone-900 truncate">{item.dish_name}</p>
                      <DietBadge vegType={item.veg_type} jainFriendly={item.jain_friendly} />
                    </div>
                    <p className="text-[11px] text-stone-500 truncate mt-0.5">{item.restaurant_name}</p>
                  </div>
                  <button
                    type="button"
                    disabled={busy}
                    onClick={() => onRemove(item.dish_id)}
                    className="text-stone-400 hover:text-red-600 p-0.5"
                    aria-label={`Remove ${item.dish_name}`}
                  >
                    <Trash2 className="h-3.5 w-3.5" />
                  </button>
                </div>

                {item.restriction_reasons?.length > 0 && (
                  <p className="mt-1.5 text-[11px] text-red-700">{item.restriction_reasons[0]}</p>
                )}

                <div className="mt-2.5 flex items-center justify-between">
                  <div className="inline-flex items-center rounded-lg border border-stone-200 bg-white">
                    <button
                      type="button"
                      disabled={busy}
                      onClick={() => onUpdateQty(item.dish_id, item.quantity - 1)}
                      className="p-1.5 text-stone-600 hover:text-orange-600 disabled:opacity-40"
                      aria-label="Decrease quantity"
                    >
                      <Minus className="h-3 w-3" />
                    </button>
                    <span className="min-w-[24px] text-center text-xs font-semibold text-stone-900">
                      {item.quantity}
                    </span>
                    <button
                      type="button"
                      disabled={busy}
                      onClick={() => onUpdateQty(item.dish_id, item.quantity + 1)}
                      className="p-1.5 text-stone-600 hover:text-orange-600 disabled:opacity-40"
                      aria-label="Increase quantity"
                    >
                      <Plus className="h-3 w-3" />
                    </button>
                  </div>
                  <span className="text-xs font-semibold text-stone-900">₹{item.line_total}</span>
                </div>
              </div>
            ))}
          </div>
        )}
      </div>

      {items.length > 0 && (
        <div className="border-t border-stone-200 p-4 space-y-2.5 bg-stone-50/70">
          {cart?.budget_exceeded && (
            <div className="flex items-start gap-2 rounded-lg border border-amber-300 bg-amber-50 p-2 text-[11px] text-amber-900">
              <AlertTriangle className="h-3.5 w-3.5 shrink-0 mt-0.5" />
              <span>{cart.budget_warning}</span>
            </div>
          )}

          {cart?.requires_high_value_approval && (
            <div className="flex items-start gap-2 rounded-lg border border-amber-300 bg-amber-50 p-2 text-[11px] text-amber-900">
              <AlertTriangle className="h-3.5 w-3.5 shrink-0 mt-0.5" />
              <span>Above ₹{cart.high_value_threshold || 2000}: requires extra confirmation before ordering.</span>
            </div>
          )}

          <div className="space-y-1 text-xs">
            <div className="flex justify-between text-stone-600">
              <span>Subtotal</span>
              <span>₹{cart.subtotal}</span>
            </div>
            <div className="flex justify-between text-stone-600">
              <span>
                Delivery{' '}
                {cart.delivery_fee === 0 && (
                  <span className="text-emerald-600">(Free ≥₹{cart.free_delivery_threshold || 299})</span>
                )}
              </span>
              <span>{cart.delivery_fee === 0 ? '₹0' : `₹${cart.delivery_fee}`}</span>
            </div>
            <div className="flex justify-between text-stone-600">
              <span>GST ({cart.gst_rate_percent || 5}%)</span>
              <span>₹{cart.tax}</span>
            </div>
            <div className="flex justify-between border-t border-stone-200 pt-1.5 text-sm font-bold text-stone-900">
              <span>Total</span>
              <span>₹{cart.total}</span>
            </div>
            {cart.eta_minutes && (
              <p className="text-[11px] text-stone-500">Estimated arrival: ~{cart.eta_minutes} min</p>
            )}
          </div>

          <button
            type="button"
            disabled={busy || (cart.safety_issues && cart.safety_issues.length > 0)}
            onClick={onPreviewOrder}
            className="w-full rounded-xl bg-orange-600 py-2.5 text-xs font-semibold text-white hover:bg-orange-700 disabled:opacity-50 disabled:cursor-not-allowed transition-colors"
          >
            {busy ? 'Please wait…' : 'Preview Order & Confirm'}
          </button>

          <p className="text-[10px] text-stone-400 leading-tight">
            *Allergen info is from the dataset and cannot guarantee zero cross-contamination.
          </p>
        </div>
      )}
    </div>
  );
}
