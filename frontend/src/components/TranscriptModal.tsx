import { useState } from "react";
import { Bot, Send, User, Wrench, X, UserCheck } from "lucide-react";
import { StatusPill } from "./RichCards";

interface TranscriptModalProps {
  detail: any;
  onClose: () => void;
  onReplySent: () => void;
  sendReply: (convId: number, content: string, resolve: boolean) => Promise<void>;
}

export function TranscriptModal({ detail, onClose, onReplySent, sendReply }: TranscriptModalProps) {
  const [replyText, setReplyText] = useState("");
  const [resolveAfter, setResolveAfter] = useState(false);
  const [sending, setSending] = useState(false);

  if (!detail) return null;
  const { conversation, customer, orders, handoff_summary, messages, tickets } = detail;

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!replyText.trim()) return;
    setSending(true);
    try {
      await sendReply(conversation.id, replyText.trim(), resolveAfter);
      setReplyText("");
      onReplySent();
    } finally {
      setSending(false);
    }
  };

  return (
    <div className="fixed inset-0 z-50 bg-slate-900/50 backdrop-blur-sm flex items-center justify-center p-4">
      <div className="bg-white rounded-2xl shadow-2xl w-full max-w-4xl max-h-[90vh] flex flex-col overflow-hidden">
        <div className="px-5 py-4 border-b border-slate-200 flex items-center justify-between bg-slate-50">
          <div>
            <div className="flex items-center gap-2">
              <h2 className="font-bold text-slate-900">Conversation #{conversation.id}</h2>
              <StatusPill status={conversation.status} />
            </div>
            {customer && (
              <p className="text-xs text-slate-600 mt-0.5">
                {customer.name} ({customer.email}) · Tier: <span className="uppercase font-semibold">{customer.tier}</span> · {customer.phone}
              </p>
            )}
          </div>
          <button onClick={onClose} className="p-1.5 rounded-lg hover:bg-slate-200 text-slate-600">
            <X className="w-5 h-5" />
          </button>
        </div>

        <div className="flex-1 overflow-y-auto p-5 grid grid-cols-1 lg:grid-cols-3 gap-5">
          {/* Left 2 cols: full transcript + tool payloads */}
          <div className="lg:col-span-2 space-y-3">
            <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-500">Full Transcript & Tool Calls</h3>
            {messages.map((m: any) => {
              if (m.role === "tool") {
                return (
                  <div key={m.id} className="bg-slate-900 text-slate-100 rounded-lg p-3 text-xs font-mono">
                    <div className="flex items-center gap-1.5 text-amber-300 font-semibold mb-1">
                      <Wrench className="w-3.5 h-3.5" />
                      <span>TOOL: {m.tool_name}</span>
                    </div>
                    <pre className="whitespace-pre-wrap text-[11px] text-slate-300 overflow-x-auto">
                      {JSON.stringify(m.tool_payload, null, 2)}
                    </pre>
                  </div>
                );
              }
              const isCust = m.role === "customer";
              const isHuman = m.role === "human";
              return (
                <div
                  key={m.id}
                  className={`p-3 rounded-xl text-sm ${
                    isCust
                      ? "bg-volt-50 border border-volt-100 text-slate-900"
                      : isHuman
                      ? "bg-emerald-50 border border-emerald-200 text-emerald-950"
                      : "bg-slate-100 border border-slate-200 text-slate-900"
                  }`}
                >
                  <div className="flex items-center gap-1.5 text-xs font-semibold mb-1 text-slate-600">
                    {isCust ? <User className="w-3.5 h-3.5" /> : isHuman ? <UserCheck className="w-3.5 h-3.5 text-emerald-700" /> : <Bot className="w-3.5 h-3.5 text-volt-600" />}
                    <span className="uppercase">{m.role}</span>
                  </div>
                  <p className="whitespace-pre-wrap">{m.content}</p>
                </div>
              );
            })}
          </div>

          {/* Right col: Handoff summary, orders, tickets */}
          <div className="space-y-4">
            {handoff_summary && (
              <div className="bg-rose-50 border border-rose-200 rounded-xl p-3.5 text-xs space-y-1.5">
                <h4 className="font-bold text-rose-900">Handoff Summary</h4>
                {handoff_summary.triggers && (
                  <p><span className="font-semibold">Triggers:</span> {handoff_summary.triggers.join(", ")}</p>
                )}
                {handoff_summary.sentiment_score !== undefined && (
                  <p><span className="font-semibold">Sentiment:</span> {handoff_summary.sentiment_score}</p>
                )}
                {handoff_summary.recommended_next_action && (
                  <p><span className="font-semibold">Next Action:</span> {handoff_summary.recommended_next_action}</p>
                )}
              </div>
            )}

            <div className="bg-slate-50 border border-slate-200 rounded-xl p-3.5 text-xs space-y-2">
              <h4 className="font-bold text-slate-900">Customer Orders</h4>
              {orders?.length ? (
                orders.map((o: any) => (
                  <div key={o.order_id} className="flex justify-between items-center py-1 border-b border-slate-200 last:border-none">
                    <div>
                      <span className="font-semibold">#{o.order_id}</span> · ${o.total}
                    </div>
                    <StatusPill status={o.status} />
                  </div>
                ))
              ) : (
                <p className="text-slate-500">No orders.</p>
              )}
            </div>

            {tickets?.length > 0 && (
              <div className="bg-slate-50 border border-slate-200 rounded-xl p-3.5 text-xs space-y-2">
                <h4 className="font-bold text-slate-900">Linked Tickets</h4>
                {tickets.map((t: any) => (
                  <div key={t.id} className="space-y-1">
                    <div className="flex justify-between">
                      <span className="font-semibold">#{t.id} {t.subject}</span>
                      <StatusPill status={t.status} />
                    </div>
                    <p className="text-slate-600">{t.description}</p>
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>

        {/* Take over / Reply as human */}
        <form onSubmit={handleSubmit} className="p-4 border-t border-slate-200 bg-slate-50 space-y-2">
          <div className="flex items-center justify-between">
            <label className="text-xs font-semibold text-slate-700">Take Over / Reply as Human Specialist</label>
            <label className="inline-flex items-center gap-1.5 text-xs text-slate-700 cursor-pointer">
              <input
                type="checkbox"
                checked={resolveAfter}
                onChange={(e) => setResolveAfter(e.target.checked)}
                className="rounded border-slate-300"
              />
              Mark conversation & ticket resolved
            </label>
          </div>
          <div className="flex gap-2">
            <input
              type="text"
              value={replyText}
              onChange={(e) => setReplyText(e.target.value)}
              placeholder="Write a human specialist response to the customer..."
              className="flex-1 rounded-lg border border-slate-300 px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-volt-500"
            />
            <button
              type="submit"
              disabled={sending || !replyText.trim()}
              className="inline-flex items-center gap-1.5 px-4 py-2 rounded-lg bg-emerald-600 text-white text-sm font-medium hover:bg-emerald-700 disabled:opacity-50"
            >
              <Send className="w-4 h-4" />
              {sending ? "Sending..." : "Reply as Human"}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}
