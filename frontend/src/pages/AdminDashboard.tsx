import { useEffect, useState } from "react";
import {
  Activity,
  AlertOctagon,
  Bot,
  CheckCircle2,
  Clock,
  Eye,
  Inbox,
  RefreshCw,
  Ticket as TicketIcon,
  Zap,
} from "lucide-react";
import { Link } from "react-router-dom";
import { api } from "../api/client";
import { CategoryBarChart, TrendOverTimeChart } from "../components/Charts";
import { StatusPill } from "../components/RichCards";
import { TranscriptModal } from "../components/TranscriptModal";
import { AdminMetrics, Ticket } from "../types";

export default function AdminDashboard() {
  const [metrics, setMetrics] = useState<AdminMetrics | null>(null);
  const [tab, setTab] = useState<"escalated" | "resolved" | "unresolved" | "tickets">("escalated");
  const [conversations, setConversations] = useState<any[]>([]);
  const [tickets, setTickets] = useState<Ticket[]>([]);
  const [selectedDetail, setSelectedDetail] = useState<any>(null);
  const [loading, setLoading] = useState(true);

  // Ticket filters
  const [statusFilter, setStatusFilter] = useState("all");
  const [priorityFilter, setPriorityFilter] = useState("all");
  const [categoryFilter, setCategoryFilter] = useState("all");

  // Inline note modal / state for tickets
  const [noteInputs, setNoteInputs] = useState<Record<number, string>>({});
  const [expandedAudit, setExpandedAudit] = useState<Record<number, boolean>>({});

  // Quick inline reply on escalated tab
  const [quickReplies, setQuickReplies] = useState<Record<number, string>>({});

  const loadAll = async () => {
    setLoading(true);
    try {
      const [m, cEsc, cAll, tRes] = await Promise.all([
        api.adminMetrics(),
        api.adminConversations(tab === "tickets" ? "all" : tab),
        api.adminConversations("all"),
        api.adminTickets({
          status: statusFilter,
          priority: priorityFilter,
          category: categoryFilter,
        }),
      ]);
      setMetrics(m);
      setConversations(tab === "tickets" ? cAll.conversations : cEsc.conversations);
      setTickets(tRes.tickets);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadAll();
  }, [tab, statusFilter, priorityFilter, categoryFilter]);

  const openTranscript = async (convId: number) => {
    const detail = await api.adminConversationDetail(convId);
    setSelectedDetail(detail);
  };

  const handleAdminReply = async (convId: number, content: string, resolve: boolean) => {
    await api.adminReply(convId, {
      content,
      admin_name: "Alex (Senior Support)",
      resolve_conversation: resolve,
    });
    if (selectedDetail?.conversation?.id === convId) {
      const updated = await api.adminConversationDetail(convId);
      setSelectedDetail(updated);
    }
    await loadAll();
  };

  const handleUpdateTicket = async (
    ticketId: number,
    patch: { status?: string; priority?: string; assigned_to?: string; note?: string }
  ) => {
    await api.adminUpdateTicket(ticketId, { ...patch, actor: "admin:Alex (Supervisor)" });
    if (patch.note) {
      setNoteInputs((prev) => ({ ...prev, [ticketId]: "" }));
    }
    await loadAll();
  };

  const uniqueCategories = Array.from(new Set(tickets.map((t) => t.category)));

  return (
    <div className="min-h-screen bg-slate-50">
      <header className="h-14 bg-slate-900 text-white px-4 sm:px-6 flex items-center justify-between">
        <div className="flex items-center gap-3">
          <div className="w-8 h-8 rounded-lg bg-volt-600 flex items-center justify-center">
            <Zap className="w-4 h-4" />
          </div>
          <div>
            <span className="font-bold">VoltKart Admin Dashboard</span>
            <span className="ml-2 text-xs text-slate-400 hidden sm:inline">ShopAssist Operations & Escalations</span>
          </div>
        </div>
        <div className="flex items-center gap-2.5">
          <button
            onClick={loadAll}
            className="inline-flex items-center gap-1.5 text-xs px-3 py-1.5 rounded-lg bg-white/10 hover:bg-white/20"
          >
            <RefreshCw className={`w-3.5 h-3.5 ${loading ? "animate-spin" : ""}`} /> Refresh
          </button>
          <Link
            to="/"
            className="text-xs font-semibold px-3.5 py-1.5 rounded-lg bg-volt-600 hover:bg-volt-700"
          >
            ← Customer Chat
          </Link>
        </div>
      </header>

      <main className="max-w-7xl mx-auto p-4 sm:p-6 space-y-6">
        {/* KPI Cards */}
        {metrics && (
          <div className="grid grid-cols-2 md:grid-cols-3 lg:grid-cols-6 gap-3.5">
            <KpiCard icon={<Activity className="w-4 h-4 text-volt-600" />} label="Total Queries" value={metrics.kpis.total_queries} />
            <KpiCard
              icon={<Bot className="w-4 h-4 text-emerald-600" />}
              label="Resolved by AI"
              value={`${metrics.kpis.pct_resolved_by_ai}%`}
              sub={`${metrics.kpis.resolved_by_ai} conversations`}
            />
            <KpiCard icon={<AlertOctagon className="w-4 h-4 text-rose-600" />} label="Escalated" value={metrics.kpis.escalated} />
            <KpiCard icon={<Inbox className="w-4 h-4 text-amber-600" />} label="Unresolved" value={metrics.kpis.unresolved} />
            <KpiCard icon={<Clock className="w-4 h-4 text-indigo-600" />} label="Avg Resolution" value={`${metrics.kpis.avg_resolution_minutes}m`} />
            <KpiCard icon={<TicketIcon className="w-4 h-4 text-blue-600" />} label="Open Tickets" value={metrics.kpis.open_tickets} />
          </div>
        )}

        {/* Charts */}
        {metrics && (
          <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
            <CategoryBarChart data={metrics.queries_by_category} />
            <TrendOverTimeChart data={metrics.trend_over_time} />
          </div>
        )}

        {/* Tabs */}
        <div className="bg-white border border-slate-200 rounded-2xl shadow-sm overflow-hidden">
          <div className="border-b border-slate-200 px-4 flex flex-wrap gap-2">
            {(
              [
                { id: "escalated", label: `Escalated (${metrics?.kpis.escalated ?? 0})` },
                { id: "resolved", label: `Resolved (${metrics?.kpis.resolved_by_ai ?? 0})` },
                { id: "unresolved", label: `Unresolved (${metrics?.kpis.unresolved ?? 0})` },
                { id: "tickets", label: `All Tickets (${tickets.length})` },
              ] as const
            ).map((t) => (
              <button
                key={t.id}
                onClick={() => setTab(t.id)}
                className={`px-4 py-3 text-sm font-semibold border-b-2 transition ${
                  tab === t.id
                    ? "border-volt-600 text-volt-700"
                    : "border-transparent text-slate-500 hover:text-slate-900"
                }`}
              >
                {t.label}
              </button>
            ))}
          </div>

          {/* Conversation Tabs */}
          {tab !== "tickets" && (
            <div className="p-4 space-y-3">
              {conversations.length === 0 ? (
                <p className="text-sm text-slate-500 py-6 text-center">No conversations in this category.</p>
              ) : (
                conversations.map((c) => (
                  <div key={c.id} className="border border-slate-200 rounded-xl p-4 hover:border-slate-300 transition space-y-3">
                    <div className="flex flex-wrap items-start justify-between gap-2">
                      <div>
                        <div className="flex items-center gap-2">
                          <span className="font-bold text-slate-900 text-sm">Conversation #{c.id}</span>
                          <StatusPill status={c.status} />
                          <span className="text-xs px-2 py-0.5 rounded bg-slate-100 text-slate-600">
                            {c.category}
                          </span>
                          <span className="text-xs text-slate-500">
                            {c.tool_call_count} tool call{c.tool_call_count === 1 ? "" : "s"}
                          </span>
                        </div>
                        <p className="text-xs text-slate-600 mt-1">
                          {c.customer?.name} ({c.customer?.email}) · Tier: <strong className="uppercase">{c.customer?.tier}</strong>
                        </p>
                      </div>
                      <button
                        onClick={() => openTranscript(c.id)}
                        className="inline-flex items-center gap-1.5 text-xs font-semibold px-3 py-1.5 rounded-lg bg-slate-900 text-white hover:bg-slate-800"
                      >
                        <Eye className="w-3.5 h-3.5" /> View Transcript & Tools
                      </button>
                    </div>

                    <p className="text-sm text-slate-800 bg-slate-50 rounded-lg p-3 border border-slate-100">
                      {c.summary}
                    </p>

                    {/* Handoff summary & inline Human Takeover box for Escalated */}
                    {tab === "escalated" && (
                      <div className="bg-rose-50/70 border border-rose-200 rounded-xl p-3 space-y-2">
                        {c.handoff_summary && (
                          <div className="text-xs text-rose-900 space-y-1">
                            <div className="font-bold">Structured Handoff Summary</div>
                            {c.handoff_summary.triggers && (
                              <div>Triggers: {c.handoff_summary.triggers.join(", ")}</div>
                            )}
                            {c.handoff_summary.recommended_next_action && (
                              <div>Recommended Action: {c.handoff_summary.recommended_next_action}</div>
                            )}
                          </div>
                        )}
                        <div className="flex gap-2">
                          <input
                            type="text"
                            placeholder="Take over: reply as human specialist..."
                            value={quickReplies[c.id] || ""}
                            onChange={(e) => setQuickReplies((prev) => ({ ...prev, [c.id]: e.target.value }))}
                            className="flex-1 rounded-lg border border-rose-200 bg-white px-3 py-1.5 text-xs focus:outline-none focus:ring-2 focus:ring-emerald-500"
                          />
                          <button
                            onClick={async () => {
                              const txt = (quickReplies[c.id] || "").trim();
                              if (!txt) return;
                              await handleAdminReply(c.id, txt, false);
                              setQuickReplies((prev) => ({ ...prev, [c.id]: "" }));
                            }}
                            className="px-3 py-1.5 rounded-lg bg-emerald-600 text-white text-xs font-semibold hover:bg-emerald-700"
                          >
                            Reply as Human
                          </button>
                        </div>
                      </div>
                    )}
                  </div>
                ))
              )}
            </div>
          )}

          {/* Tickets Tab */}
          {tab === "tickets" && (
            <div className="p-4 space-y-4">
              <div className="flex flex-wrap gap-3 items-center bg-slate-50 p-3 rounded-xl border border-slate-200 text-xs">
                <span className="font-semibold text-slate-700">Filters:</span>
                <select
                  value={statusFilter}
                  onChange={(e) => setStatusFilter(e.target.value)}
                  className="rounded-lg border border-slate-300 px-2.5 py-1.5 bg-white"
                >
                  <option value="all">All Statuses</option>
                  <option value="open">Open</option>
                  <option value="in_progress">In Progress</option>
                  <option value="escalated">Escalated</option>
                  <option value="resolved">Resolved</option>
                </select>
                <select
                  value={priorityFilter}
                  onChange={(e) => setPriorityFilter(e.target.value)}
                  className="rounded-lg border border-slate-300 px-2.5 py-1.5 bg-white"
                >
                  <option value="all">All Priorities</option>
                  <option value="low">Low</option>
                  <option value="medium">Medium</option>
                  <option value="high">High</option>
                  <option value="urgent">Urgent</option>
                </select>
                <select
                  value={categoryFilter}
                  onChange={(e) => setCategoryFilter(e.target.value)}
                  className="rounded-lg border border-slate-300 px-2.5 py-1.5 bg-white"
                >
                  <option value="all">All Categories</option>
                  {uniqueCategories.map((cat) => (
                    <option key={cat} value={cat}>{cat}</option>
                  ))}
                </select>
              </div>

              <div className="space-y-3">
                {tickets.map((t) => (
                  <div key={t.id} className="border border-slate-200 rounded-xl p-4 space-y-3">
                    <div className="flex flex-wrap items-start justify-between gap-2">
                      <div>
                        <div className="flex items-center gap-2">
                          <span className="font-bold text-slate-900 text-sm">Ticket #{t.id}</span>
                          <StatusPill status={t.status} />
                          <span className="text-xs px-2 py-0.5 rounded bg-slate-100 text-slate-700 font-medium">
                            {t.priority}
                          </span>
                          <span className="text-xs text-slate-500">{t.category}</span>
                        </div>
                        <p className="font-semibold text-sm text-slate-900 mt-1">{t.subject}</p>
                        <p className="text-xs text-slate-600">
                          {t.customer_name} ({t.customer_email}) · Assigned: <strong>{t.assigned_to || "Unassigned"}</strong>
                        </p>
                      </div>
                      {t.conversation_id && (
                        <button
                          onClick={() => openTranscript(t.conversation_id!)}
                          className="text-xs font-semibold text-volt-600 hover:underline"
                        >
                          View Chat #{t.conversation_id}
                        </button>
                      )}
                    </div>

                    <p className="text-xs text-slate-700 whitespace-pre-wrap bg-slate-50 p-2.5 rounded-lg border border-slate-100">
                      {t.description}
                    </p>

                    {/* Admin Controls */}
                    <div className="flex flex-wrap gap-2 items-center text-xs">
                      <select
                        value={t.status}
                        onChange={(e) => handleUpdateTicket(t.id, { status: e.target.value })}
                        className="rounded-lg border border-slate-300 px-2 py-1 bg-white"
                      >
                        <option value="open">Open</option>
                        <option value="in_progress">In Progress</option>
                        <option value="escalated">Escalated</option>
                        <option value="resolved">Resolved</option>
                      </select>

                      <select
                        value={t.assigned_to || ""}
                        onChange={(e) => handleUpdateTicket(t.id, { assigned_to: e.target.value })}
                        className="rounded-lg border border-slate-300 px-2 py-1 bg-white"
                      >
                        <option value="">Unassigned</option>
                        <option value="Alex (Senior Support)">Alex (Senior Support)</option>
                        <option value="Billing Specialist">Billing Specialist</option>
                        <option value="Senior Hardware Desk">Senior Hardware Desk</option>
                        <option value="Returns Desk">Returns Desk</option>
                      </select>

                      <div className="flex-1 flex gap-1.5 min-w-[220px]">
                        <input
                          type="text"
                          placeholder="Add internal audit note..."
                          value={noteInputs[t.id] || ""}
                          onChange={(e) => setNoteInputs((prev) => ({ ...prev, [t.id]: e.target.value }))}
                          className="flex-1 rounded-lg border border-slate-300 px-2.5 py-1"
                        />
                        <button
                          onClick={() => {
                            const note = (noteInputs[t.id] || "").trim();
                            if (note) handleUpdateTicket(t.id, { note });
                          }}
                          className="px-3 py-1 rounded-lg bg-slate-800 text-white font-semibold hover:bg-slate-900"
                        >
                          Add Note
                        </button>
                      </div>

                      <button
                        onClick={() => setExpandedAudit((prev) => ({ ...prev, [t.id]: !prev[t.id] }))}
                        className="text-volt-600 font-semibold hover:underline"
                      >
                        {expandedAudit[t.id] ? "Hide" : "Show"} Audit Log ({t.events?.length || 0})
                      </button>
                    </div>

                    {expandedAudit[t.id] && t.events && (
                      <div className="bg-slate-900 text-slate-200 rounded-xl p-3 text-xs space-y-1.5">
                        {t.events.map((ev) => (
                          <div key={ev.id} className="flex items-start justify-between gap-2 border-b border-slate-800 pb-1 last:border-none last:pb-0">
                            <div>
                              <span className="text-emerald-400 font-mono">[{ev.event_type}]</span>{" "}
                              <span>{ev.note}</span>
                            </div>
                            <span className="text-slate-400 shrink-0">{ev.actor}</span>
                          </div>
                        ))}
                      </div>
                    )}
                  </div>
                ))}
              </div>
            </div>
          )}
        </div>
      </main>

      <TranscriptModal
        detail={selectedDetail}
        onClose={() => setSelectedDetail(null)}
        onReplySent={() => {}}
        sendReply={handleAdminReply}
      />
    </div>
  );
}

function KpiCard({
  icon,
  label,
  value,
  sub,
}: {
  icon: React.ReactNode;
  label: string;
  value: string | number;
  sub?: string;
}) {
  return (
    <div className="bg-white border border-slate-200 rounded-xl p-4 shadow-sm">
      <div className="flex items-center justify-between text-xs text-slate-500 font-medium">
        <span>{label}</span>
        {icon}
      </div>
      <div className="text-2xl font-bold text-slate-900 mt-1">{value}</div>
      {sub && <div className="text-[11px] text-slate-500 mt-0.5">{sub}</div>}
    </div>
  );
}
