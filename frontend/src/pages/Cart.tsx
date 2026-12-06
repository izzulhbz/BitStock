import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { EmptyState, ErrorState, Notice, TableSkeleton, errorText } from "../components/Feedback";
import { TrashIcon } from "../components/Icons";
import { ItemName, useItemLabel } from "../components/ItemName";
import { ImagePlaceholder } from "../components/Media";
import { QtyStepper } from "../components/QtyStepper";
import { StockStatus } from "../components/Status";
import { money, num } from "../lib/format";
import { useAuth } from "../state/auth";
import { useCart, type CartLine } from "../state/cart";

export default function Cart() {
  const cart = useCart();
  const { session } = useAuth();
  const navigate = useNavigate();

  if (cart.error && !cart.lines) {
    return <div className="wrap"><PageTitle /><ErrorState error={cart.error} onRetry={cart.reload} title="Cart did not load" /></div>;
  }
  if (cart.loading || !cart.lines) {
    return <div className="wrap"><PageTitle /><TableSkeleton rows={3} cols={4} /></div>;
  }
  if (!cart.lines.length && !cart.unobtainable.length) {
    return (
      <div className="wrap">
        <PageTitle />
        <EmptyState title="Your cart is empty" action={<Link to="/search" className="btn">Browse parts</Link>}>
          Search for a part, or browse by category.
        </EmptyState>
      </div>
    );
  }

  const short = cart.lines.filter((l) => l.qty > l.available);

  return (
    <div className="wrap">
      <PageTitle count={cart.count} />
      <div className="cart-layout">
        <div>
          {cart.unobtainable.length ? (
            <Notice tone="warn" title="No longer sold">
              {cart.unobtainable.map((code) => (
                <span key={code} style={{ display: "flex", gap: 16, alignItems: "center", marginTop: 4 }}>
                  <span className="mono">{code}</span>
                  <button type="button" className="text-link small" onClick={() => cart.remove(code)}>Remove</button>
                </span>
              ))}
            </Notice>
          ) : null}
          <ul className="cart-lines" aria-label="Items in your cart">
            {cart.lines.map((line) => <CartRow key={line.code} line={line} />)}
          </ul>
        </div>

        <aside className="summary" aria-labelledby="summary-title">
          <h2 id="summary-title">Order summary</h2>
          <dl className="totals">
            <div><dt>Subtotal ({num(cart.count)} items)</dt><dd className="mono">{money(cart.subtotal.toFixed(2))}</dd></div>
            <div><dt>Delivery</dt><dd className="muted small">Chosen at checkout</dd></div>
            <div><dt>GST (9%)</dt><dd className="muted small">Added at checkout</dd></div>
          </dl>
          {short.length ? (
            <Notice tone="warn">
              {short.length === 1 ? "One line is" : `${short.length} lines are`} short of stock. Reduce the quantity, or accept a back-order at checkout.
            </Notice>
          ) : null}
          <button
            type="button"
            className="btn btn-cta btn-block"
            disabled={!cart.lines.length}
            onClick={() => navigate(session.kind === "customer" ? "/checkout" : "/sign-in?next=/checkout")}
          >
            Checkout
          </button>
          {session.kind !== "customer" ? (
            <p className="small muted">You will sign in or create an account before paying. Your cart comes with you.</p>
          ) : null}
          <Link to="/search" className="text-link small">Continue shopping</Link>
        </aside>
      </div>
    </div>
  );
}

function PageTitle({ count }: { count?: number }) {
  return (
    <div className="page-head">
      <h1>Cart</h1>
      {count ? <p className="mono muted small">{num(count)} {count === 1 ? "item" : "items"}</p> : null}
    </div>
  );
}

function CartRow({ line }: { line: CartLine }) {
  const cart = useCart();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string>();

  const run = async (fn: () => Promise<void>) => {
    setBusy(true);
    setError(undefined);
    try {
      await fn();
    } catch (err) {
      setError(errorText(err));
    } finally {
      setBusy(false);
    }
  };

  const shortBy = line.qty - line.available;
  const label = useItemLabel()(line.code, line.name);
  const href = `/p/${encodeURIComponent(line.code)}`;

  return (
    <li className="cart-line" aria-busy={busy}>
      <Link to={href} tabIndex={-1} aria-hidden="true" className="cart-thumb">
        <ImagePlaceholder alt="" name={`product/${line.code}.jpg`} ratio="1 / 1" />
      </Link>
      <div className="cart-line-main">
        <ItemName code={line.code} name={line.name} href={href} />
        <StockStatus available={line.available} />
        {shortBy > 0 ? (
          <p className="small stock-low" role="status">
            {line.available > 0
              ? `Only ${num(line.available)} available. ${num(shortBy)} would be back-ordered.`
              : "None in stock. The whole line would be back-ordered."}
          </p>
        ) : null}
        {error ? <p className="field-error" role="alert">{error}</p> : null}
      </div>
      <div className="cart-line-qty">
        <QtyStepper size="sm" value={line.qty} onChange={(q) => run(() => cart.setQty(line.code, q))} disabled={busy} label={`Quantity of ${label}`} />
        <button type="button" className="icon-btn" aria-label={`Remove ${label}`} onClick={() => run(() => cart.remove(line.code))} disabled={busy}>
          <TrashIcon size={18} />
        </button>
      </div>
      <div className="cart-line-price">
        <span className="mono small muted">{money(line.unit_price)} each</span>
        <span className="price">{money(line.line_total)}</span>
      </div>
    </li>
  );
}
