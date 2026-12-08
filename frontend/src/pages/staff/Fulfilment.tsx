// Warehouse work on one order, shown on the staff order page: pick the reserved units, pack picked lines into parcels, book a courier, hand the parcel over, then follow the
// courier's tracking updates until it is delivered. The API enforces every rule; this panel only
// offers the next step for each line and parcel. Needs Warehouse Staff or Operations Manager.
import { useState, type FormEvent } from "react";
import { fulfilment } from "../../api/endpoints";
import type { CourierOption, OrderDetail, OrderLine, Parcel, ParcelSize, PickLine, TrackingStatus } from "../../api/types";
import { Notice, Skeleton, errorText } from "../../components/Feedback";
import { dateTime, money, num } from "../../lib/format";
import { useApi } from "../../lib/useApi";

const PARCEL_LABEL: Record<Parcel["status"], string> = {
  PACKED: "Packed, not booked",
  BOOKED: "Booked, waiting for the courier",
  DESPATCHED: "With the courier",
  IN_TRANSIT: "In transit",
  OUT_FOR_DELIVERY: "Out for delivery",
  DELIVERED: "Delivered",
  FAILED: "Delivery failed",
};

const TRACKING: { status: TrackingStatus; label: string }[] = [
  { status: "IN_TRANSIT", label: "In transit" },
  { status: "OUT_FOR_DELIVERY", label: "Out for delivery" },
  { status: "DELIVERED", label: "Delivered" },
  { status: "FAILED", label: "Delivery failed" },
];

const ON_THE_ROAD: Parcel["status"][] = ["DESPATCHED", "IN_TRANSIT", "OUT_FOR_DELIVERY", "FAILED"];

/** One action at a time per panel: which button is busy, and the last error. */
function useAction(onDone: () => void) {
  const [busy, setBusy] = useState<string | null>(null);
  const [error, setError] = useState<{ key: string; text: string } | null>(null);
  async function run(key: string, call: () => Promise<unknown>): Promise<boolean> {
    setBusy(key);
    setError(null);
    try {
      await call();
      onDone();
      return true;
    } catch (err) {
      setError({ key, text: errorText(err) });
      return false;
    } finally {
      setBusy(null);
    }
  }
  return { busy, error, run, errorFor: (key: string) => (error?.key === key ? error.text : null) };
}

export function FulfilmentPanel({ order, onChange }: { order: OrderDetail; onChange: () => void }) {
  if (order.status === "PENDING_PAYMENT" || order.status === "CANCELLED") return null;
  if (!order.delivery_method) return null; // trade-counter orders are handed over at the till

  const picks = order.pick_lines ?? [];
  const lineByNo = new Map(order.lines.map((l) => [l.line_no, l]));
  const unlisted = order.lines.filter((l) => l.status === "RESERVED" && !picks.some((p) => p.line_no === l.line_no));
  const backOrdered = order.lines.filter((l) => l.status === "BACK_ORDERED");
  const picked = order.lines.filter((l) => l.status === "PICKED");
  const putBacks = picks.filter((p) => p.put_back === "PENDING");
  const openParcels = order.parcels.filter((p) => p.status !== "DELIVERED");
  const done = !unlisted.length && !picks.some((p) => isOpen(p, lineByNo)) && !picked.length && !putBacks.length && !openParcels.length;

  return (
    <section className="fulfil" aria-labelledby="fulfil-title">
      <h2 id="fulfil-title" className="h-small">Warehouse</h2>
      {backOrdered.length ? (
        <Notice tone="warn" title="Back-ordered">
          {backOrdered.map((l) => `Line ${l.line_no} (${l.sku_code})`).join(", ")} will be reserved automatically when stock
          arrives, and can be picked then.
        </Notice>
      ) : null}
      {done && !backOrdered.length ? <p className="small muted">Nothing left to do: every parcel has been delivered.</p> : null}

      <PickStep order={order} picks={picks} unlisted={unlisted} lineByNo={lineByNo} onChange={onChange} />
      {putBacks.length ? <PutBacks putBacks={putBacks} onChange={onChange} /> : null}
      {picked.length ? <PackStep order={order} picked={picked} onChange={onChange} /> : null}
      {order.parcels.map((p) => (
        <ParcelStep key={p.id} parcel={p} onChange={onChange} />
      ))}
    </section>
  );
}

function isOpen(p: PickLine, lineByNo: Map<number, OrderLine>): boolean {
  return p.qty_picked < p.qty_to_pick && !p.short_reason && lineByNo.get(p.line_no)?.status === "RESERVED";
}

