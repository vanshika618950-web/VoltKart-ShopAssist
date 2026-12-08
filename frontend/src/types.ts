export interface Customer {
  id: number;
  name: string;
  email: string;
  phone: string;
  address: string;
  tier: string;
  created_at: string;
}

export interface DemoCustomerOption {
  id: number;
  name: string;
  email: string;
  tier: string;
  sample_order_id: number | null;
}

export interface OrderItem {
  product_id: number;
  product_name: string;
  qty: number;
  unit_price: number;
  subtotal: number;
}

export interface Order {
  order_id: number;
  customer_id: number;
  status: string;
  total: number;
  placed_at: string | null;
  eta: string | null;
  delivered_at: string | null;
  tracking_no: string | null;
  high_value: boolean;
  items: OrderItem[];
}

export interface Product {
  product_id: number;
  name: string;
  category: string;
  price: number;
  stock: number;
  in_stock: boolean;
  specs: Record<string, string | number | boolean>;
  warranty_months: number;
}

export interface TicketEvent {
  id: number;
  event_type: string;
  note: string;
  actor: string;
  created_at: string;
}

export interface Ticket {
  id: number;
  customer_id?: number;
  customer_name?: string;
  customer_email?: string;
  conversation_id?: number | null;
  category: string;
  priority: string;
  status: string;
  subject: string;
  description: string;
  assigned_to?: string | null;
  created_at: string;
  updated_at: string;
  events?: TicketEvent[];
}

export interface ToolCallTrace {
  tool_name: string;
  arguments: Record<string, unknown>;
  result: Record<string, unknown>;
}

export interface RichCard {
  type: "order" | "products" | "ticket" | "escalation";
  data: unknown;
}

export interface ChatMessage {
  id?: number;
  role: "customer" | "agent" | "tool" | "human";
  content: string;
  tool_name?: string | null;
  tool_payload?: Record<string, unknown> | null;
  tool_calls?: ToolCallTrace[];
  rich_cards?: RichCard[];
  created_at?: string;
}

export interface ConversationSummaryItem {
  id: number;
  status: string;
  resolution_type: string | null;
  summary: string | null;
  started_at: string;
  closed_at: string | null;
  preview: string;
}

export interface AdminMetrics {
  kpis: {
    total_queries: number;
    resolved_by_ai: number;
    pct_resolved_by_ai: number;
    escalated: number;
    unresolved: number;
    active: number;
    avg_resolution_minutes: number;
    open_tickets: number;
  };
  queries_by_category: { category: string; raw_category: string; count: number }[];
  trend_over_time: { date: string; resolved: number; escalated: number; unresolved: number }[];
}
