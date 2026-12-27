import { useCallback, useEffect, useRef, useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import {
  LogOut,
  Menu,
  MessageSquarePlus,
  Package,
  Send,
  ShoppingBag,
  Sparkles,
  Trash2,
  User,
  Utensils,
  X,
} from 'lucide-react';
import { CartPanel } from '../components/CartPanel';
import { ConfirmationCard } from '../components/ConfirmationCard';
import { DishCard } from '../components/DishCard';
import { OrderTimeline } from '../components/OrderTimeline';
import { SimpleMarkdown } from '../components/SimpleMarkdown';
import { ToolTrace } from '../components/ToolTrace';
import { useAuth } from '../context/AuthContext';
import { api } from '../services/api';

const SUGGESTED_PROMPTS = [
  'Find spicy veg food under ₹300',
  'Show Jain-friendly dishes near me',
  'Order something without peanuts',
  'Find a meal arriving within 30 minutes',
  'Show my previous orders',
];

export function ChatPage() {
  const { user, logout } = useAuth();
  const navigate = useNavigate();

  const [conversations, setConversations] = useState([]);
  const [activeConvId, setActiveConvId] = useState(null);
  const [messages, setMessages] = useState([]);
  const [input, setInput] = useState('');
  const [streaming, setStreaming] = useState(false);

  const [cart, setCart] = useState(null);
  const [cartBusy, setCartBusy] = useState(false);
  const [cartError, setCartError] = useState('');

  const [reorderItems, setReorderItems] = useState([]);
  const [leftOpen, setLeftOpen] = useState(false);
  const [rightOpen, setRightOpen] = useState(false);

  const scrollRef = useRef(null);
  const abortRef = useRef(null);

  const scrollToBottom = useCallback(() => {
    requestAnimationFrame(() => {
      if (scrollRef.current) {
        scrollRef.current.scrollTop = scrollRef.current.scrollHeight;
      }
    });
  }, []);

  const loadSidebarData = useCallback(async () => {
    try {
      const [convRes, cartRes, sugRes] = await Promise.all([
        api.listConversations(),
        api.getCart(),
        api.reorderSuggestions().catch(() => ({ suggestions: [] })),
      ]);
      setConversations(convRes.conversations || []);
      setCart(cartRes);
      setReorderItems(sugRes.suggestions || []);
    } catch {
      // Errors handled gracefully inline.
    }
  }, []);

  useEffect(() => {
    loadSidebarData();
  }, [loadSidebarData]);

  useEffect(() => {
    scrollToBottom();
  }, [messages, scrollToBottom]);

  const selectConversation = async (id) => {
    setLeftOpen(false);
    try {
      const conv = await api.getConversation(id);
      setActiveConvId(conv.id);
      setMessages(conv.messages || []);
    } catch {
      setActiveConvId(null);
      setMessages([]);
    }
  };

  const startNewChat = () => {
    if (abortRef.current) {
      abortRef.current.abort();
    }
    setActiveConvId(null);
    setMessages([]);
    setLeftOpen(false);
  };

  const handleDeleteConv = async (e, id) => {
    e.stopPropagation();
    try {
      await api.deleteConversation(id);
      setConversations((prev) => prev.filter((c) => c.id !== id));
      if (activeConvId === id) {
        startNewChat();
      }
    } catch {
      // ignore
    }
  };

  const refreshCart = async () => {
    try {
      const data = await api.getCart();
      setCart(data);
    } catch {
      // ignore
    }
  };

  const sendMessage = async (textOverride) => {
    const text = (textOverride !== undefined ? textOverride : input).trim();
    if (!text || streaming) return;

    setInput('');
    setStreaming(true);

    const tempAssistantId = `asst-${Date.now()}`;
    setMessages((prev) => [
      ...prev,
      { id: `usr-${Date.now()}`, role: 'user', content: text },
      {
        id: tempAssistantId,
        role: 'assistant',
        content: '',
        tool_calls_trace: [],
        recommended_dishes: [],
        confirmation_card: null,
        order_card: null,
      },
    ]);

    const controller = new AbortController();
    abortRef.current = controller;

    const patchAssistant = (updater) => {
      setMessages((prev) =>
        prev.map((m) => (m.id === tempAssistantId ? updater(m) : m))
      );
    };

    try {
      await api.streamChat(
        { conversationId: activeConvId, message: text },
        (event, data) => {
          if (event === 'conversation') {
            setActiveConvId(data.conversation_id);
            setConversations((prev) => {
              const exists = prev.find((c) => c.id === data.conversation_id);
              if (exists) {
                return prev.map((c) =>
                  c.id === data.conversation_id ? { ...c, title: data.title } : c
                );
              }
              return [{ id: data.conversation_id, title: data.title }, ...prev];
            });
          } else if (event === 'tool_call') {
            patchAssistant((m) => ({
              ...m,
              tool_calls_trace: [...(m.tool_calls_trace || []), data],
            }));
          } else if (event === 'tool_result') {
            patchAssistant((m) => {
              const trace = [...(m.tool_calls_trace || [])];
              const idx = trace.findIndex(
                (t) => t.name === data.name && t.status === 'running'
              );
              if (idx >= 0) {
                trace[idx] = data;
              } else {
                trace.push(data);
              }
              return { ...m, tool_calls_trace: trace };
            });
          } else if (event === 'token') {
            patchAssistant((m) => ({ ...m, content: (m.content || '') + (data.text || '') }));
          } else if (event === 'dishes') {
            patchAssistant((m) => ({ ...m, recommended_dishes: data.dishes || [] }));
          } else if (event === 'cart') {
            setCart(data);
          } else if (event === 'confirmation') {
            patchAssistant((m) => ({ ...m, confirmation_card: data }));
          } else if (event === 'order') {
            patchAssistant((m) => ({ ...m, order_card: data }));
          } else if (event === 'error') {
            patchAssistant((m) => ({
              ...m,
              content: m.content || data.message || 'Something went wrong.',
            }));
          }
        },
        controller.signal
      );
      await refreshCart();
    } catch (err) {
      if (err.name !== 'AbortError') {
        patchAssistant((m) => ({
          ...m,
          content: err.message || 'Failed to reach Genie backend.',
        }));
      }
    } finally {
      setStreaming(false);
      abortRef.current = null;
    }
  };

  const handleAddDish = async (dishId) => {
    setCartError('');
    setCartBusy(true);
    try {
      const updated = await api.mutateCart({ dish_id: dishId, quantity: 1, action: 'add' });
      setCart(updated);
      setRightOpen(true);
    } catch (err) {
      setCartError(err.message || 'Could not add dish.');
      setRightOpen(true);
    } finally {
      setCartBusy(false);
    }
  };

  const handleUpdateQty = async (dishId, nextQty) => {
    setCartError('');
    setCartBusy(true);
    try {
      const updated =
        nextQty <= 0
          ? await api.removeCartItem(dishId)
          : await api.mutateCart({ dish_id: dishId, quantity: nextQty, action: 'set' });
      setCart(updated);
    } catch (err) {
      setCartError(err.message || 'Could not update quantity.');
    } finally {
      setCartBusy(false);
    }
  };

  const handleRemoveItem = async (dishId) => {
    setCartError('');
    setCartBusy(true);
    try {
      const updated = await api.removeCartItem(dishId);
      setCart(updated);
    } catch (err) {
      setCartError(err.message || 'Could not remove item.');
    } finally {
      setCartBusy(false);
    }
  };

  const handleClearCart = async () => {
    setCartError('');
    setCartBusy(true);
    try {
      const updated = await api.clearCart();
      setCart(updated);
    } catch (err) {
      setCartError(err.message || 'Could not clear cart.');
    } finally {
      setCartBusy(false);
    }
  };

  const handlePreviewFromCart = async () => {
    setCartError('');
    setCartBusy(true);
    try {
      const preview = await api.previewOrder();
      setRightOpen(false);
      setMessages((prev) => [
        ...prev,
        {
          id: `preview-${Date.now()}`,
          role: 'assistant',
          content: preview.requires_high_value_approval
            ? `Here is your authoritative order preview (₹${preview.total}). Because this exceeds ₹${preview.high_value_threshold || 2000}, you will complete an extra confirmation step before the order is placed.`
            : `Here is your authoritative order preview (₹${preview.total}). Please confirm to place your order.`,
          confirmation_card: preview,
        },
      ]);
    } catch (err) {
      setCartError(err.message || 'Could not preview order.');
    } finally {
      setCartBusy(false);
    }
  };

  const handleConfirmStandard = async (confirmation) => {
    setCartBusy(true);
    setCartError('');
    try {
      if (confirmation.requires_high_value_approval) {
        // Step 1 -> Step 2 explicit high-value approval card (cannot bypass in 1 click).
        setMessages((prev) => [
          ...prev,
          {
            id: `hv-prompt-${Date.now()}`,
            role: 'assistant',
            content: `Safety check: this order totals ₹${confirmation.total}, which is above ₹${confirmation.high_value_threshold || 2000}. Please provide your second explicit approval below to place it.`,
            confirmation_card: { ...confirmation, awaiting_second_confirmation: true },
          },
        ]);
      } else {
        const order = await api.placeOrder({
          confirmation_id: confirmation.confirmation_id,
          confirm_budget_override: Boolean(confirmation.requires_budget_override),
        });
        setMessages((prev) => [
          ...prev,
          {
            id: `ord-${Date.now()}`,
            role: 'assistant',
            content: `Order ${order.order_id} has been placed!`,
            order_card: order,
          },
        ]);
        await refreshCart();
      }
    } catch (err) {
      setCartError(err.message || 'Order placement failed.');
      setMessages((prev) => [
        ...prev,
        { id: `err-${Date.now()}`, role: 'assistant', content: `Could not place order: ${err.message}` },
      ]);
    } finally {
      setCartBusy(false);
    }
  };

  const handleConfirmHighValue = async (confirmation) => {
    setCartBusy(true);
    setCartError('');
    try {
      const hv = await api.confirmHighValueOrder(confirmation.confirmation_id, confirmation.total);
      const order = await api.placeOrder({
        confirmation_id: confirmation.confirmation_id,
        high_value_approval_id: hv.high_value_approval_id,
        confirm_budget_override: Boolean(confirmation.requires_budget_override),
      });
      setMessages((prev) => [
        ...prev,
        {
          id: `ord-${Date.now()}`,
          role: 'assistant',
          content: `High-value order ${order.order_id} (₹${order.total}) approved and placed!`,
          order_card: order,
        },
      ]);
      await refreshCart();
    } catch (err) {
      setCartError(err.message || 'High-value confirmation failed.');
      setMessages((prev) => [
        ...prev,
        { id: `err-${Date.now()}`, role: 'assistant', content: `Could not place high-value order: ${err.message}` },
      ]);
    } finally {
      setCartBusy(false);
    }
  };

  const handleCancelOrderInline = async (orderId) => {
    try {
      const updated = await api.cancelOrder(orderId);
      setMessages((prev) =>
        prev.map((m) => (m.order_card?.order_id === orderId ? { ...m, order_card: updated } : m))
      );
    } catch (err) {
      setMessages((prev) => [
        ...prev,
        { id: `err-${Date.now()}`, role: 'assistant', content: `Cancel failed: ${err.message}` },
      ]);
    }
  };

  const handleLogout = async () => {
    await logout();
    navigate('/auth');
  };

  const lastConfirmationMsgId = [...messages].reverse().find((m) => m.confirmation_card)?.id;

  const leftSidebarContent = (
    <div className="flex h-full flex-col bg-white">
      <div className="flex items-center justify-between border-b border-stone-200 px-4 py-3">
        <Link to="/" className="flex items-center gap-2 font-bold text-sm text-stone-900">
          <span className="flex h-7 w-7 items-center justify-center rounded-lg bg-orange-600 text-white">
            <Utensils className="h-3.5 w-3.5" />
          </span>
          Twiggy Genie
        </Link>
        <button
          type="button"
          onClick={() => setLeftOpen(false)}
          className="lg:hidden text-stone-500 hover:text-stone-800"
        >
          <X className="h-4 w-4" />
        </button>
      </div>

      <div className="p-3 border-b border-stone-200">
        <button
          type="button"
          onClick={startNewChat}
          className="flex w-full items-center justify-center gap-2 rounded-xl border border-orange-200 bg-orange-50 py-2 text-xs font-semibold text-orange-700 hover:bg-orange-100 transition-colors"
        >
          <MessageSquarePlus className="h-4 w-4" />
          New chat
        </button>
      </div>

      {/* User profile safety snapshot */}
      <div className="p-3 border-b border-stone-200 space-y-1.5">
        <p className="text-[10px] font-semibold uppercase tracking-wide text-stone-400">Active safety profile</p>
        <div className="flex flex-wrap gap-1">
          <span className="rounded-full bg-green-50 border border-green-200 px-2 py-0.5 text-[11px] font-medium text-green-700">
            {user?.diet}
          </span>
          <span className="rounded-full bg-stone-100 border border-stone-200 px-2 py-0.5 text-[11px] text-stone-700">
            {user?.city}
          </span>
          {user?.default_budget && (
            <span className="rounded-full bg-stone-100 border border-stone-200 px-2 py-0.5 text-[11px] text-stone-700">
              Budget ₹{user.default_budget}
            </span>
          )}
        </div>
        {user?.allergens?.length > 0 && (
          <p className="text-[11px] text-red-700">
            Blocking: {user.allergens.map((a) => a.replace('_', ' ')).join(', ')}
          </p>
        )}
      </div>

      {/* Recent conversations */}
      <div className="flex-1 overflow-y-auto scrollbar-thin p-3 space-y-4">
        <div>
          <p className="text-[10px] font-semibold uppercase tracking-wide text-stone-400 mb-1.5">Recent chats</p>
          {conversations.length === 0 ? (
            <p className="text-xs text-stone-400 px-1">No previous conversations yet.</p>
          ) : (
            <ul className="space-y-1">
              {conversations.map((c) => (
                <li key={c.id}>
                  <div
                    role="button"
                    tabIndex={0}
                    onClick={() => selectConversation(c.id)}
                    onKeyDown={(e) => e.key === 'Enter' && selectConversation(c.id)}
                    className={`group flex items-center justify-between gap-1 rounded-lg px-2.5 py-2 text-xs cursor-pointer ${
                      activeConvId === c.id
                        ? 'bg-orange-50 text-orange-800 font-medium'
                        : 'text-stone-700 hover:bg-stone-100'
                    }`}
                  >
                    <span className="truncate">{c.title}</span>
                    <button
                      type="button"
                      onClick={(e) => handleDeleteConv(e, c.id)}
                      className="opacity-0 group-hover:opacity-100 text-stone-400 hover:text-red-600 p-0.5"
                      title="Delete chat"
                    >
                      <Trash2 className="h-3 w-3" />
                    </button>
                  </div>
                </li>
              ))}
            </ul>
          )}
        </div>

        {reorderItems.length > 0 && (
          <div>
            <p className="text-[10px] font-semibold uppercase tracking-wide text-stone-400 mb-1.5">Order again</p>
            <div className="space-y-1.5">
              {reorderItems.slice(0, 3).map((item) => (
                <button
                  key={item.dish_id}
                  type="button"
                  onClick={() => handleAddDish(item.dish_id)}
                  className="w-full rounded-lg border border-stone-200 bg-stone-50 px-2.5 py-1.5 text-left hover:border-orange-300"
                >
                  <p className="text-xs font-medium text-stone-800 truncate">{item.name}</p>
                  <p className="text-[11px] text-stone-500">₹{item.price} · {item.restaurant_name}</p>
                </button>
              ))}
            </div>
          </div>
        )}
      </div>

      {/* Nav footer */}
      <div className="border-t border-stone-200 p-3 flex items-center justify-between gap-1 text-xs">
        <Link to="/orders" className="inline-flex items-center gap-1 rounded-lg px-2 py-1.5 text-stone-600 hover:bg-stone-100">
          <Package className="h-3.5 w-3.5" /> Orders
        </Link>
        <Link to="/profile" className="inline-flex items-center gap-1 rounded-lg px-2 py-1.5 text-stone-600 hover:bg-stone-100">
          <User className="h-3.5 w-3.5" /> Profile
        </Link>
        <button
          type="button"
          onClick={handleLogout}
          className="inline-flex items-center gap-1 rounded-lg px-2 py-1.5 text-stone-500 hover:bg-stone-100"
          title="Log out"
        >
          <LogOut className="h-3.5 w-3.5" />
        </button>
      </div>
    </div>
  );

  return (
    <div className="h-screen w-full overflow-hidden bg-stone-50 flex">
      {/* Desktop Left Sidebar */}
      <aside className="hidden lg:block w-64 shrink-0 border-r border-stone-200">
        {leftSidebarContent}
      </aside>

      {/* Mobile Left Drawer */}
      {leftOpen && (
        <div className="fixed inset-0 z-50 flex lg:hidden">
          <div className="w-72 max-w-[85vw] shadow-xl">{leftSidebarContent}</div>
          <div className="flex-1 bg-black/30" onClick={() => setLeftOpen(false)} />
        </div>
      )}

      {/* Center Chat Area */}
      <section className="flex flex-1 flex-col min-w-0">
        <header className="flex h-14 shrink-0 items-center justify-between border-b border-stone-200 bg-white px-4">
          <div className="flex items-center gap-2 min-w-0">
            <button
              type="button"
              onClick={() => setLeftOpen(true)}
              className="lg:hidden rounded-lg p-1.5 text-stone-600 hover:bg-stone-100"
              aria-label="Open menu"
            >
              <Menu className="h-5 w-5" />
            </button>
            <Sparkles className="h-4 w-4 text-orange-600 shrink-0" />
            <h1 className="font-semibold text-sm text-stone-900 truncate">Genie AI Ordering</h1>
          </div>

          <button
            type="button"
            onClick={() => setRightOpen(true)}
            className="lg:hidden inline-flex items-center gap-1.5 rounded-lg border border-stone-200 px-2.5 py-1.5 text-xs font-medium text-stone-800"
          >
            <ShoppingBag className="h-4 w-4 text-orange-600" />
            <span>{cart?.item_count || 0}</span>
          </button>
        </header>

        <div ref={scrollRef} className="flex-1 overflow-y-auto scrollbar-thin px-4 py-5">
          <div className="mx-auto max-w-3xl space-y-5">
            {messages.length === 0 ? (
              <div className="py-10 text-center">
                <div className="mx-auto flex h-12 w-12 items-center justify-center rounded-2xl bg-orange-100 text-orange-600">
                  <Sparkles className="h-6 w-6" />
                </div>
                <h2 className="mt-4 text-lg font-bold text-stone-900">
                  Hi {user?.name?.split(' ')[0] || 'there'}, what are you craving?
                </h2>
                <p className="mt-1 text-xs text-stone-500 max-w-md mx-auto">
                  Every search and order respects your <strong>{user?.diet}</strong> diet
                  {user?.allergens?.length ? ` and blocks ${user.allergens.join(', ')}` : ''} in {user?.city}.
                </p>

                <div className="mt-6 flex flex-wrap justify-center gap-2">
                  {SUGGESTED_PROMPTS.map((prompt) => (
                    <button
                      key={prompt}
                      type="button"
                      onClick={() => sendMessage(prompt)}
                      className="rounded-full border border-stone-200 bg-white px-3.5 py-2 text-xs font-medium text-stone-700 hover:border-orange-300 hover:bg-orange-50 hover:text-orange-800 transition-colors"
                    >
                      {prompt}
                    </button>
                  ))}
                </div>
              </div>
            ) : (
              messages.map((m) => (
                <div
                  key={m.id}
                  className={`flex ${m.role === 'user' ? 'justify-end' : 'justify-start'}`}
                >
                  {m.role === 'user' ? (
                    <div className="max-w-[85%] rounded-2xl rounded-tr-sm bg-orange-600 px-4 py-2.5 text-sm text-white shadow-sm">
                      {m.content}
                    </div>
                  ) : (
                    <div className="w-full max-w-[95%]">
                      <ToolTrace trace={m.tool_calls_trace} />
                      <div className="rounded-2xl rounded-tl-sm border border-stone-200 bg-white px-4 py-3 text-sm text-stone-800 shadow-sm leading-relaxed">
                        {m.content ? (
                          <SimpleMarkdown content={m.content} />
                        ) : streaming ? (
                          'Thinking…'
                        ) : (
                          ''
                        )}
                      </div>

                      {m.recommended_dishes && m.recommended_dishes.length > 0 && (
                        <div className="mt-3 grid gap-2.5 sm:grid-cols-2">
                          {m.recommended_dishes.map((dish) => (
                            <DishCard
                              key={dish.id}
                              dish={dish}
                              onAddToCart={handleAddDish}
                              disabled={cartBusy}
                            />
                          ))}
                        </div>
                      )}

                      {m.confirmation_card && (
                        <ConfirmationCard
                          confirmation={m.confirmation_card}
                          busy={cartBusy}
                          isResolved={m.id !== lastConfirmationMsgId || !cart?.items?.length}
                          onConfirmStandard={handleConfirmStandard}
                          onConfirmHighValue={handleConfirmHighValue}
                        />
                      )}

                      {m.order_card && (
                        <div className="mt-3">
                          <OrderTimeline
                            order={m.order_card}
                            onCancel={handleCancelOrderInline}
                            compact
                          />
                        </div>
                      )}
                    </div>
                  )}
                </div>
              ))
            )}
          </div>
        </div>

        <form
          onSubmit={(e) => {
            e.preventDefault();
            sendMessage();
          }}
          className="shrink-0 border-t border-stone-200 bg-white p-3"
        >
          <div className="mx-auto flex max-w-3xl items-center gap-2">
            <input
              type="text"
              value={input}
              onChange={(e) => setInput(e.target.value)}
              disabled={streaming}
              placeholder="Ask Genie: 'spicy veg under ₹300', 'make it two', 'order it'…"
              className="flex-1 rounded-xl border border-stone-300 bg-stone-50 px-4 py-2.5 text-sm focus:border-orange-500 focus:bg-white focus:outline-none focus:ring-1 focus:ring-orange-500 disabled:opacity-60"
            />
            <button
              type="submit"
              disabled={streaming || !input.trim()}
              className="inline-flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-orange-600 text-white hover:bg-orange-700 disabled:opacity-50 transition-colors"
              aria-label="Send message"
            >
              <Send className="h-4 w-4" />
            </button>
          </div>
        </form>
      </section>

      {/* Desktop Right Cart */}
      <aside className="hidden lg:block w-80 shrink-0 border-l border-stone-200">
        <CartPanel
          cart={cart}
          busy={cartBusy}
          error={cartError}
          onUpdateQty={handleUpdateQty}
          onRemove={handleRemoveItem}
          onClear={handleClearCart}
          onPreviewOrder={handlePreviewFromCart}
        />
      </aside>

      {/* Mobile Right Cart Drawer */}
      {rightOpen && (
        <div className="fixed inset-0 z-50 flex justify-end lg:hidden">
          <div className="flex-1 bg-black/30" onClick={() => setRightOpen(false)} />
          <div className="relative w-80 max-w-[90vw] shadow-xl bg-white h-full">
            <button
              type="button"
              onClick={() => setRightOpen(false)}
              className="absolute right-12 top-3 z-10 rounded-lg p-1 text-stone-500 hover:bg-stone-100"
              aria-label="Close cart"
            >
              <X className="h-4 w-4" />
            </button>
            <CartPanel
              cart={cart}
              busy={cartBusy}
              error={cartError}
              onUpdateQty={handleUpdateQty}
              onRemove={handleRemoveItem}
              onClear={handleClearCart}
              onPreviewOrder={handlePreviewFromCart}
            />
          </div>
        </div>
      )}
    </div>
  );
}
