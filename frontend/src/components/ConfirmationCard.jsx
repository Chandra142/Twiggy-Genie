import { AlertTriangle, Clock, ShieldCheck } from 'lucide-react';

export function ConfirmationCard({
  confirmation,
  onConfirmStandard,
  onConfirmHighValue,
  busy = false,
  isResolved = false,
}) {
  if (!confirmation) return null;

  const isHv = Boolean(confirmation.requires_high_value_approval);
  const awaitingSecond = Boolean(confirmation.awaiting_second_confirmation);

  return (
    <div
      className={`mt-3 rounded-xl border p-4 ${
        isHv
          ? 'border-amber-300 bg-amber-50/70'
          : 'border-orange-200 bg-orange-50/60'
      }`}
    >
      <div className="flex items-start justify-between gap-2">
        <div className="flex items-center gap-2">
          {isHv ? (
            <AlertTriangle className="h-4 w-4 text-amber-700 shrink-0" />
          ) : (
            <ShieldCheck className="h-4 w-4 text-orange-600 shrink-0" />
          )}
          <h4 className="font-semibold text-sm text-stone-900">
            {awaitingSecond
              ? 'Second confirmation required (> ₹2,000)'
              : 'Order Preview — Confirm to Place'}
          </h4>
        </div>
        {confirmation.eta_minutes && (
          <span className="inline-flex items-center gap-1 text-xs text-stone-600 shrink-0">
            <Clock className="h-3.5 w-3.5" />~{confirmation.eta_minutes} min
          </span>
        )}
      </div>

      {confirmation.items && confirmation.items.length > 0 && (
        <ul className="mt-2.5 divide-y divide-stone-200/70 text-xs">
          {confirmation.items.map((item) => (
            <li key={item.dish_id} className="flex items-center justify-between py-1.5 gap-2">
              <span className="text-stone-800">
                <span className="font-semibold">{item.quantity}×</span> {item.dish_name}{' '}
                <span className="text-stone-500">({item.restaurant_name})</span>
              </span>
              <span className="font-medium text-stone-900 shrink-0">₹{item.line_total}</span>
            </li>
          ))}
        </ul>
      )}

      <div className="mt-2.5 border-t border-stone-200 pt-2 text-xs space-y-1">
        <div className="flex justify-between text-stone-600">
          <span>Subtotal</span>
          <span>₹{confirmation.subtotal}</span>
        </div>
        <div className="flex justify-between text-stone-600">
          <span>Delivery fee</span>
          <span>{confirmation.delivery_fee === 0 ? 'FREE' : `₹${confirmation.delivery_fee}`}</span>
        </div>
        <div className="flex justify-between text-stone-600">
          <span>GST (5%)</span>
          <span>₹{confirmation.tax}</span>
        </div>
        <div className="flex justify-between font-bold text-sm text-stone-900 pt-1">
          <span>Authoritative Total</span>
          <span>₹{confirmation.total}</span>
        </div>
      </div>

      {confirmation.budget_exceeded && (
        <p className="mt-2 rounded-lg bg-amber-100 border border-amber-300 px-2.5 py-1.5 text-[11px] text-amber-900">
          {confirmation.budget_warning ||
            `Exceeds your default budget (₹${confirmation.default_budget}). Confirming below overrides it for this order.`}
        </p>
      )}

      {isHv && !awaitingSecond && (
        <p className="mt-2 rounded-lg bg-amber-100 border border-amber-300 px-2.5 py-1.5 text-[11px] text-amber-900">
          Orders above ₹{confirmation.high_value_threshold || 2000} require an additional explicit approval step after this preview.
        </p>
      )}

      {confirmation.confirmation_id && (
        <p className="mt-2 text-[10px] font-mono text-stone-500 truncate">
          Ref: {confirmation.confirmation_id}
        </p>
      )}

      {!isResolved && (onConfirmStandard || onConfirmHighValue) && (
        <div className="mt-3 flex flex-wrap gap-2">
          {awaitingSecond && onConfirmHighValue ? (
            <button
              type="button"
              disabled={busy}
              onClick={() => onConfirmHighValue(confirmation)}
              className="rounded-lg bg-amber-700 px-3 py-1.5 text-xs font-semibold text-white hover:bg-amber-800 disabled:opacity-50"
            >
              {busy ? 'Approving…' : `Yes, approve ₹${confirmation.total} & Place Order`}
            </button>
          ) : onConfirmStandard ? (
            <button
              type="button"
              disabled={busy}
              onClick={() => onConfirmStandard(confirmation)}
              className="rounded-lg bg-orange-600 px-3 py-1.5 text-xs font-semibold text-white hover:bg-orange-700 disabled:opacity-50"
            >
              {busy ? 'Processing…' : isHv ? 'Continue to High-Value Approval' : 'Confirm & Place Order'}
            </button>
          ) : null}
        </div>
      )}
    </div>
  );
}
