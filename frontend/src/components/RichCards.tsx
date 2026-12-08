import { AlertTriangle, CheckCircle2, Package, ShieldCheck, Ticket as TicketIcon, Truck } from "lucide-react";
import { Order, Product, RichCard } from "../types";

const statusColors: Record<string, string> = {
  placed: "bg-sky-100 text-sky-800 border-sky-200",
  packed: "bg-indigo-100 text-indigo-800 border-indigo-200",
  shipped: "bg-amber-100 text-amber-800 border-amber-200",
  out_for_delivery: "bg-orange-100 text-orange-800 border-orange-200",
  delivered: "bg-emerald-100 text-emerald-800 border-emerald-200",
  cancelled: "bg-slate-200 text-slate-700 border-slate-300",
  returned: "bg-purple-100 text-purple-800 border-purple-200",
  open: "bg-blue-100 text-blue-800 border-blue-200",
  in_progress: "bg-amber-100 text-amber-800 border-amber-200",
  resolved: "bg-emerald-100 text-emerald-800 border-emerald-200",
  escalated: "bg-rose-100 text-rose-800 border-rose-200",
};

export function StatusPill({ status }: { status: string }) {
  const cls = statusColors[status] || "bg-slate-100 text-slate-700 border-slate-200";
  return (
    <span className={`inline-flex items-center px-2 py-0.5 text-xs font-medium rounded-full border ${cls}`}>
      {status.replace(/_/g, " ")}
    </span>
  );
}

export function OrderStatusCard({ order }: { order: Order }) {
  return (
    <div className="bg-white border border-slate-200 rounded-xl p-3.5 shadow-sm max-w-md">
      <div className="flex items-center justify-between gap-2 mb-2">
        <div className="flex items-center gap-2 font-semibold text-slate-900 text-sm">
          <Truck className="w-4 h-4 text-volt-600" />
          <span>Order #{order.order_id}</span>
          {order.high_value && (
            <span className="text-[10px] font-semibold uppercase tracking-wide px-1.5 py-0.5 rounded bg-amber-50 text-amber-700 border border-amber-200">
              High Value
            </span>
          )}
        </div>
        <StatusPill status={order.status} />
      </div>
      <div className="text-xs text-slate-600 space-y-1">
        <div className="flex justify-between">
          <span>Total:</span>
          <span className="font-semibold text-slate-900">${order.total.toLocaleString("en-US", { minimumFractionDigits: 2 })}</span>
        </div>
        {order.tracking_no && (
          <div className="flex justify-between">
            <span>Tracking:</span>
            <code className="bg-slate-100 px-1.5 py-0.5 rounded text-slate-800">{order.tracking_no}</code>
          </div>
        )}
        {order.delivered_at ? (
          <div className="flex justify-between">
            <span>Delivered:</span>
            <span>{order.delivered_at.slice(0, 10)}</span>
          </div>
        ) : order.eta ? (
          <div className="flex justify-between">
            <span>Est. Delivery:</span>
            <span>{order.eta.slice(0, 10)}</span>
          </div>
        ) : null}
      </div>
      {order.items?.length > 0 && (
        <div className="mt-2.5 pt-2 border-t border-slate-100 space-y-1">
          {order.items.map((it) => (
            <div key={it.product_id} className="flex justify-between text-xs text-slate-700">
              <span>{it.qty}x {it.product_name}</span>
              <span>${it.subtotal.toFixed(2)}</span>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}

export function ProductCardsGrid({ products }: { products: Product[] }) {
  return (
    <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5 max-w-xl">
      {products.map((p) => (
        <div key={p.product_id} className="bg-white border border-slate-200 rounded-xl p-3 shadow-sm flex flex-col justify-between">
          <div>
            <div className="flex items-start justify-between gap-2">
              <div className="flex items-center gap-1.5 font-semibold text-sm text-slate-900">
                <Package className="w-4 h-4 text-volt-600 shrink-0" />
                <span>{p.name}</span>
              </div>
              <span className="font-bold text-sm text-volt-700">${p.price.toLocaleString()}</span>
            </div>
            <div className="mt-1.5 flex flex-wrap gap-1">
              <span className={`text-[11px] px-2 py-0.5 rounded-full font-medium ${p.in_stock ? "bg-emerald-50 text-emerald-700" : "bg-rose-50 text-rose-700"}`}>
                {p.in_stock ? `In stock (${p.stock})` : "Out of stock"}
              </span>
              <span className="text-[11px] px-2 py-0.5 rounded-full bg-slate-100 text-slate-700 inline-flex items-center gap-1">
                <ShieldCheck className="w-3 h-3" /> {p.warranty_months}m warranty
              </span>
            </div>
            <div className="mt-2 flex flex-wrap gap-1">
              {Object.entries(p.specs || {}).slice(0, 3).map(([k, v]) => (
                <span key={k} className="text-[10px] bg-slate-50 border border-slate-200 rounded px-1.5 py-0.5 text-slate-600">
                  {k}: {String(v)}
                </span>
              ))}
            </div>
          </div>
        </div>
      ))}
    </div>
  );
}

export function TicketConfirmationCard({ ticket }: { ticket: any }) {
  return (
    <div className="bg-blue-50/70 border border-blue-200 rounded-xl p-3 max-w-md">
      <div className="flex items-center justify-between gap-2">
        <div className="flex items-center gap-2 text-sm font-semibold text-blue-950">
          <TicketIcon className="w-4 h-4 text-blue-600" />
          <span>Ticket #{ticket.id}</span>
        </div>
        <StatusPill status={ticket.status || "open"} />
      </div>
      <p className="text-xs text-blue-900 mt-1 font-medium">{ticket.subject}</p>
      {ticket.priority && (
        <p className="text-[11px] text-blue-700 mt-0.5">Priority: {ticket.priority}</p>
      )}
    </div>
  );
}

export function EscalationHandoffCard({ data }: { data: any }) {
  return (
    <div className="bg-rose-50 border border-rose-200 rounded-xl p-3.5 max-w-md">
      <div className="flex items-center gap-2 text-rose-900 font-semibold text-sm">
        <AlertTriangle className="w-4 h-4 text-rose-600" />
        <span>Escalated to Human Support — Ticket #{data.ticket_id}</span>
      </div>
      <p className="text-xs text-rose-800 mt-1">
        Priority: <strong className="uppercase">{data.priority}</strong>
        {data.triggers?.length ? ` · Triggers: ${data.triggers.join(", ")}` : ""}
      </p>
      {data.recommended_next_action && (
        <p className="text-xs text-rose-700 mt-1 flex items-start gap-1">
          <CheckCircle2 className="w-3.5 h-3.5 mt-0.5 shrink-0" />
          <span>{data.recommended_next_action}</span>
        </p>
      )}
    </div>
  );
}

export function RichCardRenderer({ card }: { card: RichCard }) {
  if (card.type === "order") {
    return <OrderStatusCard order={card.data as Order} />;
  }
  if (card.type === "products") {
    return <ProductCardsGrid products={card.data as Product[]} />;
  }
  if (card.type === "ticket") {
    return <TicketConfirmationCard ticket={card.data} />;
  }
  if (card.type === "escalation") {
    return <EscalationHandoffCard data={card.data} />;
  }
  return null;
}
