// Restocking (Inventory roles): pick a SKU, choose which supplier to buy from, raise a purchase
// order, then follow it through approval, sending and receiving into a location.
import { Fragment, useEffect, useMemo, useState, type FormEvent } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { inventory, restock } from "../../api/endpoints";
import type { POStatus, PurchaseOrder, PurchaseOrderLine, StaffSku, SupplierOption, TrustGroup } from "../../api/types";
import { EmptyState, ErrorState, Notice, Skeleton, TableSkeleton, errorText } from "../../components/Feedback";
import { ChevronDown, ChevronRight } from "../../components/Icons";
import { RequireInventory, isManager } from "../../components/StaffLayout";
import { date, money, num } from "../../lib/format";
import { useApi, type ApiState } from "../../lib/useApi";
import { useAuth } from "../../state/auth";

export const TRUST_LABEL: Record<TrustGroup, string> = {
  QUICK_TURNAROUND: "Quick turnaround",
  LONG_CREDIT: "Long credit",
  NEW_UNTESTED: "New, untested",
};

const PO_STATUS: Record<POStatus, { label: string; tone: string }> = {
  DRAFT: { label: "Draft", tone: "pending" },
  SENT: { label: "Sent", tone: "shipped" },
  PARTIALLY_RECEIVED: { label: "Part received", tone: "processing" },
  RECEIVED: { label: "Received", tone: "delivered" },
  CANCELLED: { label: "Cancelled", tone: "cancelled" },
};

const OPEN: POStatus[] = ["DRAFT", "SENT", "PARTIALLY_RECEIVED"];

export default function Restock() {
  return (
    <RequireInventory title="Restock">
      <RestockPage />
    </RequireInventory>
  );
}

function RestockPage() {
  const [params, setParams] = useSearchParams();
  const code = params.get("sku") ?? "";
  const skus = useApi((signal) => inventory.skus({ active: true }, signal), []);
  const pos = useApi((signal) => restock.orders(undefined, signal), []);
  const [created, setCreated] = useState<PurchaseOrder>();

  const choose = (next: string) => {
    setCreated(undefined);
    setParams(next ? { sku: next } : {}, { replace: true });
  };

  const sorted = useMemo(() => {
    if (!skus.data) return undefined;
    const low = (s: StaffSku) => s.available <= s.reorder_point;
    return [...skus.data].sort((a, b) => Number(low(b)) - Number(low(a)) || a.code.localeCompare(b.code));
  }, [skus.data]);
  const lowStock = sorted?.filter((s) => s.available <= s.reorder_point) ?? [];
  const sku = skus.data?.find((s) => s.code === code);

  const onOrder = (skuCode: string) =>
    (pos.data ?? []).filter((po) => OPEN.includes(po.status)).flatMap((po) => po.lines.filter((l) => l.sku_code === skuCode && l.outstanding > 0).map((l) => ({ po, line: l })));

  return (
    <>
      <div className="page-head">
        <div>
          <h1>Restock</h1>
          <p className="small muted" style={{ marginTop: 8 }}>
            Choose a SKU and a supplier to raise a purchase order. Receive it here when the delivery arrives.
          </p>
        </div>
      </div>

      <div className="restock-grid">
        <section aria-labelledby="low-title">
          <h2 id="low-title" className="h-small">Low stock</h2>
          {skus.error ? (
            <ErrorState error={skus.error} onRetry={skus.reload} title="Stock did not load" />
          ) : !sorted ? (
            <TableSkeleton rows={4} cols={4} />
          ) : lowStock.length === 0 ? (
            <p className="small muted">Nothing is at or below its reorder point.</p>
          ) : (
            <ul className="low-list">
              {lowStock.map((s) => {
                const ordered = onOrder(s.code).reduce((n, x) => n + x.line.outstanding, 0);
                return (
                  <li key={s.code}>
                    <button type="button" className={`low-item${s.code === code ? " is-current" : ""}`} onClick={() => choose(s.code)} aria-pressed={s.code === code}>
                      <span className="mono small" style={{ fontWeight: 600 }}>{s.code}</span>
                      <span className="small muted low-name">{s.product.name}</span>
                      <span className="small">
                        <span className={s.available <= 0 ? "stock-out" : "stock-low"}>{num(s.available)} left</span>
                        <span className="muted"> · reorder at {num(s.reorder_point)}{ordered ? ` · ${num(ordered)} on order` : ""}</span>
                      </span>
                    </button>
                  </li>
                );
              })}
            </ul>
          )}
        </section>

        <section aria-labelledby="new-title" className="restock-panel">
          <h2 id="new-title" className="h-small">New purchase order</h2>
          <div className="field">
            <label htmlFor="rs-sku">SKU</label>
            <select id="rs-sku" className="select" value={code} onChange={(e) => choose(e.target.value)} disabled={!sorted}>
              <option value="">Choose a SKU</option>
              {sorted?.map((s) => (
                <option key={s.code} value={s.code}>
                  {s.code} · {s.product.name} ({num(s.available)} available)
                </option>
              ))}
            </select>
          </div>
          {created ? (
            <Notice tone="ok" title={`Purchase order ${created.id} raised`}>
              {created.status === "SENT"
                ? `Sent to ${created.supplier.name}. Receive it below when it arrives.`
                : created.needs_approval
                  ? `${created.supplier.name} is a new supplier, so an Inventory Manager must approve it before it is sent.`
                  : `Saved as a draft. Send it to ${created.supplier.name} from the list below.`}
            </Notice>
          ) : null}
          {code && skus.data && !sku ? <p className="field-error">{code} is not an active SKU.</p> : null}
          {sku ? (
            <OrderForm
              key={sku.code}
              sku={sku}
              onOrder={onOrder(sku.code)}
              onCreated={(po) => { setCreated(po); pos.reload(); skus.reload(); }}
            />
          ) : null}
        </section>
      </div>

      <PurchaseOrders state={pos} onChanged={() => { pos.reload(); skus.reload(); }} />
    </>
  );
}

