// Staff stock table (Inventory roles). Search, filters, low-stock highlight,
// per-unit stock and adjustments through the Inventory API.
import { Fragment, useMemo, useState, type FormEvent } from "react";
import { Link, Navigate } from "react-router-dom";
import { inventory } from "../../api/endpoints";
import type { AdjustmentReason, HandlingCategory, StaffSku, StockUnit } from "../../api/types";
import { EmptyState, ErrorState, TableSkeleton, errorText } from "../../components/Feedback";
import { Logo } from "../../components/Header";
import { ChevronDown, ChevronRight, SortIcon } from "../../components/Icons";
import { HANDLING_LABEL } from "../../lib/catalogue";
import { date, money, num } from "../../lib/format";
import { useApi } from "../../lib/useApi";
import { useAuth } from "../../state/auth";

const REASONS: { value: AdjustmentReason; label: string }[] = [
  { value: "DAMAGED", label: "Damaged" },
  { value: "LOST", label: "Lost" },
  { value: "FOUND", label: "Found" },
  { value: "CORRECTION", label: "Count correction" },
];

type SortKey = "code" | "name" | "available" | "reorder" | "price";

export default function StaffInventory() {
  const { session, ready, signOut } = useAuth();
  if (!ready) return null;
  if (session.kind === "guest") return <Navigate to="/sign-in?next=/staff/inventory" replace />;
  if (session.kind !== "staff" || !session.inventory) {
    return (
      <main id="main" className="wrap narrow" style={{ paddingTop: 64 }}>
        <h1>Stock</h1>
        <p className="muted" style={{ margin: "16px 0 32px" }}>
          This page is for warehouse staff. You are signed in as {session.username}, which has no stock access.
        </p>
        <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
          <button type="button" className="btn" onClick={signOut}>Sign out</button>
          <Link to="/" className="btn btn-outline">Back to the store</Link>
        </div>
      </main>
    );
  }
  return (
    <>
      <header className="staff-bar">
        <div className="wrap">
          <Logo />
          <span className="eyebrow" style={{ color: "#bdbdb8" }}>Stock</span>
          <span className="spacer" />
          <span className="small">{session.username} · {session.roles.join(", ")}</span>
          <Link to="/" className="small">Storefront</Link>
          <button type="button" className="text-link small" onClick={signOut}>Sign out</button>
        </div>
      </header>
      <main id="main" className="wrap staff">
        <StockTable />
      </main>
    </>
  );
}

