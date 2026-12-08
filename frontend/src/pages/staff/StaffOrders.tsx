// Every order, for any staff role: search, filters and a read-only order view with
// customer, delivery, payment, parcels and history.
import { useMemo, useState, type FormEvent } from "react";
import { Link, useParams, useSearchParams } from "react-router-dom";
import { ApiError } from "../../api/client";
import { fulfilment, orders } from "../../api/endpoints";
import type { OrderStatus, OrderSummary } from "../../api/types";
import { EmptyState, ErrorState, Skeleton, TableSkeleton } from "../../components/Feedback";
import { SortIcon } from "../../components/Icons";
import { DELIVERY_LABEL, orderStatus } from "../../lib/catalogue";
import { date, dateTime, money, num } from "../../lib/format";
import { useApi } from "../../lib/useApi";
import { OrderLines, OrderTotals, StatusTrack, historyText } from "../Orders";
import { FulfilmentPanel } from "./Fulfilment";

// Staff see the exact stage, not the customer's grouped "Processing".
const STAGE: Record<OrderStatus, string> = {
  PENDING_PAYMENT: "Awaiting payment",
  PAID: "Paid",
  PICKING: "Picking",
  PACKED: "Packed",
  PARTLY_DESPATCHED: "Partly shipped",
  DESPATCHED: "Shipped",
  DELIVERED: "Delivered",
  CANCELLED: "Cancelled",
};
const FILTERABLE: OrderStatus[] = ["PAID", "PICKING", "PACKED", "PARTLY_DESPATCHED", "DESPATCHED", "DELIVERED", "CANCELLED"];
const LIMIT = 200; // the API returns the newest 200

type SortKey = "placed" | "total" | "customer";

function Stage({ status }: { status: OrderStatus }) {
  return <span className={`dot-line status-${orderStatus(status).tone}`}>{STAGE[status]}</span>;
}