// ---------------------------------------------------------------- choose a supplier, raise the PO
function OrderForm({ sku, onOrder, onCreated }: {
  sku: StaffSku;
  onOrder: { po: PurchaseOrder; line: PurchaseOrderLine }[];
  onCreated: (po: PurchaseOrder) => void;
}) {
  const { session } = useAuth();
  const manager = session.kind === "staff" && isManager(session.roles);
  const options = useApi((signal) => restock.suppliersFor(sku.code, signal), [sku.code]);
  const [supplierId, setSupplierId] = useState<number>();
  const [qty, setQty] = useState(String(sku.reorder_qty || Math.max(sku.reorder_point, 1)));
  const [sendNow, setSendNow] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string>();

  // start on the supplier the restock strategy would pick
  useEffect(() => {
    if (options.data && supplierId === undefined) setSupplierId((options.data.find((o) => o.recommended) ?? options.data[0])?.supplier.id);
  }, [options.data, supplierId]);

  const chosen = options.data?.find((o) => o.supplier.id === supplierId);
  const amount = parseInt(qty, 10);
  const validQty = Number.isInteger(amount) && amount > 0 && String(amount) === qty.trim();
  const needsApproval = chosen?.supplier.trust_group === "NEW_UNTESTED";

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    if (!chosen) return setError("Choose a supplier.");
    if (!validQty) return setError("Enter a whole number of units, 1 or more.");
    setBusy(true);
    setError(undefined);
    try {
      let po = await restock.create(chosen.supplier.id, [{ sku_code: sku.code, qty: amount }]);
      if (needsApproval && manager) po = await restock.approve(po.id);
      if (sendNow && (!needsApproval || manager)) po = await restock.send(po.id);
      onCreated(po);
    } catch (err) {
      setError(errorText(err));
    } finally {
      setBusy(false);
    }
  };

  if (options.error) return <ErrorState error={options.error} onRetry={options.reload} title="Suppliers did not load" />;
  if (!options.data) return <Skeleton style={{ height: 180 }} />;
  if (options.data.length === 0) {
    return (
      <Notice tone="warn" title="No supplier for this SKU">
        No active supplier sells {sku.code}. <Link to={`/staff/suppliers?sku=${encodeURIComponent(sku.code)}`} className="text-link">Add one under Suppliers</Link> before restocking.
      </Notice>
    );
  }

  return (
    <form className="form-stack" onSubmit={submit} noValidate>
      <p className="small units-summary" style={{ margin: 0 }}>
        <span>Available <span className="mono">{num(sku.available)}</span></span>
        <span>Reorder at <span className="mono">{num(sku.reorder_point)}</span></span>
        <span>Usual order <span className="mono">{num(sku.reorder_qty)}</span></span>
      </p>
      {onOrder.length ? (
        <Notice tone="warn" title="Already on order">
          {onOrder.map(({ po, line }) => `${num(line.outstanding)} on PO ${po.id} (${po.supplier.name})`).join(", ")}.
        </Notice>
      ) : null}

      <fieldset>
        <legend>Supplier</legend>
        <div className="table-wrap">
          <table className="table staff-table supplier-table">
            <caption className="visually-hidden">Suppliers that sell {sku.code}, fastest first</caption>
            <thead>
              <tr>
                <th scope="col"><span className="visually-hidden">Choose</span></th>
                <th scope="col">Supplier</th>
                <th scope="col">Terms</th>
                <th scope="col" className="num">Lead time</th>
                <th scope="col" className="num">Unit cost</th>
              </tr>
            </thead>
            <tbody>
              {options.data.map((o) => (
                <SupplierRow key={o.supplier.id} option={o} checked={o.supplier.id === supplierId} onPick={() => setSupplierId(o.supplier.id)} />
              ))}
            </tbody>
          </table>
        </div>
      </fieldset>

      <div className="restock-qty">
        <div className="field">
          <label htmlFor="rs-qty">Quantity</label>
          <input id="rs-qty" className="input mono" inputMode="numeric" value={qty} onChange={(e) => setQty(e.target.value)} aria-invalid={!validQty} />
        </div>
        {chosen && validQty ? (
          <dl className="restock-sum small">
            <div><dt>Cost</dt><dd className="mono">{money(amount * Number(chosen.unit_cost))}</dd></div>
            <div><dt>Arrives about</dt><dd>{date(addDays(chosen.supplier.lead_time_days))}</dd></div>
          </dl>
        ) : null}
      </div>

      {needsApproval && !manager ? (
        <p className="small muted">New suppliers need an Inventory Manager to approve the order before it is sent.</p>
      ) : (
        <label className="check">
          <input type="checkbox" checked={sendNow} onChange={(e) => setSendNow(e.target.checked)} />
          {needsApproval ? "Approve and send to the supplier now" : "Send to the supplier now"}
        </label>
      )}
      {error ? <p className="field-error" role="alert">{error}</p> : null}
      <div>
        <button type="submit" className="btn" disabled={busy || !chosen}>{busy ? "Raising order" : "Raise purchase order"}</button>
      </div>
    </form>
  );
}

