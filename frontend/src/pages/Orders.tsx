// Order confirmation, order status lookup, order history and order detail.
import { useState, type FormEvent, type ReactNode } from "react";
import { Link, Navigate, useLocation, useNavigate, useParams } from "react-router-dom";
import { ApiError } from "../api/client";
import { orders } from "../api/endpoints";
import type { OrderDetail as Order, OrderSummary } from "../api/types";
import { EmptyState, ErrorState, Notice, Skeleton, TableSkeleton, errorText } from "../components/Feedback";
import { OrderStatusLabel } from "../components/Status";
import { DELIVERY_LABEL, LINE_STATUS_LABEL } from "../lib/catalogue";
import { date, dateTime, money, num } from "../lib/format";
import { useApi } from "../lib/useApi";
import { useAuth } from "../state/auth";

function RequireCustomer({ children, next }: { children: ReactNode; next: string }) {
  const { session, ready } = useAuth();
  if (!ready) return <div className="wrap" style={{ paddingTop: 48 }}><Skeleton style={{ height: 56, width: "40%" }} /><TableSkeleton rows={3} cols={5} /></div>;
  if (session.kind !== "customer") return <Navigate to={`/sign-in?next=${encodeURIComponent(next)}`} replace />;
  return <>{children}</>;
}

// ---------------------------------------------------------------- confirmation
export function Confirmation() {
  const { orderNo = "" } = useParams();
  const location = useLocation();
  const passed = (location.state as { order?: Order } | null)?.order;
  const fetched = useApi((signal) => (passed ? Promise.resolve(passed) : orders.get(orderNo, signal)), [orderNo]);
  const order = fetched.data;

  return (
    <RequireCustomer next={location.pathname}>
      <div className="wrap narrow confirm">
        {fetched.error ? (
          <ErrorState error={fetched.error} onRetry={fetched.reload} />
        ) : !order ? (
          <Skeleton style={{ height: 320, marginTop: 48 }} />
        ) : (
          <>
            <p className="eyebrow" style={{ marginTop: 48 }}>Order placed</p>
            <h1>Thanks, order <span className="mono" style={{ textTransform: "none" }}>{order.order_no}</span></h1>
            <p className="confirm-lead">
              Payment of <span className="mono">{money(order.total)}</span> taken. We have emailed your confirmation.
              {order.promised_date ? <> Expected by <strong>{date(order.promised_date)}</strong>.</> : null}
            </p>
            <div className="confirm-status">
              <span className="small muted">Status</span>
              <OrderStatusLabel status={order.status} />
            </div>
            {order.lines.some((l) => l.status === "BACK_ORDERED") ? (
              <Notice tone="warn" title="Part of this order is back-ordered">
                Back-ordered lines ship when stock arrives. We email you when they leave the warehouse.
              </Notice>
            ) : null}
            <OrderLines order={order} />
            <OrderTotals order={order} />
            <div className="confirm-actions">
              <Link to={`/account/orders/${order.order_no}`} className="btn">Track order</Link>
              <Link to="/" className="btn btn-outline">Continue shopping</Link>
            </div>
          </>
        )}
      </div>
    </RequireCustomer>
  );
}