// ---------------------------------------------------------------- 1. pick
function PickStep({ order, picks, unlisted, lineByNo, onChange }: {
  order: OrderDetail;
  picks: PickLine[];
  unlisted: OrderLine[];
  lineByNo: Map<number, OrderLine>;
  onChange: () => void;
}) {
  const action = useAction(onChange);
  if (!picks.length && !unlisted.length) return null;
  const open = picks.filter((p) => isOpen(p, lineByNo)).length;

  return (
    <div className="fulfil-step">
      <div className="fulfil-head">
        <h3>Pick</h3>
        <span className="small muted">
          {picks.length ? (open ? `${open} of ${picks.length} to pick` : "Everything is picked") : "Not started"}
        </span>
      </div>
      {unlisted.length ? (
        <div className="fulfil-row">
          <p className="small">
            {unlisted.length === order.lines.length ? "Reserved and ready to pick." : `${unlisted.length} more reserved line(s) to pick.`}
          </p>
          <button type="button" className="btn btn-sm" disabled={!!action.busy}
            onClick={() => action.run("list", () => fulfilment.createPickList([order.order_no]))}>
            {action.busy === "list" ? "Creating" : "Create pick list"}
          </button>
          {action.errorFor("list") ? <p className="field-error" role="alert">{action.errorFor("list")}</p> : null}
        </div>
      ) : null}
      {open ? (
        <div className="table-wrap">
          <table className="table staff-table">
            <caption className="visually-hidden">Units to pick for order {order.order_no}</caption>
            <thead>
              <tr>
                <th scope="col">Item</th>
                <th scope="col" className="num">Qty</th>
                <th scope="col">Pick</th>
              </tr>
            </thead>
            <tbody>
              {picks.map((p) => (
                <PickRow key={p.id} pick={p} open={isOpen(p, lineByNo)} action={action} />
              ))}
            </tbody>
          </table>
        </div>
      ) : null}
    </div>
  );
}

function PickRow({ pick, open, action }: { pick: PickLine; open: boolean; action: ReturnType<typeof useAction> }) {
  const [short, setShort] = useState<string | null>(null);
  const key = `pick-${pick.id}`;
  const remaining = pick.qty_to_pick - pick.qty_picked;

  function confirm(e: FormEvent) {
    e.preventDefault();
    // Serialised units are confirmed with the serial the reservation allocated, so nothing is typed.
    action.run(key, () => fulfilment.confirmPick(pick.id, remaining, pick.serial_no ?? undefined));
  }
  function reportShort(e: FormEvent) {
    e.preventDefault();
    action.run(key, () => fulfilment.reportShort(pick.id, (short ?? "").trim()));
  }

  return (
    <tr>
      <td>
        {pick.sku_name}
        <span className="mono small muted" style={{ display: "block" }}>
          Line {pick.line_no} · {pick.sku_code}{pick.serial_no ? ` · S/N ${pick.serial_no}` : ""}
        </span>
      </td>
      <td className="num">{num(pick.qty_picked)} / {num(pick.qty_to_pick)}</td>
      <td>
        {pick.short_reason ? (
          <span className="small stock-low">Short: {pick.short_reason}</span>
        ) : !open ? (
          <span className="small stock-in">Picked</span>
        ) : short !== null ? (
          <form className="adjust" onSubmit={reportShort}>
            <input className="input" style={{ width: 180 }} aria-label="Why it cannot be picked" placeholder="Missing, damaged…"
              value={short} onChange={(e) => setShort(e.target.value)} autoFocus />
            <button type="submit" className="btn btn-sm" disabled={!!action.busy || !short.trim()}>Report short</button>
            <button type="button" className="btn btn-ghost btn-sm" onClick={() => setShort(null)}>Back</button>
          </form>
        ) : (
          <form className="adjust" onSubmit={confirm}>
            <button type="submit" className="btn btn-sm" disabled={!!action.busy}>
              {action.busy === key ? "Saving" : remaining > 1 ? `Picked ${remaining}` : "Picked"}
            </button>
            <button type="button" className="btn btn-ghost btn-sm" onClick={() => setShort("")}>Can't find it</button>
          </form>
        )}
        {action.errorFor(key) ? <p className="field-error" role="alert">{action.errorFor(key)}</p> : null}
      </td>
    </tr>
  );
}

