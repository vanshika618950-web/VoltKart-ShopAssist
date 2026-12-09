const API_BASE = "https://voltkart-shopassist.onrender.com";


async function request<T>(path: string, options: RequestInit = {}, token?: string): Promise<T> {
  const headers: Record<string, string> = {
    "Content-Type": "application/json",
    ...(options.headers as Record<string, string> | undefined),
  };
  if (token) {
    headers["Authorization"] = `Bearer ${token}`;
  }

  const res = await fetch(`${API_BASE}${path}`, {
    ...options,
    headers,
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    throw new Error(data.detail || `Request failed (${res.status})`);
  }
  return data as T;
}

export const api = {
  health: () => request<{ status: string; llm_mode: string }>("/api/health"),
  demoCustomers: () => request<import("../types").DemoCustomerOption[]>("/api/auth/demo-customers"),
  login: (payload: {
    email: string;
    order_id?: string;
    otp?: string;
    password?: string;
  }) =>
    request<{ token: string; customer: import("../types").Customer }>("/api/auth/login", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  register: (payload: { name: string; email: string; password: string }) =>
    request<{ token: string; customer: import("../types").Customer }>("/api/auth/register", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  me: (token: string) => request<import("../types").Customer>("/api/auth/me", {}, token),
  myOrders: (token: string) => request<{ orders: import("../types").Order[] }>("/api/customer/orders", {}, token),
  myTickets: (token: string) => request<{ tickets: import("../types").Ticket[] }>("/api/customer/tickets", {}, token),
  myConversations: (token: string) =>
    request<{ conversations: import("../types").ConversationSummaryItem[] }>("/api/customer/conversations", {}, token),
  myConversationDetail: (token: string, conversationId: number) =>
    request<{
      conversation: { id: number; status: string; summary: string | null };
      messages: import("../types").ChatMessage[];
      tickets: import("../types").Ticket[];
    }>(`/api/customer/conversations/${conversationId}`, {}, token),
  sendChat: (token: string, message: string, conversationId: number | null) =>
    request<{
      conversation_id: number;
      status: string;
      reply: string;
      escalated: boolean;
      ticket_id: number | null;
      handoff_summary: Record<string, unknown> | null;
      tool_calls: import("../types").ToolCallTrace[];
      rich_cards: import("../types").RichCard[];
      llm_mode: string;
    }>(
      "/api/chat",
      {
        method: "POST",
        body: JSON.stringify({ message, conversation_id: conversationId }),
      },
      token
    ),
  closeConversation: (token: string, conversationId: number, status: "resolved" | "unresolved") =>
    request(`/api/chat/conversations/${conversationId}/close`, {
      method: "POST",
      body: JSON.stringify({ status }),
    }, token),

  // Admin
  adminMetrics: () => request<import("../types").AdminMetrics>("/api/admin/metrics"),
  adminConversations: (status = "all") =>
    request<{ conversations: any[] }>(`/api/admin/conversations?status=${encodeURIComponent(status)}`),
  adminConversationDetail: (id: number) => request<any>(`/api/admin/conversations/${id}`),
  adminReply: (id: number, payload: { content: string; admin_name: string; resolve_conversation: boolean }) =>
    request<any>(`/api/admin/conversations/${id}/reply`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  adminTickets: (filters: { status?: string; priority?: string; category?: string }) => {
    const params = new URLSearchParams();
    if (filters.status) params.set("status", filters.status);
    if (filters.priority) params.set("priority", filters.priority);
    if (filters.category) params.set("category", filters.category);
    return request<{ tickets: import("../types").Ticket[] }>(`/api/admin/tickets?${params.toString()}`);
  },
  adminUpdateTicket: (
    ticketId: number,
    payload: { status?: string; priority?: string; assigned_to?: string; note?: string; actor?: string }
  ) =>
    request<any>(`/api/admin/tickets/${ticketId}`, {
      method: "PATCH",
      body: JSON.stringify(payload),
    }),
};
