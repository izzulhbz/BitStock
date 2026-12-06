// One-page checkout: Contact → Shipping → Review → Place order.
import { useEffect, useState, type FormEvent, type ReactNode } from "react";
import { Link, Navigate, useNavigate } from "react-router-dom";
import { ApiError } from "../api/client";
import { customers, shop } from "../api/endpoints";
import type { ApiErrorBody, DeliveryMethod, Quote } from "../api/types";
import { ErrorState, Notice, Skeleton, errorText } from "../components/Feedback";
import { ItemName, useItemLabel } from "../components/ItemName";
import { DELIVERY_LABEL } from "../lib/catalogue";
import { grams, money, num } from "../lib/format";
import { useApi } from "../lib/useApi";
import { useAuth } from "../state/auth";
import { useCart } from "../state/cart";
import { useCatalogue } from "../state/catalogue";

type Step = 1 | 2 | 3;

const PAYMENT_OPTIONS = [
  { token: "tok_visa", label: "Test card, approved", note: "Token tok_visa" },
  { token: "tok_decline", label: "Test card, declined", note: "Token tok_decline" },
];

export default function Checkout() {
  const { session, ready } = useAuth();
  if (!ready) return null;
  if (session.kind === "guest") return <Navigate to="/sign-in?next=/checkout" replace />;
  if (session.kind === "staff") {
    return (
      <div className="wrap narrow" style={{ paddingTop: 48 }}>
        <h1>Checkout</h1>
        <Notice tone="warn" title="Staff accounts cannot order online">
          Sign out and sign in with a customer account to place a web order.
        </Notice>
      </div>
    );
  }
  return <CheckoutFlow />;
}