function PutBacks({ putBacks, onChange }: { putBacks: PickLine[]; onChange: () => void }) {
  const action = useAction(onChange);
  return (
    <div className="fulfil-step">
      <div className="fulfil-head">
        <h3>Put back on the shelf</h3>
        <span className="small muted">Picked units from lines that were cancelled or short</span>
      </div>
      <ul className="fulfil-list">
        {putBacks.map((p) => (
          <li key={p.id}>
            <span className="small">
              {num(p.qty_picked)} × {p.sku_name}
              {p.serial_no ? <span className="mono muted"> · S/N {p.serial_no}</span> : null}
            </span>
            <button type="button" className="btn btn-sm btn-outline" disabled={!!action.busy}
              onClick={() => action.run(`pb-${p.id}`, () => fulfilment.confirmPutBack(p.id))}>
              {action.busy === `pb-${p.id}` ? "Saving" : "Put back"}
            </button>
            {action.errorFor(`pb-${p.id}`) ? <p className="field-error" role="alert">{action.errorFor(`pb-${p.id}`)}</p> : null}
          </li>
        ))}
      </ul>
    </div>
  );
}

// ---------------------------------------------------------------- 2. pack
function sizeFor(weight: number): ParcelSize {
  if (weight <= 2000) return "S";
  if (weight <= 10000) return "M";
  return "L";
}

function PackStep({ order, picked, onChange }: { order: OrderDetail; picked: OrderLine[]; onChange: () => void }) {
  const action = useAction(onChange);
  // Lines left out of this parcel; anything newly picked is in by default.
  const [leftOut, setLeftOut] = useState<number[]>([]);
  const [weight, setWeight] = useState("");
  const [size, setSize] = useState<ParcelSize | "">("");
  const selected = picked.filter((l) => !leftOut.includes(l.line_no));
  const itemWeight = selected.reduce((g, l) => g + l.unit_weight_g * l.qty, 0);
  const grams = weight.trim() ? Number(weight) : itemWeight;
  const validWeight = Number.isInteger(grams) && grams > 0;
  const parcelSize = size || sizeFor(grams || 0);

  function toggle(lineNo: number) {
    setLeftOut((c) => (c.includes(lineNo) ? c.filter((n) => n !== lineNo) : [...c, lineNo]));
  }
  async function pack(e: FormEvent) {
    e.preventDefault();
    const ok = await action.run("pack", () => fulfilment.pack(order.order_no, selected.map((l) => l.line_no), grams, parcelSize));
    if (ok) {
      setWeight("");
      setSize("");
      setLeftOut([]);
    }
  }

  return (
    <form className="fulfil-step" onSubmit={pack}>
      <div className="fulfil-head">
        <h3>Pack</h3>
        <span className="small muted">Picked lines go into a parcel; leave some out to send them separately</span>
      </div>
      <div className="fulfil-list">
        {picked.map((l) => (
          <label key={l.line_no} className="check small">
            <input type="checkbox" checked={!leftOut.includes(l.line_no)} onChange={() => toggle(l.line_no)} />
            <span>
              Line {l.line_no} · {num(l.qty)} × {l.sku_name}
              <span className="mono muted"> · {num(l.unit_weight_g * l.qty)} g{l.category !== "STANDARD" ? ` · ${l.category.toLowerCase()}` : ""}</span>
            </span>
          </label>
        ))}
      </div>
      <div className="fulfil-row">
        <div className="field" style={{ width: 160 }}>
          <label htmlFor="pk-weight">Weight (g)</label>
          <input id="pk-weight" className="input mono" inputMode="numeric" placeholder={String(itemWeight)} value={weight}
            onChange={(e) => setWeight(e.target.value)} aria-invalid={!validWeight} />
        </div>
        <div className="field" style={{ width: 160 }}>
          <label htmlFor="pk-size">Box size</label>
          <select id="pk-size" className="select" value={parcelSize} onChange={(e) => setSize(e.target.value as ParcelSize)}>
            <option value="S">Small</option>
            <option value="M">Medium</option>
            <option value="L">Large</option>
          </select>
        </div>
        <button type="submit" className="btn" style={{ alignSelf: "end" }} disabled={!!action.busy || !selected.length || !validWeight}>
          {action.busy === "pack" ? "Packing" : `Pack ${selected.length} line${selected.length === 1 ? "" : "s"}`}
        </button>
      </div>
      <p className="field-hint">The weight defaults to the items' own weight; add the box and packing if you weigh it.</p>
      {action.errorFor("pack") ? <p className="field-error" role="alert">{action.errorFor("pack")}</p> : null}
    </form>
  );
}

