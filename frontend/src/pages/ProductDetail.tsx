import { useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { shop } from "../api/endpoints";
import { AddToCartButton } from "../components/AddToCart";
import { EmptyState, ErrorState, Skeleton, errorText } from "../components/Feedback";
import { ImagePlaceholder, imageUrl } from "../components/Media";
import { ProductCard } from "../components/ProductCard";
import { QtyStepper } from "../components/QtyStepper";
import { SpecTable } from "../components/SpecTable";
import { Badge, StockStatus } from "../components/Status";
import { HANDLING_LABEL, formatSpec, variantText, warrantyText } from "../lib/catalogue";
import { grams, money, num } from "../lib/format";
import { useApi } from "../lib/useApi";
import { useCart } from "../state/cart";
import { useCatalogue } from "../state/catalogue";

const HANDLING_NOTE = {
  STANDARD: "Ships in a standard carton.",
  FRAGILE: "Double-boxed with protective packing.",
  BATTERY: "Lithium battery: ships by road only, labelled UN3481.",
};

export default function ProductDetail() {
  const { code = "" } = useParams();
  const navigate = useNavigate();
  const cart = useCart();
  const catalogue = useCatalogue();
  const { data, error, loading, reload } = useApi((signal) => shop.catalogue(code, signal), [code]);
  const item = data?.find((i) => i.code.toUpperCase() === code.toUpperCase());
  const [qty, setQty] = useState(1);
  const [tab, setTab] = useState<"specs" | "datasheet" | "alternatives">("specs");
  const [buyError, setBuyError] = useState<string>();

  if (error) return <div className="wrap"><ErrorState error={error} onRetry={reload} title="Part did not load" /></div>;
  if (loading) return <DetailSkeleton />;
  if (!item) {
    return (
      <div className="wrap" style={{ paddingTop: 48 }}>
        <EmptyState title="Part not found" action={<Link to={`/search?q=${encodeURIComponent(code)}`} className="btn btn-outline">Search for {code}</Link>}>
          {code} is not in the catalogue, or is no longer sold.
        </EmptyState>
      </div>
    );
  }

  const crumbs = catalogue.taxonomy.path(item.type_slug);
  const type = catalogue.taxonomy.get(item.type_slug);
  const specRows = (type?.spec_fields ?? [])
    .filter((f) => item.specs[f.key] !== undefined)
    .map((f): [string, string] => [f.label, formatSpec(item.specs[f.key], f)]);
  const variant = variantText(item, type?.spec_fields ?? []);
  const title = variant ? `${item.name}, ${variant}` : item.name;
  // Other parts of the same type, other sizes of this product first.
  const alternatives = (catalogue.items ?? [])
    .filter((i) => i.code !== item.code && i.type_slug === item.type_slug)
    .sort((a, b) => Number(b.name === item.name) - Number(a.name === item.name));
  const maxQty = Math.max(1, item.available);
  // With no photos yet, three stand-ins show where extra angles go; once there is a main photo,
  // only the angles that exist.
  const thumbs = imageUrl(`product/${item.code}-1.jpg`)
    ? [1, 2, 3].filter((n) => imageUrl(`product/${item.code}-${n}.jpg`))
    : [1, 2, 3];

  const buyNow = async () => {
    setBuyError(undefined);
    try {
      await cart.add(item.code, qty);
      navigate("/checkout");
    } catch (err) {
      setBuyError(errorText(err));
    }
  };

  return (
    <div className="wrap">
      <nav className="crumbs" aria-label="Breadcrumb">
        <Link to="/">Home</Link>
        {crumbs.map((t) => (
          <span key={t.slug} style={{ display: "contents" }}>
            <span aria-hidden="true">/</span>
            <Link to={`/c/${t.slug}`}>{t.name}</Link>
          </span>
        ))}
        <span aria-hidden="true">/</span>
        <span aria-current="page">{item.name}</span>
      </nav>

      <div className="pdp">
        <div className="pdp-gallery">
          <ImagePlaceholder alt={title} name={`product/${item.code}-1.jpg`} ratio="1 / 1" showLabel />
          {thumbs.length > 1 ? (
            <div className="pdp-thumbs" aria-label="More images">
              {thumbs.map((n) => (
                <ImagePlaceholder key={n} alt="" name={`product/${item.code}-${n}.jpg`} ratio="1 / 1" />
              ))}
            </div>
          ) : null}
        </div>

        <div className="pdp-info">
          <p className="eyebrow">{item.brand ?? type?.name ?? "BitStock"}</p>
          <div>
            <h1 className="pdp-title">{item.name}</h1>
            {variant ? <p className="pdp-variant">{variant}</p> : null}
            <p className="sku-code">SKU: <span className="mono">{item.code}</span></p>
          </div>
          <div className="pdp-badges">
            {item.category !== "STANDARD" ? <Badge>{HANDLING_LABEL[item.category]}</Badge> : null}
          </div>

          <div className="pdp-stock">
            <StockStatus available={item.available} extra={item.available > 0 ? "Ships today if paid by 2pm" : undefined} />
          </div>

          <div className="pdp-price">
            <span className="price" style={{ fontSize: 32 }}>{money(item.unit_price)}</span>
            <span className="price-unit">each, excl. 9% GST</span>
          </div>

          <table className="breaks">
            <caption className="visually-hidden">Price by quantity</caption>
            <thead><tr><th scope="col">Qty</th><th scope="col" className="num">Unit price</th><th scope="col" className="num">You pay</th></tr></thead>
            <tbody>
              <tr><td className="mono">1+</td><td className="num">{money(item.unit_price)}</td><td className="num">{money((Number(item.unit_price) * qty).toFixed(2))} <span className="muted">for {num(qty)}</span></td></tr>
            </tbody>
          </table>

          <div className="buy-row">
            <QtyStepper value={qty} onChange={setQty} max={maxQty} disabled={item.available <= 0} />
            <AddToCartButton code={item.code} qty={qty} available={item.available} />
          </div>
          {item.available > 0 && qty >= item.available ? <p className="small muted">That is all the stock we hold.</p> : null}
          <button type="button" className="btn btn-cta btn-block" onClick={buyNow} disabled={item.available <= 0}>Buy now</button>
          {buyError ? <p className="field-error" role="alert">{buyError}</p> : null}

          <ul className="pdp-facts small">
            <li>{HANDLING_NOTE[item.category]}</li>
            <li>{item.warranty_months > 0 ? `${warrantyText(item.warranty_months)} manufacturer warranty.` : "No manufacturer warranty."}</li>
            <li>Next-day, three-day or one-week delivery in Singapore.</li>
            <li><Link to="/returns" className="text-link">Returns within 30 days</Link> of delivery.</li>
          </ul>
        </div>
      </div>

      <section className="pdp-tabs section" style={{ marginTop: 80 }}>
        <div className="tabs" role="tablist" aria-label="Part information">
          {([
            ["specs", "Specifications"],
            ["datasheet", "Manuals and drivers"],
            ["alternatives", `Alternatives (${alternatives.length})`],
          ] as const).map(([key, label]) => (
            <button key={key} type="button" role="tab" id={`tab-${key}`} aria-controls={`panel-${key}`} aria-selected={tab === key} className="tab" onClick={() => setTab(key)}>
              {label}
            </button>
          ))}
        </div>
        <div role="tabpanel" id={`panel-${tab}`} aria-labelledby={`tab-${tab}`} className="tab-panel">
          {tab === "specs" ? (
            <div className="spec-cols">
              <SpecTable caption="Specifications" rows={[
                ["SKU", item.code],
                ...(item.brand ? [["Brand", item.brand] as [string, string]] : []),
                ...(type ? [["Category", type.name] as [string, string]] : []),
                ...specRows,
                ["Warranty", warrantyText(item.warranty_months)],
                ["Unit weight", grams(item.unit_weight_g)],
              ]} />
              <SpecTable caption="Shipping" rows={[
                ["Handling class", HANDLING_LABEL[item.category]],
                ["Available now", num(item.available)],
                ["Unit price", `${money(item.unit_price)} excl. GST`],
              ]} />
            </div>
          ) : tab === "datasheet" ? (
            <p className="muted">No manual or driver download is on file for {title}. Check the maker's support site.</p>
          ) : alternatives.length ? (
            <div className="grid grid-4">
              {alternatives.map((alt) => <ProductCard key={alt.code} item={alt} />)}
            </div>
          ) : (
            <p className="muted">No alternative parts listed for {title}.</p>
          )}
        </div>
      </section>
    </div>
  );
}

function DetailSkeleton() {
  return (
    <div className="wrap" aria-busy="true">
      <span className="visually-hidden" role="status">Loading part</span>
      <div className="pdp" style={{ paddingTop: 56 }}>
        <Skeleton style={{ aspectRatio: "1 / 1" }} />
        <div>
          <Skeleton className="sk-line w-40" />
          <Skeleton className="sk-line w-60" style={{ height: 40, marginTop: 16 }} />
          <Skeleton className="sk-line w-80" />
          <Skeleton className="sk-line w-40" style={{ marginTop: 24 }} />
          <Skeleton className="sk-line w-40" style={{ height: 32, marginTop: 24 }} />
          <Skeleton style={{ height: 48, marginTop: 32 }} />
          <Skeleton style={{ height: 48, marginTop: 16 }} />
        </div>
      </div>
    </div>
  );
}