// ---------------------------------------------------------------- status lookup
export function TrackOrder() {
  const { session } = useAuth();
  const navigate = useNavigate();
  const [orderNo, setOrderNo] = useState("");
  const [error, setError] = useState<string>();
  const [busy, setBusy] = useState(false);

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    const no = orderNo.trim();
    if (!/^\d+$/.test(no)) {
      setError("Order numbers are digits only, for example 100002.");
      return;
    }
    setBusy(true);
    setError(undefined);
    try {
      await orders.get(no);
      navigate(`/account/orders/${no}`);
    } catch (err) {
      setError(err instanceof ApiError && err.status === 404 ? `No order ${no} on this account. Check the number on your confirmation email.` : errorText(err));
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="wrap narrow" style={{ paddingTop: 48 }}>
      <h1>Order status</h1>
      <p className="muted" style={{ margin: "16px 0 32px" }}>Enter the order number from your confirmation email.</p>
      {session.kind !== "customer" ? (
        <Notice title="Sign in to check an order">
          Order status is shown on your account.{" "}
          <Link to="/sign-in?next=/track" className="text-link">Sign in</Link>
        </Notice>
      ) : (
        <form onSubmit={submit} className="track-form" noValidate>
          <div className="field">
            <label htmlFor="track-no">Order number</label>
            <input id="track-no" className="input mono" inputMode="numeric" value={orderNo} onChange={(e) => setOrderNo(e.target.value)} aria-invalid={!!error} aria-describedby={error ? "track-error" : undefined} placeholder="100002" />
            {error ? <span id="track-error" className="field-error">{error}</span> : null}
          </div>
          <button type="submit" className="btn" disabled={busy}>{busy ? "Checking" : "Track order"}</button>
        </form>
      )}
      {session.kind === "customer" ? (
        <p className="small" style={{ marginTop: 32 }}><Link to="/account/orders" className="text-link">See all your orders</Link></p>
      ) : null}
    </div>
  );
}

// ---------------------------------------------------------------- history
export function MyOrders() {
  const { session, signOut } = useAuth();
  const list = useApi((signal) => orders.list(signal), []);
  const customer = session.kind === "customer" ? session.customer : undefined;

  return (
    <RequireCustomer next="/account/orders">
      <div className="wrap">
        <div className="page-head">
          <div>
            <p className="eyebrow">Your account</p>
            <h1>Orders</h1>
          </div>
          <div className="account-meta small">
            <span>{customer?.name}</span>
            <span className="muted">{customer?.email}</span>
            <button type="button" className="text-link" onClick={signOut}>Sign out</button>
          </div>
        </div>
        {list.error ? (
          <ErrorState error={list.error} onRetry={list.reload} title="Orders did not load" />
        ) : list.loading || !list.data ? (
          <TableSkeleton rows={4} cols={5} />
        ) : list.data.length === 0 ? (
          <EmptyState title="No orders yet" action={<Link to="/search" className="btn">Browse parts</Link>}>
            Orders you place show here with their status and tracking.
          </EmptyState>
        ) : (
          <OrdersTable rows={list.data} />
        )}
      </div>
    </RequireCustomer>
  );
}

