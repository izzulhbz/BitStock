import type { OrderStatus } from "../api/types";
import { orderStatus, stockState, stockText } from "../lib/catalogue";

export function StockStatus({ available, extra }: { available: number; extra?: string }) {
  const state = stockState(available);
  const text = stockText(available);
  return (
    <span className={`dot-line stock-${state}`}>
      <span>
        {text}
        {extra && state !== "out" ? <span className="muted"> · {extra}</span> : null}
      </span>
    </span>
  );
}

export function OrderStatusLabel({ status }: { status: OrderStatus }) {
  const { label, tone } = orderStatus(status);
  return <span className={`dot-line status-${tone}`}>{label}</span>;
}

export function Badge({ children, tone }: { children: string; tone?: "solid" | "accent" | "muted" }) {
  return <span className={`badge${tone ? ` badge-${tone}` : ""}`}>{children}</span>;
}
