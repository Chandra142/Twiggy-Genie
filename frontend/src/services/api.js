const RAW_BASE = (import.meta.env.VITE_API_BASE_URL || '').trim().replace(/\/+$/, '');

export const API_BASE_URL = RAW_BASE;

const TOKEN_KEY = 'twiggy_genie_token';
const USER_KEY = 'twiggy_genie_user';

export function getStoredToken() {
  return localStorage.getItem(TOKEN_KEY) || '';
}

export function setStoredAuth(token, user) {
  if (token) {
    localStorage.setItem(TOKEN_KEY, token);
  }
  if (user) {
    localStorage.setItem(USER_KEY, JSON.stringify(user));
  }
}

export function getStoredUser() {
  try {
    const raw = localStorage.getItem(USER_KEY);
    return raw ? JSON.parse(raw) : null;
  } catch {
    return null;
  }
}

export function clearStoredAuth() {
  localStorage.removeItem(TOKEN_KEY);
  localStorage.removeItem(USER_KEY);
}

export class ApiError extends Error {
  constructor(message, status, detail) {
    super(message);
    this.status = status;
    this.detail = detail;
  }
}

function extractErrorMessage(body, fallback) {
  if (!body) return fallback;
  if (typeof body === 'string') return body;
  if (typeof body.detail === 'string') return body.detail;
  if (body.detail && typeof body.detail === 'object') {
    if (body.detail.message) return body.detail.message;
    if (Array.isArray(body.detail)) {
      return body.detail.map((e) => e.msg || JSON.stringify(e)).join(', ');
    }
  }
  if (body.message) return body.message;
  return fallback;
}

export async function apiRequest(path, { method = 'GET', body, auth = true } = {}) {
  const headers = { 'Content-Type': 'application/json' };
  if (auth) {
    const token = getStoredToken();
    if (token) {
      headers.Authorization = `Bearer ${token}`;
    }
  }

  const res = await fetch(`${API_BASE_URL}${path}`, {
    method,
    headers,
    body: body !== undefined ? JSON.stringify(body) : undefined,
  });

  const text = await res.text();
  let json = null;
  try {
    json = text ? JSON.parse(text) : null;
  } catch {
    json = text;
  }

  if (!res.ok) {
    const msg = extractErrorMessage(json, `Request failed (${res.status})`);
    throw new ApiError(msg, res.status, json?.detail || json);
  }
  return json;
}

async function consumeSseStream(response, onEvent) {
  if (!response.ok) {
    const txt = await response.text();
    let parsed = null;
    try {
      parsed = JSON.parse(txt);
    } catch {
      parsed = txt;
    }
    throw new ApiError(extractErrorMessage(parsed, `Stream failed (${response.status})`), response.status, parsed);
  }

  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  let buffer = '';

  while (true) {
    const { done, value } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });

    const blocks = buffer.split('\n\n');
    buffer = blocks.pop() || '';

    for (const block of blocks) {
      if (!block.trim()) continue;
      let eventName = 'message';
      const dataLines = [];
      for (const line of block.split('\n')) {
        if (line.startsWith('event:')) {
          eventName = line.slice(6).trim();
        } else if (line.startsWith('data:')) {
          dataLines.push(line.slice(5).trim());
        }
      }
      if (dataLines.length > 0) {
        const raw = dataLines.join('\n');
        try {
          onEvent(eventName, JSON.parse(raw));
        } catch {
          onEvent(eventName, { raw });
        }
      }
    }
  }
}

export const api = {
  getMeta: () => apiRequest('/api/meta', { auth: false }),
  register: (payload) => apiRequest('/api/auth/register', { method: 'POST', body: payload, auth: false }),
  login: (payload) => apiRequest('/api/auth/login', { method: 'POST', body: payload, auth: false }),
  logout: () => apiRequest('/api/auth/logout', { method: 'POST' }),
  getProfile: () => apiRequest('/api/profile'),
  updateProfile: (payload) => apiRequest('/api/profile', { method: 'PUT', body: payload }),

  getCart: () => apiRequest('/api/cart'),
  mutateCart: (payload) => apiRequest('/api/cart/items', { method: 'POST', body: payload }),
  removeCartItem: (dishId) => apiRequest(`/api/cart/items/${encodeURIComponent(dishId)}`, { method: 'DELETE' }),
  clearCart: () => apiRequest('/api/cart', { method: 'DELETE' }),

  previewOrder: (maxBudget = null) =>
    apiRequest('/api/orders/preview', {
      method: 'POST',
      body: maxBudget !== null ? { max_budget: maxBudget } : {},
    }),
  confirmHighValueOrder: (confirmationId, acknowledgedTotal) =>
    apiRequest('/api/orders/confirm-high-value', {
      method: 'POST',
      body: { confirmation_id: confirmationId, acknowledged_total: acknowledgedTotal },
    }),
  placeOrder: (payload) => apiRequest('/api/orders', { method: 'POST', body: payload }),
  listOrders: () => apiRequest('/api/orders'),
  getOrder: (orderId) => apiRequest(`/api/orders/${encodeURIComponent(orderId)}`),
  cancelOrder: (orderId, reason = 'Cancelled by user') =>
    apiRequest(`/api/orders/${encodeURIComponent(orderId)}/cancel`, { method: 'POST', body: { reason } }),
  reorderSuggestions: () => apiRequest('/api/suggestions/reorder'),

  listConversations: () => apiRequest('/api/chat/conversations'),
  getConversation: (id) => apiRequest(`/api/chat/conversations/${encodeURIComponent(id)}`),
  deleteConversation: (id) => apiRequest(`/api/chat/conversations/${encodeURIComponent(id)}`, { method: 'DELETE' }),

  async streamChat({ conversationId, message }, onEvent, signal) {
    const token = getStoredToken();
    const res = await fetch(`${API_BASE_URL}/api/chat/stream`, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        Authorization: `Bearer ${token}`,
      },
      body: JSON.stringify({ conversation_id: conversationId || null, message }),
      signal,
    });
    await consumeSseStream(res, onEvent);
  },

  async streamOrderStatus(orderId, onEvent, signal) {
    const token = getStoredToken();
    const res = await fetch(`${API_BASE_URL}/api/orders/${encodeURIComponent(orderId)}/stream`, {
      method: 'GET',
      headers: {
        Authorization: `Bearer ${token}`,
      },
      signal,
    });
    await consumeSseStream(res, onEvent);
  },
};
