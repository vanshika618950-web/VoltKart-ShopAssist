import { useEffect, useRef, useState } from "react";
import {
  AlertTriangle,
  Bot,
  CheckCircle,
  ChevronDown,
  ChevronRight,
  LogOut,
  MessageSquarePlus,
  Package,
  Send,
  ShieldCheck,
  Sparkles,
  Ticket as TicketIcon,
  User,
  UserCheck,
  Wrench,
  Zap,
} from "lucide-react";
import { Link } from "react-router-dom";
import { api } from "../api/client";
import { OrderStatusCard, RichCardRenderer, StatusPill } from "../components/RichCards";
import {
  ChatMessage,
  ConversationSummaryItem,
  Customer,
  DemoCustomerOption,
  Order,
  Ticket,
} from "../types";

const QUICK_CHIPS = [
  { label: "Track order", prompt: "Where is my order #1001?" },
  { label: "Return item", prompt: "I want to return order #1002" },
  { label: "Find a product", prompt: "Recommend ANC headphones under $300" },
  { label: "Talk to human", prompt: "Please connect me to a human support agent" },
];

export default function CustomerChat() {
  const [token, setToken] = useState<string>(() => localStorage.getItem("voltkart_token") || "");
  const [customer, setCustomer] = useState<Customer | null>(null);
  const [demoCustomers, setDemoCustomers] = useState<DemoCustomerOption[]>([]);
  const [llmMode, setLlmMode] = useState<string>("mock_fallback");

  // Login and registration form state
  const [authMode, setAuthMode] = useState<"login" | "register">("login");
  const [nameInput, setNameInput] = useState("");
  const [emailInput, setEmailInput] = useState("alice.morgan@example.com");
  const [passwordInput, setPasswordInput] = useState("");
  const [orderIdInput, setOrderIdInput] = useState("1001");
  const [otpInput, setOtpInput] = useState("");
  const [authError, setAuthError] = useState("");
  const [authLoading, setAuthLoading] = useState(false);


  // Sidebar & chat state
  const [sidebarTab, setSidebarTab] = useState<"orders" | "tickets" | "history">("orders");
  const [orders, setOrders] = useState<Order[]>([]);
  const [tickets, setTickets] = useState<Ticket[]>([]);
  const [conversations, setConversations] = useState<ConversationSummaryItem[]>([]);

  const [activeConvId, setActiveConvId] = useState<number | null>(null);
  const [convStatus, setConvStatus] = useState<string>("active");
  const [escalatedTicketId, setEscalatedTicketId] = useState<number | null>(null);
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [inputText, setInputText] = useState("");
  const [sending, setSending] = useState(false);
  const [expandedTools, setExpandedTools] = useState<Record<number, boolean>>({});
  const bottomRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    api.health().then((h) => setLlmMode(h.llm_mode)).catch(() => { });
    api.demoCustomers().then(setDemoCustomers).catch(() => { });
  }, []);

  useEffect(() => {
    if (!token) {
      setCustomer(null);
      return;
    }
    api.me(token)
      .then((c) => {
        setCustomer(c);
        refreshSidebar(token);
      })
      .catch(() => {
        localStorage.removeItem("voltkart_token");
        setToken("");
        setCustomer(null);
      });
  }, [token]);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages, sending]);

  const refreshSidebar = async (tok: string) => {
    try {
      const [oRes, tRes, cRes] = await Promise.all([
        api.myOrders(tok),
        api.myTickets(tok),
        api.myConversations(tok),
      ]);
      setOrders(oRes.orders);
      setTickets(tRes.tickets);
      setConversations(cRes.conversations);
    } catch {
      // ignore sidebar refresh errors
    }
  };
  const handleLogin = async (e: React.FormEvent) => {
    e.preventDefault();
    setAuthError("");
    setAuthLoading(true);

    try {
      const res = await api.login({
        email: emailInput,
        password: passwordInput || undefined,
        order_id: passwordInput ? undefined : orderIdInput || undefined,
        otp: passwordInput ? undefined : otpInput || undefined,
      });

      localStorage.setItem("voltkart_token", res.token);
      setToken(res.token);
      setCustomer(res.customer);
      setActiveConvId(null);
      setConvStatus("active");
      setEscalatedTicketId(null);
      setMessages([
        {
          role: "agent",
          content: `Welcome back, ${res.customer.name}! I'm ShopAssist, VoltKart's AI support & sales assistant. Ask me to track an order, check return eligibility, recommend electronics, or update your contact details.`,
        },
      ]);
    } catch (err: any) {
      setAuthError(err.message || "Login failed");
    } finally {
      setAuthLoading(false);
    }
  };

  const handleRegister = async (e: React.FormEvent) => {
    e.preventDefault();
    setAuthError("");
    setAuthLoading(true);

    try {
      const res = await api.register({
        name: nameInput,
        email: emailInput,
        password: passwordInput,
      });

      localStorage.setItem("voltkart_token", res.token);
      setToken(res.token);
      setCustomer(res.customer);
      setActiveConvId(null);
      setConvStatus("active");
      setEscalatedTicketId(null);
      setMessages([
        {
          role: "agent",
          content: `Welcome to VoltKart, ${res.customer.name}! I'm ShopAssist, your AI support and sales assistant.`,
        },
      ]);
    } catch (err: any) {
      setAuthError(err.message || "Registration failed");
    } finally {
      setAuthLoading(false);
    }
  };
  const handleLogout = () => {
    localStorage.removeItem("voltkart_token");
    setToken("");
    setCustomer(null);
    setMessages([]);
    setActiveConvId(null);
  };

  const startNewChat = () => {
    setActiveConvId(null);
    setConvStatus("active");
    setEscalatedTicketId(null);
    setMessages([
      {
        role: "agent",
        content: `Started a new conversation for ${customer?.name}. How can I help you with VoltKart today?`,
      },
    ]);
  };

  const loadConversation = async (convId: number) => {
    if (!token) return;
    const detail = await api.myConversationDetail(token, convId);
    setActiveConvId(convId);
    setConvStatus(detail.conversation.status);
    const escTicket = detail.tickets?.find((t) => t.status === "escalated");
    setEscalatedTicketId(escTicket ? escTicket.id : null);

    // Group tool messages with subsequent agent message
    const visible: ChatMessage[] = [];
    let pendingTools: any[] = [];
    for (const m of detail.messages) {
      if (m.role === "tool") {
        pendingTools.push({
          tool_name: m.tool_name,
          arguments: (m.tool_payload as any)?.arguments || {},
          result: (m.tool_payload as any)?.result || m.tool_payload || {},
        });
      } else {
        visible.push({
          ...m,
          tool_calls: m.role === "agent" && pendingTools.length ? pendingTools : undefined,
        });
        if (m.role === "agent") pendingTools = [];
      }
    }
    setMessages(visible);
  };

  const handleSend = async (customText?: string) => {
    const text = (customText ?? inputText).trim();
    if (!text || !token || sending) return;

    if (!customText) setInputText("");
    setMessages((prev) => [...prev, { role: "customer", content: text }]);
    setSending(true);

    try {
      const res = await api.sendChat(token, text, activeConvId);
      setActiveConvId(res.conversation_id);
      setConvStatus(res.status);
      setLlmMode(res.llm_mode);
      if (res.escalated && res.ticket_id) {
        setEscalatedTicketId(res.ticket_id);
      }
      setMessages((prev) => [
        ...prev,
        {
          role: "agent",
          content: res.reply,
          tool_calls: res.tool_calls,
          rich_cards: res.rich_cards,
        },
      ]);
      refreshSidebar(token);
    } catch (err: any) {
      setMessages((prev) => [
        ...prev,
        {
          role: "agent",
          content: err.message || "Something went wrong. Please try again.",
        },
      ]);
    } finally {
      setSending(false);
    }
  };

  const handleResolveConversation = async () => {
    if (!token || !activeConvId) return;
    await api.closeConversation(token, activeConvId, "resolved");
    setConvStatus("resolved");
    refreshSidebar(token);
  };



  // Verification Screen
  if (!customer) {
    return (
      <div className="min-h-screen flex flex-col bg-slate-50">
        <header className="flex items-center justify-between border-b bg-white px-6 py-4">
          <h1 className="text-xl font-bold text-slate-900">
            VoltKart
          </h1>
          <Link
            to="/admin"
            className="text-sm font-medium text-blue-600 hover:underline"
          >
            Admin Dashboard
          </Link>
        </header>

        <main className="flex flex-1 items-center justify-center px-4 py-10">
          <div className="w-full max-w-md rounded-2xl border bg-white p-8 shadow-sm">
            <div className="mb-6 text-center">
              <h2 className="text-2xl font-bold text-slate-900">
                {authMode === "register"
                  ? "Create your VoltKart account"
                  : "Welcome to VoltKart"}
              </h2>
              <p className="mt-2 text-sm text-slate-500">
                {authMode === "register"
                  ? "Register to access your support assistant."
                  : "Sign in to access your support assistant."}
              </p>
            </div>

            <div className="mb-6 grid grid-cols-2 rounded-lg bg-slate-100 p-1">
              <button
                type="button"
                onClick={() => {
                  setAuthMode("login");
                  setAuthError("");
                  setPasswordInput("");
                }}
                className={`rounded-md py-2 text-sm font-semibold ${authMode === "login"
                    ? "bg-white text-blue-600 shadow-sm"
                    : "text-slate-500"
                  }`}
              >
                Sign in
              </button>

              <button
                type="button"
                onClick={() => {
                  setAuthMode("register");
                  setAuthError("");
                  setPasswordInput("");
                }}
                className={`rounded-md py-2 text-sm font-semibold ${authMode === "register"
                    ? "bg-white text-blue-600 shadow-sm"
                    : "text-slate-500"
                  }`}
              >
                Create account
              </button>
            </div>

            <form
              onSubmit={
                authMode === "register" ? handleRegister : handleLogin
              }
              className="space-y-4"
            >
              {authMode === "register" && (
                <div>
                  <label className="mb-1 block text-sm font-medium text-slate-700">
                    Full name
                  </label>
                  <input
                    type="text"
                    value={nameInput}
                    onChange={(e) => setNameInput(e.target.value)}
                    placeholder="Enter your full name"
                    required
                    minLength={2}
                    className="w-full rounded-lg border border-slate-300 px-3 py-2.5 outline-none focus:border-blue-500 focus:ring-2 focus:ring-blue-100"
                  />
                </div>
              )}

              <div>
                <label className="mb-1 block text-sm font-medium text-slate-700">
                  Email address
                </label>
                <input
                  type="email"
                  value={emailInput}
                  onChange={(e) => setEmailInput(e.target.value)}
                  placeholder="you@example.com"
                  required
                  className="w-full rounded-lg border border-slate-300 px-3 py-2.5 outline-none focus:border-blue-500 focus:ring-2 focus:ring-blue-100"
                />
              </div>

              <div>
                <label className="mb-1 block text-sm font-medium text-slate-700">
                  Password
                </label>
                <input
                  type="password"
                  value={passwordInput}
                  onChange={(e) => setPasswordInput(e.target.value)}
                  placeholder={
                    authMode === "register"
                      ? "Create a password (minimum 8 characters)"
                      : "Enter your password"
                  }
                  required
                  minLength={8}
                  maxLength={128}
                  className="w-full rounded-lg border border-slate-300 px-3 py-2.5 outline-none focus:border-blue-500 focus:ring-2 focus:ring-blue-100"
                />
              </div>

              {authMode === "login" && (
                <div className="rounded-lg border border-dashed border-slate-300 p-3">
                  <p className="mb-3 text-sm font-semibold text-slate-700">
                    Demo login (optional)
                  </p>

                  <label className="mb-1 block text-xs font-medium text-slate-600">
                    Demo Order ID
                  </label>
                  <input
                    type="text"
                    value={orderIdInput}
                    onChange={(e) => setOrderIdInput(e.target.value)}
                    placeholder="Enter demo order ID"
                    className="mb-3 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm outline-none focus:border-blue-500"
                  />

                  <label className="mb-1 block text-xs font-medium text-slate-600">
                    Demo OTP
                  </label>
                  <input
                    type="text"
                    value={otpInput}
                    onChange={(e) => setOtpInput(e.target.value)}
                    placeholder="Enter demo OTP"
                    className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm outline-none focus:border-blue-500"
                  />
                  <p className="mt-2 text-xs text-slate-500">
                    Leave the password empty to use demo verification.
                  </p>
                </div>
              )}

              {authError && (
                <p className="rounded-lg bg-red-50 p-3 text-sm text-red-600">
                  {authError}
                </p>
              )}

              <button
                type="submit"
                disabled={authLoading}
                className="w-full rounded-lg bg-blue-600 px-4 py-3 font-semibold text-white transition hover:bg-blue-700 disabled:opacity-50"
              >
                {authLoading
                  ? "Please wait..."
                  : authMode === "register"
                    ? "Create account"
                    : "Sign in"}
              </button>
            </form>
          </div>
        </main>
      </div>
    );
  }


  return (
    <div className="h-screen flex flex-col bg-slate-50">
      {/* Top Navbar */}
      <header className="h-14 bg-white border-b border-slate-200 px-4 sm:px-6 flex items-center justify-between shrink-0">
        <div className="flex items-center gap-3">
          <div className="w-8 h-8 rounded-lg bg-volt-600 text-white flex items-center justify-center">
            <Zap className="w-4 h-4" />
          </div>
          <div>
            <div className="flex items-center gap-2">
              <span className="font-bold text-slate-900 text-sm sm:text-base">VoltKart ShopAssist</span>
              <span className="text-[11px] px-2 py-0.5 rounded-full bg-slate-100 text-slate-600 font-medium">
                {llmMode.startsWith("mock") ? "Mock Fallback Mode" : `Gemini (${llmMode})`}
              </span>
            </div>
          </div>
        </div>

        <div className="flex items-center gap-2.5">
          <div className="hidden sm:flex items-center gap-2 text-xs bg-slate-100 px-3 py-1.5 rounded-full">
            <User className="w-3.5 h-3.5 text-volt-600" />
            <span className="font-semibold text-slate-800">{customer.name}</span>
            <span className="uppercase text-[10px] font-bold px-1.5 py-0.5 rounded bg-volt-100 text-volt-800">
              {customer.tier}
            </span>
          </div>
          <Link
            to="/admin"
            className="text-xs font-semibold px-3 py-1.5 rounded-lg border border-slate-300 bg-white text-slate-700 hover:bg-slate-50"
          >
            Admin Dashboard
          </Link>
          <button
            onClick={handleLogout}
            title="Sign out"
            className="p-1.5 rounded-lg text-slate-500 hover:bg-slate-100 hover:text-slate-800"
          >
            <LogOut className="w-4 h-4" />
          </button>
        </div>
      </header>

      <div className="flex-1 flex overflow-hidden">
        {/* Sidebar: My Orders, My Tickets, Past Conversations */}
        <aside className="w-80 bg-white border-r border-slate-200 hidden md:flex flex-col shrink-0">
          <div className="p-3 border-b border-slate-200 flex items-center justify-between">
            <span className="text-xs font-bold uppercase tracking-wider text-slate-500">My Account</span>
            <button
              onClick={startNewChat}
              className="inline-flex items-center gap-1 text-xs font-semibold text-volt-600 hover:text-volt-700"
            >
              <MessageSquarePlus className="w-3.5 h-3.5" /> New Chat
            </button>
          </div>

          <div className="grid grid-cols-3 border-b border-slate-200 text-xs font-semibold">
            {(["orders", "tickets", "history"] as const).map((tab) => (
              <button
                key={tab}
                onClick={() => setSidebarTab(tab)}
                className={`py-2.5 border-b-2 transition ${sidebarTab === tab
                    ? "border-volt-600 text-volt-700 bg-volt-50/50"
                    : "border-transparent text-slate-500 hover:text-slate-800"
                  }`}
              >
                {tab === "orders" ? `Orders (${orders.length})` : tab === "tickets" ? `Tickets (${tickets.length})` : `Chats (${conversations.length})`}
              </button>
            ))}
          </div>

          <div className="flex-1 overflow-y-auto p-3 space-y-2.5">
            {sidebarTab === "orders" &&
              orders.map((o) => (
                <div key={o.order_id} className="space-y-1.5">
                  <OrderStatusCard order={o} />
                  <button
                    onClick={() => handleSend(`What is the status of my order #${o.order_id}?`)}
                    className="w-full text-[11px] font-medium text-volt-700 bg-volt-50 hover:bg-volt-100 rounded-lg py-1 transition"
                  >
                    Ask ShopAssist about #{o.order_id}
                  </button>
                </div>
              ))}

            {sidebarTab === "tickets" &&
              (tickets.length === 0 ? (
                <p className="text-xs text-slate-500 p-2">No support tickets yet.</p>
              ) : (
                tickets.map((t) => (
                  <div key={t.id} className="border border-slate-200 rounded-xl p-3 bg-slate-50/60 space-y-1">
                    <div className="flex items-center justify-between gap-2">
                      <span className="text-xs font-bold text-slate-900 flex items-center gap-1">
                        <TicketIcon className="w-3.5 h-3.5 text-volt-600" /> #{t.id}
                      </span>
                      <StatusPill status={t.status} />
                    </div>
                    <p className="text-xs font-medium text-slate-800">{t.subject}</p>
                    <p className="text-[11px] text-slate-500">
                      {t.category} · Priority: {t.priority}
                    </p>
                  </div>
                ))
              ))}

            {sidebarTab === "history" &&
              (conversations.length === 0 ? (
                <p className="text-xs text-slate-500 p-2">No past conversations yet.</p>
              ) : (
                conversations.map((c) => (
                  <button
                    key={c.id}
                    onClick={() => loadConversation(c.id)}
                    className={`w-full text-left border rounded-xl p-3 transition ${activeConvId === c.id
                        ? "border-volt-500 bg-volt-50/60"
                        : "border-slate-200 hover:bg-slate-50"
                      }`}
                  >
                    <div className="flex items-center justify-between gap-2 mb-1">
                      <span className="text-xs font-bold text-slate-900">Chat #{c.id}</span>
                      <StatusPill status={c.status} />
                    </div>
                    <p className="text-xs text-slate-600 line-clamp-2">{c.summary || c.preview || "Open conversation"}</p>
                  </button>
                ))
              ))}
          </div>
        </aside>

        {/* Main Chat Area */}
        <section className="flex-1 flex flex-col overflow-hidden">
          {/* Escalated Banner */}
          {(convStatus === "escalated" || escalatedTicketId) && (
            <div className="bg-rose-600 text-white px-4 py-2.5 flex items-center justify-between gap-3 text-xs sm:text-sm shrink-0">
              <div className="flex items-center gap-2 font-medium">
                <AlertTriangle className="w-4 h-4 shrink-0" />
                <span>
                  Escalated to Human Support{escalatedTicketId ? ` (Ticket #${escalatedTicketId})` : ""}. A specialist can reply directly in this chat or view it in Admin Dashboard.
                </span>
              </div>
              <Link to="/admin" className="underline font-semibold shrink-0">
                View in Admin →
              </Link>
            </div>
          )}

          {/* Active conversation bar */}
          <div className="px-4 py-2 bg-white border-b border-slate-200 flex items-center justify-between text-xs shrink-0">
            <div className="flex items-center gap-2 text-slate-600">
              <Sparkles className="w-3.5 h-3.5 text-volt-600" />
              <span>{activeConvId ? `Conversation #${activeConvId}` : "New Conversation"}</span>
              <StatusPill status={convStatus} />
            </div>
            {activeConvId && convStatus === "active" && (
              <button
                onClick={handleResolveConversation}
                className="inline-flex items-center gap-1 text-emerald-700 hover:text-emerald-800 font-semibold"
              >
                <CheckCircle className="w-3.5 h-3.5" /> Mark Resolved
              </button>
            )}
          </div>

          {/* Messages */}
          <div className="flex-1 overflow-y-auto p-4 sm:p-6 space-y-4">
            {messages.map((m, idx) => {
              const isCustomer = m.role === "customer";
              const isHuman = m.role === "human";
              return (
                <div key={idx} className={`flex ${isCustomer ? "justify-end" : "justify-start"}`}>
                  <div className={`max-w-2xl space-y-2 ${isCustomer ? "items-end" : "items-start"} flex flex-col`}>
                    <div
                      className={`rounded-2xl px-4 py-3 text-sm shadow-sm ${isCustomer
                          ? "bg-volt-600 text-white rounded-br-sm"
                          : isHuman
                            ? "bg-emerald-50 border border-emerald-200 text-emerald-950 rounded-bl-sm"
                            : "bg-white border border-slate-200 text-slate-800 rounded-bl-sm"
                        }`}
                    >
                      {!isCustomer && (
                        <div className="flex items-center gap-1.5 text-[11px] font-semibold mb-1 text-slate-500">
                          {isHuman ? (
                            <>
                              <UserCheck className="w-3.5 h-3.5 text-emerald-600" />
                              <span className="text-emerald-700">Human Support Specialist</span>
                            </>
                          ) : (
                            <>
                              <Bot className="w-3.5 h-3.5 text-volt-600" />
                              <span>ShopAssist AI</span>
                            </>
                          )}
                        </div>
                      )}
                      <div className="whitespace-pre-wrap leading-relaxed">{m.content}</div>
                    </div>

                    {/* Rich Cards */}
                    {m.rich_cards && m.rich_cards.length > 0 && (
                      <div className="space-y-2 w-full">
                        {m.rich_cards.map((card, cIdx) => (
                          <RichCardRenderer key={cIdx} card={card} />
                        ))}
                      </div>
                    )}

                    {/* Collapsible Tool Trace */}
                    {m.tool_calls && m.tool_calls.length > 0 && (
                      <div className="w-full">
                        <button
                          onClick={() => setExpandedTools((prev) => ({ ...prev, [idx]: !prev[idx] }))}
                          className="inline-flex items-center gap-1 text-[11px] font-medium text-slate-500 hover:text-slate-800"
                        >
                          {expandedTools[idx] ? <ChevronDown className="w-3 h-3" /> : <ChevronRight className="w-3 h-3" />}
                          <Wrench className="w-3 h-3" />
                          <span>
                            {m.tool_calls.length} DB tool call{m.tool_calls.length > 1 ? "s" : ""}:{" "}
                            {m.tool_calls.map((t) => t.tool_name).join(", ")}
                          </span>
                        </button>
                        {expandedTools[idx] && (
                          <div className="mt-1.5 bg-slate-900 text-slate-100 rounded-xl p-3 text-[11px] font-mono space-y-2 max-w-xl overflow-x-auto">
                            {m.tool_calls.map((tc, tIdx) => (
                              <div key={tIdx} className="border-b border-slate-700 pb-2 last:border-none last:pb-0">
                                <div className="text-amber-300 font-semibold">
                                  {tc.tool_name}({JSON.stringify(tc.arguments)})
                                </div>
                                <pre className="text-slate-300 whitespace-pre-wrap mt-1">
                                  {JSON.stringify(tc.result, null, 2)}
                                </pre>
                              </div>
                            ))}
                          </div>
                        )}
                      </div>
                    )}
                  </div>
                </div>
              );
            })}

            {sending && (
              <div className="flex justify-start">
                <div className="bg-white border border-slate-200 rounded-2xl px-4 py-3 flex items-center gap-2 text-xs text-slate-500 shadow-sm">
                  <Package className="w-3.5 h-3.5 text-volt-600 animate-pulse" />
                  <span>ShopAssist is checking VoltKart DB</span>
                  <span className="flex gap-1 ml-1">
                    <span className="w-1.5 h-1.5 bg-volt-500 rounded-full typing-dot" />
                    <span className="w-1.5 h-1.5 bg-volt-500 rounded-full typing-dot" />
                    <span className="w-1.5 h-1.5 bg-volt-500 rounded-full typing-dot" />
                  </span>
                </div>
              </div>
            )}
            <div ref={bottomRef} />
          </div>

          {/* Quick-action chips + Input */}
          <div className="bg-white border-t border-slate-200 p-3 sm:p-4 space-y-2.5 shrink-0">
            <div className="flex flex-wrap gap-1.5">
              {QUICK_CHIPS.map((chip) => (
                <button
                  key={chip.label}
                  onClick={() => handleSend(chip.prompt)}
                  disabled={sending}
                  className="text-xs font-medium px-3 py-1 rounded-full bg-slate-100 hover:bg-volt-50 hover:text-volt-700 text-slate-700 border border-slate-200 transition"
                >
                  {chip.label}
                </button>
              ))}
            </div>

            <form
              onSubmit={(e) => {
                e.preventDefault();
                handleSend();
              }}
              className="flex gap-2"
            >
              <input
                type="text"
                value={inputText}
                onChange={(e) => setInputText(e.target.value)}
                placeholder="Ask about an order (#1001), returns, products, policies, or support..."
                className="flex-1 rounded-xl border border-slate-300 px-4 py-2.5 text-sm focus:outline-none focus:ring-2 focus:ring-volt-500"
              />
              <button
                type="submit"
                disabled={sending || !inputText.trim()}
                className="inline-flex items-center gap-1.5 px-5 py-2.5 rounded-xl bg-volt-600 text-white text-sm font-semibold hover:bg-volt-700 transition disabled:opacity-50"
              >
                <Send className="w-4 h-4" />
                Send
              </button>
            </form>
          </div>
        </section>
      </div>
    </div>
  );
}