function StockTable() {
  const [q, setQ] = useState("");
  const [search, setSearch] = useState("");
  const [category, setCategory] = useState<HandlingCategory | "">("");
  const [active, setActive] = useState<"true" | "false" | "">("true");
  const [lowOnly, setLowOnly] = useState(false);
  const [sort, setSort] = useState<{ key: SortKey; dir: 1 | -1 }>({ key: "code", dir: 1 });
  const [open, setOpen] = useState<string | null>(null);

  const list = useApi(
    (signal) => inventory.skus({ q: search, category: category || undefined, active: active === "" ? undefined : active === "true" }, signal),
    [search, category, active],
  );

  const rows = useMemo(() => {
    if (!list.data) return undefined;
    const filtered = lowOnly ? list.data.filter(isLow) : list.data;
    const value = (s: StaffSku): string | number =>
      sort.key === "available" ? s.available : sort.key === "reorder" ? s.reorder_point : sort.key === "price" ? Number(s.unit_price) : sort.key === "name" ? s.product.name : s.code;
    return [...filtered].sort((a, b) => {
      const va = value(a);
      const vb = value(b);
      return (typeof va === "number" ? va - (vb as number) : va.localeCompare(vb as string)) * sort.dir;
    });
  }, [list.data, lowOnly, sort]);

  const lowCount = list.data?.filter(isLow).length ?? 0;

  const submit = (e: FormEvent) => {
    e.preventDefault();
    setSearch(q.trim());
  };

  const head = (key: SortKey, label: string, numeric = false) => (
    <th scope="col" className={numeric ? "num" : undefined} aria-sort={sort.key === key ? (sort.dir === 1 ? "ascending" : "descending") : "none"}>
      <button type="button" className="sort-btn" onClick={() => setSort((s) => ({ key, dir: s.key === key ? (s.dir === 1 ? -1 : 1) : 1 }))}>
        {label}
        <SortIcon dir={sort.key === key ? (sort.dir === 1 ? "asc" : "desc") : null} />
      </button>
    </th>
  );

  return (
    <>
      <div className="page-head">
        <div>
          <h1>Stock</h1>
          <p className="small muted" style={{ marginTop: 8 }}>
            {list.data ? <><span className="mono">{num(list.data.length)}</span> SKUs · <span className="mono stock-low">{num(lowCount)}</span> at or below reorder point</> : " "}
          </p>
        </div>
      </div>

      <form className="staff-filters" onSubmit={submit} role="search">
        <div className="field" style={{ flex: "2 1 240px" }}>
          <label htmlFor="st-q">SKU code or product</label>
          <input id="st-q" className="input mono" value={q} onChange={(e) => setQ(e.target.value)} placeholder="GPU-4060TI-8G" />
        </div>
        <div className="field">
          <label htmlFor="st-cat">Handling</label>
          <select id="st-cat" className="select" value={category} onChange={(e) => setCategory(e.target.value as HandlingCategory | "")}>
            <option value="">All</option>
            {(["STANDARD", "FRAGILE", "BATTERY"] as const).map((c) => <option key={c} value={c}>{HANDLING_LABEL[c]}</option>)}
          </select>
        </div>
        <div className="field">
          <label htmlFor="st-active">Status</label>
          <select id="st-active" className="select" value={active} onChange={(e) => setActive(e.target.value as "true" | "false" | "")}>
            <option value="true">Active</option>
            <option value="false">Inactive</option>
            <option value="">All</option>
          </select>
        </div>
        <label className="check" style={{ alignSelf: "center", marginTop: 20 }}>
          <input type="checkbox" checked={lowOnly} onChange={(e) => setLowOnly(e.target.checked)} />
          Low stock only
        </label>
        <button type="submit" className="btn" style={{ alignSelf: "end" }}>Search</button>
      </form>

      {list.error ? (
        <ErrorState error={list.error} onRetry={list.reload} title="Stock did not load" />
      ) : list.loading || !rows ? (
        <TableSkeleton rows={8} cols={8} />
      ) : rows.length === 0 ? (
        <EmptyState title="No SKUs match" action={<button type="button" className="btn btn-outline" onClick={() => { setQ(""); setSearch(""); setCategory(""); setActive("true"); setLowOnly(false); }}>Clear filters</button>}>
          No SKUs match these filters.
        </EmptyState>
      ) : (
        <div className="table-wrap">
          <table className="table staff-table">
            <caption className="visually-hidden">Stock by SKU. Rows at or below the reorder point are marked low.</caption>
            <thead>
              <tr>
                <th scope="col"><span className="visually-hidden">Expand</span></th>
                {head("code", "SKU")}
                {head("name", "Product")}
                <th scope="col">Variant</th>
                <th scope="col">Handling</th>
                <th scope="col">Tracking</th>
                {head("available", "Available", true)}
                {head("reorder", "Reorder at", true)}
                {head("price", "Price", true)}
              </tr>
            </thead>
            <tbody>
              {rows.map((sku) => {
                const low = isLow(sku);
                const expanded = open === sku.code;
                return (
                  <Fragment key={sku.code}>
                    <tr className={`${low ? "is-low" : ""}${!sku.is_active ? " is-inactive" : ""}`}>
                      <td>
                        <button type="button" className="icon-btn" style={{ width: 32, height: 32 }} aria-expanded={expanded} aria-label={`${expanded ? "Hide" : "Show"} stock units for ${sku.code}`} onClick={() => setOpen(expanded ? null : sku.code)}>
                          {expanded ? <ChevronDown size={16} /> : <ChevronRight size={16} />}
                        </button>
                      </td>
                      <td className="mono" style={{ fontWeight: 600 }}>{sku.code}</td>
                      <td>{sku.product.name}{!sku.is_active ? <span className="badge badge-muted" style={{ marginLeft: 8 }}>Inactive</span> : null}</td>
                      <td className="mono small">{variantText(sku.variant)}</td>
                      <td className="small">{HANDLING_LABEL[sku.product.category]}</td>
                      <td className="small">{sku.tracking === "SERIAL" ? "Serial" : "Batch"}</td>
                      <td className="num">
                        <span className={low ? (sku.available <= 0 ? "stock-out" : "stock-low") : undefined} style={{ fontWeight: low ? 600 : 400 }}>
                          {num(sku.available)}
                        </span>
                        {low ? <span className="visually-hidden"> (low)</span> : null}
                      </td>
                      <td className="num">{num(sku.reorder_point)}</td>
                      <td className="num">{money(sku.unit_price)}</td>
                    </tr>
                    {expanded ? (
                      <tr className="units-row">
                        <td colSpan={9}>
                          <Units code={sku.code} onChanged={list.reload} />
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
    </>
  );
}

function isLow(sku: StaffSku): boolean {
  return sku.is_active && sku.available <= sku.reorder_point;
}

function variantText(variant: StaffSku["variant"]): string {
  const parts = Object.entries(variant ?? {}).map(([k, v]) => `${k}: ${String(v)}`);
  return parts.length ? parts.join(" · ") : "—";
}

function Units({ code, onChanged }: { code: string; onChanged: () => void }) {
  const stock = useApi((signal) => inventory.stock(code, signal), [code]);
  if (stock.error) return <ErrorState error={stock.error} onRetry={stock.reload} title="Units did not load" />;
  if (!stock.data) return <TableSkeleton rows={2} cols={6} />;
  const { summary, units } = stock.data;
  return (
    <div className="units">
      <p className="small units-summary">
        <span>On hand <span className="mono">{num(summary.on_hand)}</span></span>
        <span>Reserved <span className="mono">{num(summary.reserved)}</span></span>
        <span>Available <span className="mono">{num(summary.available)}</span></span>
        <span>Quarantined <span className="mono">{num(summary.quarantined)}</span></span>
        <span>Locations <span className="mono">{summary.locations.map((l) => `${l.location_code} (${num(l.on_hand)})`).join(", ") || "—"}</span></span>
      </p>
      {units.length === 0 ? (
        <p className="small muted">No stock units on record.</p>
      ) : (
        <table className="table units-table">
          <caption className="visually-hidden">Stock units for {code}</caption>
          <thead>
            <tr>
              <th scope="col">Unit</th>
              <th scope="col">Batch / serial</th>
              <th scope="col">Location</th>
              <th scope="col">Received</th>
              <th scope="col">Status</th>
              <th scope="col" className="num">On hand</th>
              <th scope="col" className="num">Reserved</th>
              <th scope="col">Adjust</th>
            </tr>
          </thead>
          <tbody>
            {units.map((u) => (
              <tr key={u.unit_ref}>
                <td className="mono small">{u.unit_ref}</td>
                <td className="mono small">{u.serial_no ?? u.batch_no ?? "—"}</td>
                <td className="mono small">{u.location_code}</td>
                <td className="small">{date(u.received_on)}</td>
                <td className="small">{u.status.charAt(0) + u.status.slice(1).toLowerCase().replace("_", " ")}</td>
                <td className="num">{num(u.on_hand)}</td>
                <td className="num">{num(u.reserved)}</td>
                <td><AdjustForm unit={u} onDone={() => { stock.reload(); onChanged(); }} /></td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </div>
  );
}

function AdjustForm({ unit, onDone }: { unit: StockUnit; onDone: () => void }) {
  const [qty, setQty] = useState("");
  const [reason, setReason] = useState<AdjustmentReason>("CORRECTION");
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState<{ ok: boolean; text: string }>();

  if (unit.status === "SHIPPED" || unit.status === "WRITTEN_OFF") return <span className="small muted">—</span>;

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    const change = parseInt(qty, 10);
    if (!Number.isFinite(change) || change === 0) {
      setMessage({ ok: false, text: "Enter a whole number, e.g. -2 or 5." });
      return;
    }
    setBusy(true);
    setMessage(undefined);
    try {
      const updated = await inventory.adjust(unit.unit_ref, change, reason);
      setMessage({ ok: true, text: `Saved. On hand now ${num(updated.on_hand)}.` });
      setQty("");
      onDone();
    } catch (err) {
      setMessage({ ok: false, text: errorText(err) });
    } finally {
      setBusy(false);
    }
  };

  return (
    <form className="adjust" onSubmit={submit}>
      <label className="visually-hidden" htmlFor={`adj-${unit.unit_ref}`}>Quantity change for {unit.unit_ref}</label>
      <input id={`adj-${unit.unit_ref}`} className="input mono" inputMode="numeric" placeholder="±qty" value={qty} onChange={(e) => setQty(e.target.value)} />
      <label className="visually-hidden" htmlFor={`rsn-${unit.unit_ref}`}>Reason</label>
      <select id={`rsn-${unit.unit_ref}`} className="select" value={reason} onChange={(e) => setReason(e.target.value as AdjustmentReason)}>
        {REASONS.map((r) => <option key={r.value} value={r.value}>{r.label}</option>)}
      </select>
      <button type="submit" className="btn btn-sm" disabled={busy || !qty}>{busy ? "Saving" : "Adjust"}</button>
      {message ? <span className={`small ${message.ok ? "stock-in" : "field-error"}`} role={message.ok ? "status" : "alert"}>{message.text}</span> : null}
    </form>
  );
}
