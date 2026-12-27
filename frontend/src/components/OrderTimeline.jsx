import { CheckCircle2, Circle, XCircle } from 'lucide-react';

const STAGE_LABELS = {
  PLACED: 'Order Placed',
  ACCEPTED: 'Accepted',
  PREPARING: 'Preparing',
  OUT_FOR_DELIVERY: 'Out for Delivery',
  DELIVERED: 'Delivered',
  CANCELLED: 'Cancelled',
};

function fmtTime(iso) {
  if (!iso) return '';
  try {
    return new Date(iso).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' });
  } catch {
    return '';
  }
}

export function OrderTimeline({ order, onCancel, cancelling = false, compact = false }) {
  if (!order) return null;

  const isCancelled = order.status === 'CANCELLED';

  return (
    <div className={`rounded-xl border border-stone-200 bg-white ${compact ? 'p-3' : 'p-4'}`}>
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <span className="font-mono text-xs font-semibold text-stone-500">{order.order_id}</span>
          <h4 className="font-semibold text-sm text-stone-900">
            Status:{' '}
            <span className={isCancelled ? 'text-red-600' : 'text-orange-600'}>
              {STAGE_LABELS[order.status] || order.status}
            </span>
          </h4>
        </div>
        <div className="text-right">
          <p className="font-bold text-sm text-stone-900">₹{order.total}</p>
          {order.eta_minutes && !isCancelled && order.status !== 'DELIVERED' && (
            <p className="text-[11px] text-stone-500">ETA ~{order.eta_minutes} min (est.)</p>
          )}
        </div>
      </div>

      {order.items && order.items.length > 0 && (
        <p className="mt-2 text-xs text-stone-600">
          {order.items.map((i) => `${i.quantity}× ${i.dish_name}`).join(', ')}
        </p>
      )}

      {order.timeline && order.timeline.length > 0 && (
        <ol className="mt-3 space-y-2">
          {order.timeline.map((step) => {
            const cancelledStep = step.stage === 'CANCELLED';
            return (
              <li key={step.stage} className="flex items-center justify-between gap-2 text-xs">
                <div className="flex items-center gap-2">
                  {cancelledStep ? (
                    <XCircle className="h-4 w-4 text-red-600 shrink-0" />
                  ) : step.completed ? (
                    <CheckCircle2 className="h-4 w-4 text-emerald-600 shrink-0" />
                  ) : (
                    <Circle className="h-4 w-4 text-stone-300 shrink-0" />
                  )}
                  <span
                    className={
                      step.is_current
                        ? cancelledStep
                          ? 'font-semibold text-red-700'
                          : 'font-semibold text-orange-700'
                        : step.completed
                        ? 'text-stone-800'
                        : 'text-stone-400'
                    }
                  >
                    {STAGE_LABELS[step.stage] || step.stage}
                  </span>
                </div>
                <span className="text-[11px] text-stone-400">{fmtTime(step.timestamp)}</span>
              </li>
            );
          })}
        </ol>
      )}

      {order.can_cancel && onCancel && (
        <div className="mt-3 border-t border-stone-100 pt-2.5 flex items-center justify-between gap-2">
          <span className="text-[11px] text-stone-500">Cancellable before preparation starts</span>
          <button
            type="button"
            disabled={cancelling}
            onClick={() => onCancel(order.order_id)}
            className="rounded-lg border border-red-200 bg-red-50 px-2.5 py-1 text-xs font-medium text-red-700 hover:bg-red-100 disabled:opacity-50"
          >
            {cancelling ? 'Cancelling…' : 'Cancel Order'}
          </button>
        </div>
      )}
    </div>
  );
}