function SupplierRow({ option, checked, onPick }: { option: SupplierOption; checked: boolean; onPick: () => void }) {
  const id = `sup-${option.supplier.id}`;
  return (
    <tr className={checked ? "is-picked" : undefined} onClick={onPick}>
      <td><input type="radio" id={id} name="supplier" checked={checked} onChange={onPick} /></td>
      <td>
        <label htmlFor={id} style={{ cursor: "pointer" }}>{option.supplier.name}</label>
        {option.recommended ? <span className="badge badge-accent" style={{ marginLeft: 8 }}>Suggested</span> : null}
        {option.is_preferred ? <span className="badge badge-muted" style={{ marginLeft: 8 }}>Preferred</span> : null}
      </td>
      <td className="small">{TRUST_LABEL[option.supplier.trust_group]}</td>
      <td className="num">{num(option.supplier.lead_time_days)} days</td>
      <td className="num">{money(option.unit_cost)}</td>
    </tr>
  );
}

function addDays(days: number): string {
  const d = new Date();
  d.setDate(d.getDate() + days);
  return d.toISOString();
}

// ---------------------------------------------------------------- purchase orders and receiving
function PurchaseOrders({ state, onChanged }: { state: ApiState<PurchaseOrder[]>; onChanged: () => void }) {
  const { session } = useAuth();
  const manager = session.kind === "staff" && isManager(session.roles);
  const [filter, setFilter] = useState<"open" | POStatus | "">("open");
  const [open, setOpen] = useState<number | null>(null);
  const [busy, setBusy] = useState<number | null>(null);
  const [message, setMessage] = useState<{ id: number; ok: boolean; text: string }>();

  const rows = state.data?.filter((po) => (filter === "open" ? OPEN.includes(po.status) : !filter || po.status === filter));

  const act = async (po: PurchaseOrder, action: "approve" | "send" | "cancel") => {
    setBusy(po.id);
    setMessage(undefined);
    try {
      const updated = await restock[action](po.id);
      setMessage({ id: po.id, ok: true, text: action === "approve" ? "Approved." : action === "send" ? `Sent to ${updated.supplier.name}.` : "Cancelled." });
      onChanged();
    } catch (err) {
      setMessage({ id: po.id, ok: false, text: errorText(err) });
    } finally {
      setBusy(null);
    }
  };

  return (
    <section className="section" style={{ marginTop: 56 }} aria-labelledby="po-title">
      <div className="po-head">
        <h2 id="po-title" className="h-small" style={{ margin: 0 }}>Purchase orders</h2>
        <div className="field">
          <label htmlFor="po-status" className="visually-hidden">Show</label>
          <select id="po-status" className="select" value={filter} onChange={(e) => setFilter(e.target.value as typeof filter)}>
            <option value="open">Open</option>
            {(Object.keys(PO_STATUS) as POStatus[]).map((s) => <option key={s} value={s}>{PO_STATUS[s].label}</option>)}
            <option value="">All</option>
          </select>
        </div>
      </div>
      {state.error ? (
        <ErrorState error={state.error} onRetry={state.reload} title="Purchase orders did not load" />
      ) : !rows ? (
        <TableSkeleton rows={4} cols={7} />
      ) : rows.length === 0 ? (
        <EmptyState title="No purchase orders">None match this filter.</EmptyState>
      ) : (
        <div className="table-wrap">
          <table className="table staff-table">
            <caption className="visually-hidden">Purchase orders, newest first</caption>
            <thead>
              <tr>
                <th scope="col"><span className="visually-hidden">Expand</span></th>
                <th scope="col">PO</th>
                <th scope="col">Supplier</th>
                <th scope="col">Items</th>
                <th scope="col" className="num">Received</th>
                <th scope="col">Status</th>
                <th scope="col">Raised</th>
                <th scope="col">Due</th>
                <th scope="col">Actions</th>
              </tr>
            </thead>
            <tbody>
              {rows.map((po) => {
                const ordered = po.lines.reduce((n, l) => n + l.qty_ordered, 0);
                const received = po.lines.reduce((n, l) => n + l.qty_received, 0);
                const receivable = po.status === "SENT" || po.status === "PARTIALLY_RECEIVED";
                const expanded = open === po.id;
                const status = PO_STATUS[po.status];
                return (
                  <Fragment key={po.id}>
                    <tr>
                      <td>
                        <button type="button" className="icon-btn" style={{ width: 32, height: 32 }} aria-expanded={expanded} aria-label={`${expanded ? "Hide" : "Show"} lines of PO ${po.id}`} onClick={() => setOpen(expanded ? null : po.id)}>
                          {expanded ? <ChevronDown size={16} /> : <ChevronRight size={16} />}
                        </button>
                      </td>
                      <td className="mono" style={{ fontWeight: 600 }}>{po.id}</td>
                      <td>
                        {po.supplier.name}
                        <span className="small muted" style={{ display: "block" }}>{TRUST_LABEL[po.supplier.trust_group]}</span>
                      </td>
                      <td className="small">
                        {po.lines.map((l) => <span key={l.line_id} style={{ display: "block" }}><span className="mono">{l.sku_code}</span> × {num(l.qty_ordered)}</span>)}
                      </td>
                      <td className="num">{num(received)} / {num(ordered)}</td>
                      <td>
                        <span className={`dot-line status-${status.tone} small`}>{status.label}</span>
                        {po.needs_approval && po.status === "DRAFT" ? <span className="small stock-low" style={{ display: "block" }}>Needs approval</span> : null}
                        {po.approved_by && po.status === "DRAFT" ? <span className="small muted" style={{ display: "block" }}>Approved by {po.approved_by}</span> : null}
                      </td>
                      <td className="small">{date(po.created_at)}<span className="muted" style={{ display: "block" }}>{po.created_by}</span></td>
                      <td className="small">{po.sent_at && po.status !== "RECEIVED" && po.status !== "CANCELLED" ? date(addDaysTo(po.sent_at, po.supplier.lead_time_days)) : "—"}</td>
                      <td>
                        <div className="po-actions">
                          {po.status === "DRAFT" && po.needs_approval && manager ? (
                            <button type="button" className="btn btn-sm" disabled={busy === po.id} onClick={() => act(po, "approve")}>Approve</button>
                          ) : null}
                          {po.status === "DRAFT" && !po.needs_approval ? (
                            <button type="button" className="btn btn-sm" disabled={busy === po.id} onClick={() => act(po, "send")}>Send</button>
                          ) : null}
                          {receivable ? (
                            <button type="button" className="btn btn-sm" onClick={() => setOpen(po.id)} disabled={expanded}>Receive</button>
                          ) : null}
                          {(po.status === "DRAFT" || po.status === "SENT") && received === 0 ? (
                            <button type="button" className="text-link small" disabled={busy === po.id} onClick={() => act(po, "cancel")}>Cancel</button>
                          ) : null}
                        </div>
                        {message?.id === po.id ? <span className={`small ${message.ok ? "stock-in" : "field-error"}`} role={message.ok ? "status" : "alert"}>{message.text}</span> : null}
                      </td>
                    </tr>
                    {expanded ? (
                      <tr className="units-row">
                        <td colSpan={9}>
                          <PoLines po={po} receivable={receivable} onReceived={onChanged} />
                        </td>
                      </tr>
                    ) : null}
                  </Fragment>
                );
              })}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}

function addDaysTo(iso: string, days: number): string {
  const d = new Date(iso);
  d.setDate(d.getDate() + days);
  return d.toISOString();
}

function PoLines({ po, receivable, onReceived }: { po: PurchaseOrder; receivable: boolean; onReceived: () => void }) {
  return (
    <div className="units">
      <p className="small units-summary">
        <span>Approved by <span className="mono">{po.approved_by ?? "—"}</span></span>
        <span>Sent <span className="mono">{po.sent_at ? date(po.sent_at) : "—"}</span></span>
        <span>Received <span className="mono">{po.received_at ? date(po.received_at) : "—"}</span></span>
      </p>
      <table className="table units-table">
        <caption className="visually-hidden">Lines of purchase order {po.id}</caption>
        <thead>
          <tr>
            <th scope="col">SKU</th>
            <th scope="col">Product</th>
            <th scope="col" className="num">Ordered</th>
            <th scope="col" className="num">Received</th>
            <th scope="col" className="num">To come</th>
            <th scope="col">{receivable ? "Receive into stock" : ""}</th>
          </tr>
        </thead>
        <tbody>
          {po.lines.map((l) => (
            <tr key={l.line_id}>
              <td className="mono small">{l.sku_code}</td>
              <td className="small">{l.product}</td>
              <td className="num">{num(l.qty_ordered)}</td>
              <td className="num">{num(l.qty_received)}</td>
              <td className="num">{num(l.outstanding)}</td>
              <td>{receivable && l.outstanding > 0 ? <ReceiveForm po={po} line={l} onDone={onReceived} /> : null}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

const LOCATION = /^[A-Z]-\d{2}-\d{2}-[A-Z]$/;

function ReceiveForm({ po, line, onDone }: { po: PurchaseOrder; line: PurchaseOrderLine; onDone: () => void }) {
  const [qty, setQty] = useState(String(line.outstanding));
  const [location, setLocation] = useState("");
  const [batch, setBatch] = useState("");
  const [serials, setSerials] = useState("");
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState<{ ok: boolean; text: string }>();
  const serial = line.tracking === "SERIAL";
  const id = `rcv-${line.line_id}`;

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    const amount = parseInt(qty, 10);
    const where = location.trim().toUpperCase();
    const list = serials.split(/[\s,]+/).map((x) => x.trim()).filter(Boolean);
    let problem: string | undefined;
    if (!Number.isInteger(amount) || amount < 1) problem = "Enter how many arrived.";
    else if (amount > line.outstanding) problem = `Only ${line.outstanding} are still to come.`;
    else if (!LOCATION.test(where)) problem = "Location looks like A-03-02-B (zone-aisle-shelf-bin).";
    else if (serial && list.length !== amount) problem = `Enter ${amount} serial number${amount === 1 ? "" : "s"}; you have ${list.length}.`;
    else if (!serial && !batch.trim()) problem = "Enter the batch number from the delivery.";
    if (problem) return setMessage({ ok: false, text: problem });
    setBusy(true);
    setMessage(undefined);
    try {
      const units = await restock.receive(po.id, {
        line_id: line.line_id,
        qty: amount,
        location_code: where,
        ...(serial ? { serials: list } : { batch_no: batch.trim() }),
      });
      setMessage({ ok: true, text: `Received ${amount} into ${where} (${units.length} unit${units.length === 1 ? "" : "s"}).` });
      onDone();
    } catch (err) {
      setMessage({ ok: false, text: errorText(err) });
    } finally {
      setBusy(false);
    }
  };

  return (
    <form className="adjust receive" onSubmit={submit} noValidate>
      <label className="visually-hidden" htmlFor={`${id}-qty`}>Quantity received of {line.sku_code}</label>
      <input id={`${id}-qty`} className="input mono" inputMode="numeric" value={qty} onChange={(e) => setQty(e.target.value)} title="Quantity" />
      <label className="visually-hidden" htmlFor={`${id}-loc`}>Location code</label>
      <input id={`${id}-loc`} className="input mono loc" placeholder="A-03-02-B" value={location} onChange={(e) => setLocation(e.target.value)} />
      {serial ? (
        <>
          <label className="visually-hidden" htmlFor={`${id}-ser`}>Serial numbers, one per line</label>
          <textarea id={`${id}-ser`} className="input mono serials" rows={2} placeholder="Serial numbers" value={serials} onChange={(e) => setSerials(e.target.value)} />
        </>
      ) : (
        <>
          <label className="visually-hidden" htmlFor={`${id}-batch`}>Batch number</label>
          <input id={`${id}-batch`} className="input mono loc" placeholder="Batch no." value={batch} onChange={(e) => setBatch(e.target.value)} />
        </>
      )}
      <button type="submit" className="btn btn-sm" disabled={busy}>{busy ? "Saving" : "Receive"}</button>
      {message ? <span className={`small ${message.ok ? "stock-in" : "field-error"}`} role={message.ok ? "status" : "alert"}>{message.text}</span> : null}
    </form>
  );
}