function OrdersTable({ rows }: { rows: OrderSummary[] }) {
  return (
    <div className="table-wrap">
      <table className="table">
        <caption className="visually-hidden">Your orders, newest first</caption>
        <thead>
          <tr>
            <th scope="col">Order</th>
            <th scope="col">Placed</th>
            <th scope="col">Status</th>
            <th scope="col" className="num">Items</th>
            <th scope="col" className="num">Total</th>
            <th scope="col"><span className="visually-hidden">Details</span></th>
          </tr>
        </thead>
        <tbody>
          {rows.map((o) => (
            <tr key={o.order_no}>
              <td className="mono" style={{ fontWeight: 600 }}><Link to={`/account/orders/${o.order_no}`}>{o.order_no}</Link></td>
              <td>{date(o.placed_at)}</td>
              <td><OrderStatusLabel status={o.status} />{o.is_late ? <span className="small stock-low"> · Late</span> : null}</td>
              <td className="num">{num(o.lines.reduce((n, l) => n + l.qty, 0))}</td>
              <td className="num">{money(o.total)}</td>
              <td><Link to={`/account/orders/${o.order_no}`} className="text-link small">View order</Link></td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

// ---------------------------------------------------------------- detail
const CANCELLABLE = new Set(["PAID", "PICKING", "PACKED", "PARTLY_DESPATCHED"]);

export function OrderDetailPage() {
  const { orderNo = "" } = useParams();
  const result = useApi((signal) => orders.get(orderNo, signal), [orderNo]);
  const [override, setOverride] = useState<Order>();
  const [confirming, setConfirming] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string>();
  const order = override ?? result.data;

  const cancel = async () => {
    setBusy(true);
    setError(undefined);
    try {
      const res = await orders.cancel(orderNo);
      setOverride(res.order);
      setConfirming(false);
    } catch (err) {
      setError(errorText(err));
    } finally {
      setBusy(false);
    }
  };

  return (
    <RequireCustomer next={`/account/orders/${orderNo}`}>
      <div className="wrap">
        <nav className="crumbs" aria-label="Breadcrumb">
          <Link to="/account/orders">Orders</Link><span aria-hidden="true">/</span><span aria-current="page" className="mono">{orderNo}</span>
        </nav>
        {result.error ? (
          <ErrorState error={result.error} onRetry={result.reload} title={result.error instanceof ApiError && result.error.status === 404 ? "Order not found" : "Order did not load"} />
        ) : !order ? (
          <div><Skeleton style={{ height: 56, width: "40%" }} /><TableSkeleton rows={3} cols={5} /></div>
        ) : (
          <div className="order-detail">
            <div className="page-head">
              <div>
                <h1>Order <span className="mono" style={{ textTransform: "none" }}>{order.order_no}</span></h1>
                <p className="muted small" style={{ marginTop: 8 }}>Placed {dateTime(order.placed_at)}{order.channel === "IN_STORE" ? " · Trade counter" : ""}</p>
              </div>
              <div className="order-status-big">
                <OrderStatusLabel status={order.status} />
                {order.promised_date && order.status !== "DELIVERED" && order.status !== "CANCELLED" ? (
                  <span className="small muted">Expected by {date(order.promised_date)}{order.is_late ? " · Running late" : ""}</span>
                ) : null}
              </div>
            </div>

            <StatusTrack status={order.status} />

            <div className="order-grid">
              <section aria-labelledby="lines-title">
                <h2 id="lines-title" className="h-small">Items</h2>
                <OrderLines order={order} withStatus />
              </section>
              <aside>
                <section aria-labelledby="ship-title" className="order-box">
                  <h2 id="ship-title" className="h-small">Delivery</h2>
                  <p className="small">{order.delivery_method ? `${DELIVERY_LABEL[order.delivery_method]} delivery` : "Collected in store"}</p>
                  {order.ship_to ? <p className="small muted" style={{ whiteSpace: "pre-line" }}>{order.ship_to}</p> : null}
                  {order.parcels.filter((p) => p.tracking_no).map((p) => (
                    <p key={p.id} className="small">{p.courier} <span className="mono">{p.tracking_no}</span></p>
                  ))}
                </section>
                <section aria-labelledby="pay-title" className="order-box">
                  <h2 id="pay-title" className="h-small">Payment</h2>
                  <OrderTotals order={order} />
                  {order.payment && Number(order.payment.refunded) > 0 ? (
                    <p className="small" style={{ marginTop: 8 }}>Refunded <span className="mono">{money(order.payment.refunded)}</span></p>
                  ) : null}
                </section>
                {CANCELLABLE.has(order.status) ? (
                  <section className="order-box">
                    {confirming ? (
                      <>
                        <p className="small">Cancel every line that has not shipped? You are refunded for those lines.</p>
                        <div style={{ display: "flex", gap: 8, marginTop: 12 }}>
                          <button type="button" className="btn btn-sm" onClick={cancel} disabled={busy}>{busy ? "Cancelling" : "Cancel order"}</button>
                          <button type="button" className="btn btn-sm btn-outline" onClick={() => setConfirming(false)}>Keep order</button>
                        </div>
                      </>
                    ) : (
                      <button type="button" className="text-link small" onClick={() => setConfirming(true)}>Cancel this order</button>
                    )}
                    {error ? <p className="field-error" role="alert">{error}</p> : null}
                  </section>
                ) : null}
              </aside>
            </div>

            {order.history.length ? (
              <section className="section" style={{ marginTop: 64 }} aria-labelledby="hist-title">
                <h2 id="hist-title" className="h-small">History</h2>
                <ol className="history">
                  {[...order.history].reverse().map((h, i) => (
                    <li key={i}>
                      <span className="mono small muted">{dateTime(h.at)}</span>
                      <span className="small">{historyText(h.subject, h.to)}{h.note ? <span className="muted"> · {h.note}</span> : null}</span>
                    </li>
                  ))}
                </ol>
              </section>
            ) : null}
          </div>
        )}
      </div>
    </RequireCustomer>
  );
}

const ORDER_EVENT: Record<string, string> = {
  PENDING_PAYMENT: "Order placed",
  PAID: "Payment received",
  PICKING: "Picking started",
  PACKED: "Packed",
  PARTLY_DESPATCHED: "Part shipped",
  DESPATCHED: "Shipped",
  DELIVERED: "Delivered",
  CANCELLED: "Cancelled",
};

function historyText(subject: string, to: string): string {
  if (subject === "order") return ORDER_EVENT[to] ?? to;
  const label = LINE_STATUS_LABEL[to] ?? to.replace(/_/g, " ").toLowerCase();
  return `${subject.charAt(0).toUpperCase()}${subject.slice(1)}: ${label}`;
}

const TRACK_STEPS = [
  { label: "Placed", done: ["PENDING_PAYMENT", "PAID", "PICKING", "PACKED", "PARTLY_DESPATCHED", "DESPATCHED", "DELIVERED"] },
  { label: "Processing", done: ["PAID", "PICKING", "PACKED", "PARTLY_DESPATCHED", "DESPATCHED", "DELIVERED"] },
  { label: "Shipped", done: ["PARTLY_DESPATCHED", "DESPATCHED", "DELIVERED"] },
  { label: "Delivered", done: ["DELIVERED"] },
];

function StatusTrack({ status }: { status: Order["status"] }) {
  if (status === "CANCELLED") return null;
  return (
    <ol className="status-track" aria-label="Order progress">
      {TRACK_STEPS.map((s) => {
        const done = s.done.includes(status);
        return (
          <li key={s.label} className={done ? "is-done" : undefined}>
            <span className="small">{s.label}</span>
            <span className="visually-hidden">{done ? " (done)" : " (to come)"}</span>
          </li>
        );
      })}
    </ol>
  );
}

function OrderLines({ order, withStatus }: { order: Order; withStatus?: boolean }) {
  return (
    <div className="table-wrap">
      <table className="table">
        <caption className="visually-hidden">Items in order {order.order_no}</caption>
        <thead>
          <tr>
            <th scope="col">Part</th>
            <th scope="col" className="num">Qty</th>
            <th scope="col" className="num">Unit</th>
            <th scope="col" className="num">Total</th>
            {withStatus ? <th scope="col">Status</th> : null}
          </tr>
        </thead>
        <tbody>
          {order.lines.map((l) => (
            <tr key={l.line_no}>
              <td>
                <Link to={`/p/${encodeURIComponent(l.sku_code)}`} className="mono" style={{ fontWeight: 600 }}>{l.sku_code}</Link>
                <br />
                <span className="small muted">{l.sku_name}</span>
              </td>
              <td className="num">{num(l.qty)}</td>
              <td className="num">{money(l.unit_price)}</td>
              <td className="num">{money(l.line_total)}</td>
              {withStatus ? (
                <td className="small">
                  {LINE_STATUS_LABEL[l.status] ?? l.status}
                  {l.tracking_no ? <><br /><span className="mono muted">{l.courier} {l.tracking_no}</span></> : null}
                </td>
              ) : null}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function OrderTotals({ order }: { order: Order }) {
  return (
    <dl className="totals">
      <div><dt>Subtotal</dt><dd className="mono">{money(order.subtotal)}</dd></div>
      <div><dt>Delivery</dt><dd className="mono">{money(order.delivery_charge)}</dd></div>
      <div><dt>GST</dt><dd className="mono">{money(order.gst)}</dd></div>
      <div className="total"><dt>Total</dt><dd className="mono">{money(order.total)}</dd></div>
    </dl>
  );
}