function CheckoutFlow() {
  const { session, refreshCustomer } = useAuth();
  const cart = useCart();
  const itemLabel = useItemLabel();
  const { byCode } = useCatalogue();
  const navigate = useNavigate();
  const customer = session.kind === "customer" ? session.customer : undefined;
  const addresses = customer?.addresses ?? [];

  const [step, setStep] = useState<Step>(1);
  const [addressId, setAddressId] = useState<number | undefined>(addresses.find((a) => a.is_default)?.id ?? addresses[0]?.id);
  const [method, setMethod] = useState<DeliveryMethod>();
  const [token, setToken] = useState("tok_visa");
  const [acceptBackOrder, setAcceptBackOrder] = useState(false);
  const [placing, setPlacing] = useState(false);
  const [placeError, setPlaceError] = useState<{ message: string; body?: ApiErrorBody; status?: number }>();

  const quote = useApi((signal) => shop.basket(method ?? null, signal), [method, cart.count]);

  useEffect(() => {
    if (!addressId && addresses.length) setAddressId(addresses.find((a) => a.is_default)?.id ?? addresses[0].id);
  }, [addresses, addressId]);

  if (quote.error && !quote.data) {
    return <div className="wrap"><h1 className="page-title">Checkout</h1><ErrorState error={quote.error} onRetry={quote.reload} title="Checkout did not load" /></div>;
  }
  const q = quote.data;
  if (q && !q.lines.length) {
    return (
      <div className="wrap narrow" style={{ paddingTop: 48 }}>
        <h1>Checkout</h1>
        <p className="muted" style={{ margin: "16px 0 24px" }}>Your cart is empty.</p>
        <Link to="/search" className="btn">Browse parts</Link>
      </div>
    );
  }

  const address = addresses.find((a) => a.id === addressId);
  const shortLines = q?.lines.filter((l) => l.supply !== "FULL") ?? [];

  const place = async () => {
    if (!method || !addressId) return;
    setPlacing(true);
    setPlaceError(undefined);
    try {
      const order = await shop.checkout({ delivery_method: method, address_id: addressId, payment_token: token, accept_back_order: acceptBackOrder });
      cart.cleared();
      navigate(`/order/${order.order_no}/confirmed`, { replace: true, state: { order } });
    } catch (err) {
      if (err instanceof ApiError) {
        const message =
          err.status === 402 ? "Payment declined. The card was not charged. Choose another card and try again."
          : err.status === 502 ? "The payment provider did not respond. You have not been charged. Try again in a minute."
          : err.message;
        setPlaceError({ message, body: err.body, status: err.status });
      } else {
        setPlaceError({ message: errorText(err) });
      }
      quote.reload();
    } finally {
      setPlacing(false);
    }
  };

  return (
    <div className="wrap checkout">
      <h1 className="page-title">Checkout</h1>
      <div className="checkout-layout">
        <ol className="steps">
          <StepBlock n={1} title="Contact" current={step} onEdit={() => setStep(1)}
            summary={customer ? <><span>{customer.name}</span><span className="muted">{customer.email} · {customer.phone}</span></> : null}>
            {customer ? (
              <>
                <dl className="kv">
                  <div><dt>Name</dt><dd>{customer.name}</dd></div>
                  <div><dt>Email</dt><dd>{customer.email}</dd></div>
                  <div><dt>Phone</dt><dd className="mono">{customer.phone}</dd></div>
                </dl>
                <p className="small muted">Order and despatch emails go to this address.</p>
                <button type="button" className="btn" onClick={() => setStep(2)}>Continue to shipping</button>
              </>
            ) : null}
          </StepBlock>

          <StepBlock n={2} title="Shipping" current={step} onEdit={() => setStep(2)}
            summary={address && method ? <><span>{address.line1}{address.line2 ? `, ${address.line2}` : ""}, Singapore {address.postal_code}</span><span className="muted">{DELIVERY_LABEL[method]} delivery</span></> : null}>
            <fieldset className="choice-list">
              <legend>Deliver to</legend>
              {addresses.map((a) => (
                <label key={a.id} className={`choice${a.id === addressId ? " is-selected" : ""}`}>
                  <input type="radio" name="address" checked={a.id === addressId} onChange={() => setAddressId(a.id)} />
                  <span>
                    {a.line1}{a.line2 ? `, ${a.line2}` : ""}
                    <br />
                    <span className="muted small">Singapore <span className="mono">{a.postal_code}</span>{a.is_default ? " · Default" : ""}</span>
                  </span>
                </label>
              ))}
              <NewAddress onAdded={async (id) => { await refreshCustomer(); setAddressId(id); }} first={!addresses.length} />
            </fieldset>

            <fieldset className="choice-list">
              <legend>Delivery</legend>
              {q ? q.delivery_options.map((o) => {
                const tooHeavy = o.charge === null;
                return (
                  <label key={o.method} className={`choice${o.method === method ? " is-selected" : ""}${tooHeavy ? " is-disabled" : ""}`}>
                    <input type="radio" name="method" disabled={tooHeavy} checked={o.method === method} onChange={() => setMethod(o.method)} />
                    <span style={{ flex: 1 }}>
                      {o.label}
                      {tooHeavy ? <span className="muted small"><br />Not available for a {grams(q.weight_g)} parcel</span> : null}
                    </span>
                    <span className="mono">{tooHeavy ? "—" : money(o.charge)}</span>
                  </label>
                );
              }) : <Skeleton style={{ height: 160 }} />}
            </fieldset>
            <button type="button" className="btn" disabled={!addressId || !method} onClick={() => setStep(3)}>Continue to review</button>
            {!addressId || !method ? <p className="small muted">Choose an address and a delivery option.</p> : null}
          </StepBlock>

          <StepBlock n={3} title="Review and pay" current={step} onEdit={() => setStep(3)}>
            {q ? <ReviewLines quote={q} /> : <Skeleton style={{ height: 120 }} />}
            {shortLines.length ? (
              <Notice tone="warn" title="Some parts are short">
                {shortLines.map((l) => (
                  <span key={l.sku_code} style={{ display: "block" }}>
                    {itemLabel(l.sku_code, l.name)}: {num(l.available)} available of {num(l.qty)} ordered.
                  </span>
                ))}
                <label className="check" style={{ marginTop: 12 }}>
                  <input type="checkbox" checked={acceptBackOrder} onChange={(e) => setAcceptBackOrder(e.target.checked)} />
                  Back-order the rest. It ships when stock arrives; you are charged now.
                </label>
              </Notice>
            ) : null}

            <fieldset className="choice-list">
              <legend>Payment</legend>
              <p className="small muted" style={{ marginBottom: 8 }}>This store runs against the test payment gateway. No card is charged.</p>
              {PAYMENT_OPTIONS.map((p) => (
                <label key={p.token} className={`choice${token === p.token ? " is-selected" : ""}`}>
                  <input type="radio" name="payment" checked={token === p.token} onChange={() => setToken(p.token)} />
                  <span>{p.label}<br /><span className="muted small">{p.note}</span></span>
                </label>
              ))}
            </fieldset>

            {placeError ? (
              <Notice tone="error" title="Order not placed">
                {placeError.message}
                {placeError.body?.shortfalls?.length ? (
                  <span style={{ display: "block", marginTop: 8 }}>
                    {placeError.body.shortfalls.map((s) => (
                      <span key={s.sku_code} style={{ display: "block" }}>
                        {itemLabel(s.sku_code, byCode(s.sku_code)?.name ?? s.sku_code)}: short by {num(s.shortfall)} of {num(s.requested)}.
                      </span>
                    ))}
                  </span>
                ) : null}
              </Notice>
            ) : null}

            <button type="button" className="btn btn-cta btn-block" onClick={place}
              disabled={placing || !q || !method || !addressId || (shortLines.length > 0 && !acceptBackOrder)}>
              {placing ? "Placing order" : `Place order · ${q ? money(q.total) : ""}`}
            </button>
            {shortLines.length > 0 && !acceptBackOrder ? (
              <p className="small muted">Accept the back-order above, or <Link to="/cart" className="text-link">change quantities in your cart</Link>.</p>
            ) : null}
          </StepBlock>
        </ol>

        <aside className="summary" aria-labelledby="co-summary">
          <h2 id="co-summary">Summary</h2>
          {q ? <Totals quote={q} /> : <Skeleton style={{ height: 160 }} />}
          <Link to="/cart" className="text-link small">Edit cart</Link>
        </aside>
      </div>
    </div>
  );
}