export default function StaffOrders() {
  const [params, setParams] = useSearchParams();
  const status = (params.get("status") ?? "") as OrderStatus | "";
  const [q, setQ] = useState(params.get("q") ?? "");
  const search = params.get("q") ?? "";
  const [channel, setChannel] = useState<"" | "ONLINE" | "IN_STORE">("");
  const [lateOnly, setLateOnly] = useState(false);
  const [sort, setSort] = useState<{ key: SortKey; dir: 1 | -1 }>({ key: "placed", dir: -1 });

  const list = useApi((signal) => orders.list(signal, { status: status || undefined }), [status]);

  const update = (next: Record<string, string>) => {
    const merged = { ...Object.fromEntries(params), ...next };
    setParams(Object.fromEntries(Object.entries(merged).filter(([, v]) => v)), { replace: true });
  };

  const rows = useMemo(() => {
    if (!list.data) return undefined;
    const words = search.toLowerCase().split(/\s+/).filter(Boolean);
    const filtered = list.data.filter((o) => {
      if (channel && o.channel !== channel) return false;
      if (lateOnly && !o.is_late) return false;
      const text = `${o.order_no} ${o.customer_id} ${o.customer_name} ${o.lines.map((l) => l.sku_code).join(" ")}`.toLowerCase();
      return words.every((w) => text.includes(w));
    });
    const value = (o: OrderSummary): string | number =>
      sort.key === "total" ? Number(o.total) : sort.key === "customer" ? o.customer_name : o.placed_at;
    return filtered.sort((a, b) => {
      const va = value(a);
      const vb = value(b);
      return (typeof va === "number" ? va - (vb as number) : va.localeCompare(vb as string)) * sort.dir;
    });
  }, [list.data, search, channel, lateOnly, sort]);

  const late = list.data?.filter((o) => o.is_late).length ?? 0;

  const submit = (e: FormEvent) => {
    e.preventDefault();
    update({ q: q.trim() });
  };
  const clear = () => {
    setQ("");
    setChannel("");
    setLateOnly(false);
    setParams({}, { replace: true });
  };

  const head = (key: SortKey, label: string, numeric = false) => (
    <th scope="col" className={numeric ? "num" : undefined} aria-sort={sort.key === key ? (sort.dir === 1 ? "ascending" : "descending") : "none"}>
      <button type="button" className="sort-btn" onClick={() => setSort((s) => ({ key, dir: s.key === key ? (s.dir === 1 ? -1 : 1) : key === "customer" ? 1 : -1 }))}>
        {label}
        <SortIcon dir={sort.key === key ? (sort.dir === 1 ? "asc" : "desc") : null} />
      </button>
    </th>
  );

  return (
    <>
      <div className="page-head">
        <div>
          <h1>Orders</h1>
          <p className="small muted" style={{ marginTop: 8 }}>
            {list.data ? (
              <>
                <span className="mono">{num(list.data.length)}</span> {status ? STAGE[status].toLowerCase() : ""} orders
                {list.data.length >= LIMIT ? " (newest shown)" : ""} · <span className="mono stock-low">{num(late)}</span> running late
              </>
            ) : " "}
          </p>
        </div>
      </div>

      <form className="staff-filters" onSubmit={submit} role="search">
        <div className="field" style={{ flex: "2 1 240px" }}>
          <label htmlFor="so-q">Order, customer or SKU</label>
          <input id="so-q" className="input" value={q} onChange={(e) => setQ(e.target.value)} placeholder="100042 or Tan" />
        </div>
        <div className="field">
          <label htmlFor="so-status">Status</label>
          <select id="so-status" className="select" value={status} onChange={(e) => update({ status: e.target.value })}>
            <option value="">All</option>
            {FILTERABLE.map((s) => <option key={s} value={s}>{STAGE[s]}</option>)}
          </select>
        </div>
        <div className="field">
          <label htmlFor="so-channel">Channel</label>
          <select id="so-channel" className="select" value={channel} onChange={(e) => setChannel(e.target.value as typeof channel)}>
            <option value="">All</option>
            <option value="ONLINE">Online</option>
            <option value="IN_STORE">Trade counter</option>
          </select>
        </div>
        <label className="check" style={{ alignSelf: "center", marginTop: 20 }}>
          <input type="checkbox" checked={lateOnly} onChange={(e) => setLateOnly(e.target.checked)} />
          Late only
        </label>
        <button type="submit" className="btn" style={{ alignSelf: "end" }}>Search</button>
      </form>

      {list.error ? (
        <ErrorState error={list.error} onRetry={list.reload} title="Orders did not load" />
      ) : list.loading || !rows ? (
        <TableSkeleton rows={8} cols={8} />
      ) : rows.length === 0 ? (
        <EmptyState title="No orders match" action={<button type="button" className="btn btn-outline" onClick={clear}>Clear filters</button>}>
          No orders match these filters.
        </EmptyState>
      ) : (
        <div className="table-wrap">
          <table className="table staff-table">
            <caption className="visually-hidden">Orders, newest first. Late orders are marked.</caption>
            <thead>
              <tr>
                <th scope="col">Order</th>
                {head("placed", "Placed")}
                {head("customer", "Customer")}
                <th scope="col">Channel</th>
                <th scope="col" className="num">Items</th>
                {head("total", "Total", true)}
                <th scope="col">Status</th>
                <th scope="col">Due</th>
              </tr>
            </thead>
            <tbody>
              {rows.map((o) => {
                const backOrdered = o.lines.some((l) => l.status === "BACK_ORDERED");
                return (
                  <tr key={o.order_no} className={o.is_late ? "is-low" : undefined}>
                    <td className="mono" style={{ fontWeight: 600 }}><Link to={`/staff/orders/${o.order_no}`} className="text-link">{o.order_no}</Link></td>
                    <td className="small">{dateTime(o.placed_at)}</td>
                    <td>
                      {o.customer_name}
                      <span className="mono small muted" style={{ display: "block" }}>{o.customer_id}</span>
                    </td>
                    <td className="small">{o.channel === "IN_STORE" ? "Trade counter" : o.delivery_method ? `Online · ${DELIVERY_LABEL[o.delivery_method]}` : "Online"}</td>
                    <td className="num">{num(o.lines.reduce((n, l) => n + l.qty, 0))}</td>
                    <td className="num">{money(o.total)}</td>
                    <td>
                      <Stage status={o.status} />
                      {backOrdered ? <span className="small stock-low" style={{ display: "block" }}>Back-ordered line</span> : null}
                    </td>
                    <td className="small">
                      {o.promised_date && o.status !== "DELIVERED" && o.status !== "CANCELLED" ? date(o.promised_date) : "—"}
                      {o.is_late ? <span className="stock-low" style={{ display: "block", fontWeight: 600 }}>Late</span> : null}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}
    </>
  );
}

// ---------------------------------------------------------------- one order
export function StaffOrderDetail() {
  const { orderNo = "" } = useParams();
  const result = useApi((signal) => orders.get(orderNo, signal), [orderNo]);
  const order = result.data;
  // Only Warehouse Staff and Operations Managers may pick, pack and ship: ask the API rather than guess from roles.
  const warehouse = useApi((signal) => fulfilment.pickQueue(signal), []);

  return (
    <>
      <nav className="crumbs" aria-label="Breadcrumb">
        <Link to="/staff/orders">Orders</Link><span aria-hidden="true">/</span><span aria-current="page" className="mono">{orderNo}</span>
      </nav>
      {result.error ? (
        <ErrorState error={result.error} onRetry={result.reload} title={result.error instanceof ApiError && result.error.status === 404 ? "Order not found" : "Order did not load"} />
      ) : !order ? (
        <div><Skeleton style={{ height: 56, width: "40%" }} /><TableSkeleton rows={3} cols={5} /></div>
      ) : (
        <div className="order-detail">
          <div className="page-head" style={{ paddingTop: 8 }}>
            <div>
              <h1>Order <span className="mono" style={{ textTransform: "none" }}>{order.order_no}</span></h1>
              <p className="muted small" style={{ marginTop: 8 }}>
                Placed {dateTime(order.placed_at)} · {order.channel === "IN_STORE" ? "Trade counter" : "Online"}
                {order.placed_by ? <> · by <span className="mono">{order.placed_by}</span></> : null}
              </p>
            </div>
            <div className="order-status-big">
              <Stage status={order.status} />
              {order.promised_date && order.status !== "DELIVERED" && order.status !== "CANCELLED" ? (
                <span className="small muted">Due {date(order.promised_date)}{order.is_late ? <strong className="stock-low"> · Late</strong> : null}</span>
              ) : null}
            </div>
          </div>

          <StatusTrack status={order.status} />

          {warehouse.data ? <FulfilmentPanel order={order} onChange={result.reload} /> : null}

          <div className="order-grid">
            <section aria-labelledby="lines-title">
              <h2 id="lines-title" className="h-small">Items</h2>
              <OrderLines order={order} withStatus />

              {order.parcels.length ? (
                <>
                  <h2 className="h-small" style={{ marginTop: 40 }}>Parcels</h2>
                  <div className="table-wrap">
                    <table className="table">
                      <caption className="visually-hidden">Parcels for order {order.order_no}</caption>
                      <thead>
                        <tr>
                          <th scope="col">Parcel</th>
                          <th scope="col">Lines</th>
                          <th scope="col">Size</th>
                          <th scope="col">Courier</th>
                          <th scope="col">Status</th>
                        </tr>
                      </thead>
                      <tbody>
                        {order.parcels.map((p) => (
                          <tr key={p.id}>
                            <td className="mono small">{p.id}</td>
                            <td className="mono small">{p.lines.join(", ")}</td>
                            <td className="small">{p.size} · {num(p.weight_g)} g</td>
                            <td className="small">{p.courier ? <>{p.courier} <span className="mono">{p.tracking_no}</span></> : p.booking_error ? <span className="field-error">{p.booking_error}</span> : "Not booked"}</td>
                            <td className="small">{p.status.charAt(0) + p.status.slice(1).toLowerCase().replace(/_/g, " ")}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                </>
              ) : null}
            </section>
            <aside>
              <section aria-labelledby="cust-title" className="order-box">
                <h2 id="cust-title" className="h-small">Customer</h2>
                <p className="small">{order.customer_name}</p>
                <p className="small mono muted">{order.customer_id}</p>
              </section>
              <section aria-labelledby="ship-title" className="order-box">
                <h2 id="ship-title" className="h-small">Delivery</h2>
                <p className="small">{order.delivery_method ? `${DELIVERY_LABEL[order.delivery_method]} delivery` : "Collected at the trade counter"}</p>
                {order.ship_to ? <p className="small muted" style={{ whiteSpace: "pre-line" }}>{order.ship_to}</p> : null}
              </section>
              <section aria-labelledby="pay-title" className="order-box">
                <h2 id="pay-title" className="h-small">Payment</h2>
                <OrderTotals order={order} />
                {order.payment ? (
                  <p className="small muted" style={{ marginTop: 8 }}>
                    Ref <span className="mono">{order.payment.gateway_ref}</span>
                    {Number(order.payment.refunded) > 0 ? <> · Refunded <span className="mono">{money(order.payment.refunded)}</span></> : null}
                  </p>
                ) : <p className="small muted">Not paid</p>}
                {order.returns.length ? <p className="small">Returns <span className="mono">{order.returns.join(", ")}</span></p> : null}
              </section>
            </aside>
          </div>

          {order.history.length ? (
            <section className="section" style={{ marginTop: 64 }} aria-labelledby="hist-title">
              <h2 id="hist-title" className="h-small">History</h2>
              <ol className="history">
                {[...order.history].reverse().map((h, i) => (
                  <li key={i}>
                    <span className="mono small muted">{dateTime(h.at)}</span>
                    <span className="small">
                      {historyText(h.subject, h.to)}
                      {h.by ? <span className="muted"> · {h.by}</span> : null}
                      {h.note ? <span className="muted"> · {h.note}</span> : null}
                    </span>
                  </li>
                ))}
              </ol>
            </section>
          ) : null}
        </div>
      )}
    </>
  );
}