// ---------------------------------------------------------------- 3. ship
function ParcelStep({ parcel, onChange }: { parcel: Parcel; onChange: () => void }) {
  const action = useAction(onChange);
  return (
    <div className="fulfil-step">
      <div className="fulfil-head">
        <h3>Ship parcel <span className="mono">{parcel.id}</span></h3>
        <span className="small muted">
          Lines {parcel.lines.join(", ")} · {parcel.size} · {num(parcel.weight_g)} g · {PARCEL_LABEL[parcel.status]}
        </span>
      </div>
      {parcel.handling_labels.length ? <p className="small">Label the box: {parcel.handling_labels.join(", ")}</p> : null}

      {parcel.status === "PACKED" ? (
        <BookCourier parcel={parcel} action={action} />
      ) : (
        <p className="small">
          {parcel.courier} · tracking <span className="mono">{parcel.tracking_no}</span>
          {parcel.label_url ? <> · <a className="muted-link" href={parcel.label_url} target="_blank" rel="noreferrer">Shipping label</a></> : null}
          {parcel.despatched_at ? <span className="muted"> · collected {dateTime(parcel.despatched_at)}</span> : null}
          {parcel.delivered_at ? <span className="muted"> · delivered {dateTime(parcel.delivered_at)}</span> : null}
        </p>
      )}

      {parcel.status === "BOOKED" ? (
        <div className="fulfil-row">
          <p className="small">When the courier's driver takes the parcel, confirm it here. This takes the stock out of the warehouse and emails the customer their tracking number.</p>
          <button type="button" className="btn btn-sm" disabled={!!action.busy}
            onClick={() => action.run("collected", () => fulfilment.collected(parcel.id))}>
            {action.busy === "collected" ? "Saving" : "Handed to courier"}
          </button>
        </div>
      ) : null}

      {ON_THE_ROAD.includes(parcel.status) && parcel.tracking_no ? (
        <div className="fulfil-row">
          <p className="small muted">Courier update (simulated: the courier's tracking feed sends these in real life)</p>
          <div className="adjust">
            {TRACKING.map((t) => (
              <button key={t.status} type="button" className={`btn btn-sm${t.status === "DELIVERED" ? "" : " btn-outline"}`}
                disabled={!!action.busy || parcel.status === t.status}
                onClick={() => action.run("track", () => fulfilment.tracking(parcel.tracking_no as string, t.status))}>
                {t.label}
              </button>
            ))}
          </div>
        </div>
      ) : null}
      {action.error ? <p className="field-error" role="alert">{action.error.text}</p> : null}
    </div>
  );
}

function BookCourier({ parcel, action }: { parcel: Parcel; action: ReturnType<typeof useAction> }) {
  const options = useApi((signal) => fulfilment.couriersFor(parcel.id, signal), [parcel.id]);
  const [pick, setPick] = useState<string | null>(null);
  const list: CourierOption[] = options.data ?? [];
  const chosen = pick ?? list.find((o) => o.is_default)?.code ?? list[0]?.code ?? null;

  if (options.loading) return <Skeleton style={{ height: 80 }} />;
  if (options.error) return <p className="field-error" role="alert">{errorText(options.error)}</p>;
  if (!list.length) return <Notice tone="warn">No courier can take this parcel with its delivery method, weight and handling rules.</Notice>;

  return (
    <form className="fulfil-row" onSubmit={(e) => { e.preventDefault(); if (chosen) action.run("book", () => fulfilment.book(parcel.id, chosen)); }}>
      {parcel.booking_error ? <Notice tone="error" title="Last booking failed">{parcel.booking_error}. Try again or choose another courier.</Notice> : null}
      <fieldset className="fulfil-list" style={{ border: 0, padding: 0, margin: 0 }}>
        <legend className="small muted" style={{ marginBottom: 6 }}>Couriers that can take it; the suggested one is first</legend>
        {list.map((o) => (
          <label key={o.code} className="check small">
            <input type="radio" name={`courier-${parcel.id}`} checked={chosen === o.code} onChange={() => setPick(o.code)} />
            <span>{o.name} <span className="mono muted">· {money(o.charge)}{o.is_default ? " · suggested" : ""}</span></span>
          </label>
        ))}
      </fieldset>
      <button type="submit" className="btn btn-sm" disabled={!!action.busy || !chosen}>
        {action.busy === "book" ? "Booking" : "Book courier"}
      </button>
    </form>
  );
}