function StepBlock({ n, title, current, onEdit, summary, children }: {
  n: Step;
  title: string;
  current: Step;
  onEdit: () => void;
  summary?: ReactNode;
  children: ReactNode;
}) {
  const state = n === current ? "current" : n < current ? "done" : "todo";
  return (
    <li className={`step is-${state}`} aria-current={state === "current" ? "step" : undefined}>
      <div className="step-head">
        <h2><span className="mono step-n">{n}</span>{title}</h2>
        {state === "done" ? <button type="button" className="text-link small" onClick={onEdit}>Edit<span className="visually-hidden"> {title}</span></button> : null}
      </div>
      {state === "current" ? <div className="step-body">{children}</div> : null}
      {state === "done" && summary ? <p className="step-summary small">{summary}</p> : null}
    </li>
  );
}

function ReviewLines({ quote }: { quote: Quote }) {
  return (
    <ul className="review-lines">
      {quote.lines.map((l) => (
        <li key={l.sku_code}>
          <ItemName code={l.sku_code} name={l.name} />
          <span className="mono small">{num(l.qty)} × {money(l.unit_price)}</span>
          <span className="mono">{money(l.line_total)}</span>
        </li>
      ))}
    </ul>
  );
}

function Totals({ quote }: { quote: Quote }) {
  return (
    <dl className="totals">
      <div><dt>Subtotal</dt><dd className="mono">{money(quote.subtotal)}</dd></div>
      <div>
        <dt>Delivery{quote.delivery_method ? ` (${DELIVERY_LABEL[quote.delivery_method]})` : ""}</dt>
        <dd className={quote.delivery_method ? "mono" : "muted small"}>{quote.delivery_method ? money(quote.delivery_charge) : "Choose a method"}</dd>
      </div>
      <div><dt>GST (9%)</dt><dd className="mono">{money(quote.gst)}</dd></div>
      <div className="total"><dt>Total</dt><dd className="mono">{money(quote.total)}</dd></div>
      <div><dt className="small muted">Parcel weight</dt><dd className="mono small muted">{grams(quote.weight_g)}</dd></div>
    </dl>
  );
}

function NewAddress({ onAdded, first }: { onAdded: (id: number) => Promise<void>; first: boolean }) {
  const [open, setOpen] = useState(first);
  const [line1, setLine1] = useState("");
  const [line2, setLine2] = useState("");
  const [postal, setPostal] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<ApiError | Error>();

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setError(undefined);
    try {
      const address = await customers.addAddress({ line1, line2, postal_code: postal });
      await onAdded(address.id);
      setOpen(false);
      setLine1("");
      setLine2("");
      setPostal("");
    } catch (err) {
      setError(err as Error);
    } finally {
      setBusy(false);
    }
  };

  if (!open) {
    return <button type="button" className="text-link small" onClick={() => setOpen(true)} style={{ justifySelf: "start" }}>Add a new address</button>;
  }
  const fieldError = (name: string) => (error instanceof ApiError ? error.fieldMessage(name) : undefined);
  return (
    <form className="address-form" onSubmit={submit}>
      <div className="field">
        <label htmlFor="a-line1">Address line 1</label>
        <input id="a-line1" className="input" required value={line1} onChange={(e) => setLine1(e.target.value)} autoComplete="address-line1" aria-invalid={!!fieldError("line1")} />
        {fieldError("line1") ? <span className="field-error">{fieldError("line1")}</span> : null}
      </div>
      <div className="field">
        <label htmlFor="a-line2">Address line 2 <span className="muted">(optional)</span></label>
        <input id="a-line2" className="input" value={line2} onChange={(e) => setLine2(e.target.value)} autoComplete="address-line2" />
      </div>
      <div className="field" style={{ maxWidth: 200 }}>
        <label htmlFor="a-postal">Postal code</label>
        <input id="a-postal" className="input mono" required inputMode="numeric" pattern="\d{6}" maxLength={6} value={postal} onChange={(e) => setPostal(e.target.value)} autoComplete="postal-code" aria-invalid={!!fieldError("postal_code")} />
        <span className="field-hint">6 digits</span>
        {fieldError("postal_code") ? <span className="field-error">{fieldError("postal_code")}</span> : null}
      </div>
      {error && !fieldError("line1") && !fieldError("postal_code") ? <p className="field-error" role="alert">{errorText(error)}</p> : null}
      <div style={{ display: "flex", gap: 8 }}>
        <button type="submit" className="btn btn-sm" disabled={busy}>{busy ? "Saving" : "Save address"}</button>
        {!first ? <button type="button" className="btn btn-sm btn-outline" onClick={() => setOpen(false)}>Cancel</button> : null}
      </div>
    </form>
  );
}
