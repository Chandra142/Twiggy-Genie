import { useCallback, useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { Package, RefreshCw } from 'lucide-react';
import { Navbar } from '../components/Navbar';
import { OrderTimeline } from '../components/OrderTimeline';
import { api } from '../services/api';

export function OrdersPage() {
  const [orders, setOrders] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [cancellingId, setCancellingId] = useState('');

  const loadOrders = useCallback(async () => {
    setError('');
    try {
      const res = await api.listOrders();
      setOrders(res.orders || []);
    } catch (err) {
      setError(err.message || 'Could not load orders.');
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadOrders();
  }, [loadOrders]);

  // Subscribe to SSE updates for active orders (G3: live order tracking).
  useEffect(() => {
    const activeOrders = orders.filter(
      (o) => !['DELIVERED', 'CANCELLED'].includes(o.status)
    );
    if (activeOrders.length === 0) return undefined;

    const controllers = activeOrders.map((order) => {
      const controller = new AbortController();
      api
        .streamOrderStatus(
          order.order_id,
          (event, data) => {
            if (event === 'order_status' && data?.order_id) {
              setOrders((prev) =>
                prev.map((item) => (item.order_id === data.order_id ? data : item))
              );
            }
          },
          controller.signal
        )
        .catch(() => {
          // Stream closed or aborted on unmount.
        });
      return controller;
    });

    return () => controllers.forEach((c) => c.abort());
  }, [orders.map((o) => `${o.order_id}:${o.status}`).join(',')]);

  const handleCancel = async (orderId) => {
    setCancellingId(orderId);
    setError('');
    try {
      const updated = await api.cancelOrder(orderId);
      setOrders((prev) => prev.map((o) => (o.order_id === orderId ? updated : o)));
    } catch (err) {
      setError(err.message || 'Could not cancel order.');
    } finally {
      setCancellingId('');
    }
  };

  return (
    <div className="min-h-screen bg-stone-50 flex flex-col">
      <Navbar />
      <main className="mx-auto w-full max-w-3xl px-4 py-8">
        <div className="flex items-center justify-between gap-2">
          <div>
            <h1 className="text-xl font-bold text-stone-900">Your Orders</h1>
            <p className="text-xs text-stone-500 mt-0.5">
              Live status updates stream automatically via SSE and persist across server restarts.
            </p>
          </div>
          <button
            type="button"
            onClick={loadOrders}
            className="inline-flex items-center gap-1.5 rounded-lg border border-stone-200 bg-white px-3 py-1.5 text-xs font-medium text-stone-700 hover:bg-stone-100"
          >
            <RefreshCw className="h-3.5 w-3.5" />
            Refresh
          </button>
        </div>

        {error && (
          <div className="mt-4 rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-xs text-red-700">
            {error}
          </div>
        )}

        {loading ? (
          <p className="mt-8 text-sm text-stone-500">Loading orders…</p>
        ) : orders.length === 0 ? (
          <div className="mt-8 rounded-2xl border border-stone-200 bg-white p-10 text-center">
            <Package className="mx-auto h-8 w-8 text-stone-300" />
            <p className="mt-3 text-sm font-medium text-stone-700">No orders yet</p>
            <p className="mt-1 text-xs text-stone-500">Chat with Genie to discover dishes and place your first order.</p>
            <Link
              to="/chat"
              className="mt-4 inline-flex rounded-xl bg-orange-600 px-4 py-2 text-xs font-semibold text-white hover:bg-orange-700"
            >
              Open Genie Chat
            </Link>
          </div>
        ) : (
          <div className="mt-5 space-y-4">
            {orders.map((order) => (
              <OrderTimeline
                key={order.order_id}
                order={order}
                onCancel={handleCancel}
                cancelling={cancellingId === order.order_id}
              />
            ))}
          </div>
        )}
      </main>
    </div>
  );
}
