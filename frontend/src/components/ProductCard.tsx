import { useState } from "react";
import { Link } from "react-router-dom";
import type { CatalogueItem } from "../api/types";
import { HANDLING_LABEL, cardSpecs, formatSpec, variantText, warrantyText } from "../lib/catalogue";
import { grams, money } from "../lib/format";
import { useCatalogue } from "../state/catalogue";
import { AddToCartButton } from "./AddToCart";
import { ImagePlaceholder } from "./Media";
import { Modal } from "./Overlay";
import { QtyStepper } from "./QtyStepper";
import { SpecTable } from "./SpecTable";
import { Badge, StockStatus } from "./Status";

export function ProductCard({ item }: { item: CatalogueItem }) {
  const [quick, setQuick] = useState(false);
  const href = `/p/${encodeURIComponent(item.code)}`;
  const type = useCatalogue().taxonomy.get(item.type_slug);
  const fields = type?.spec_fields ?? [];
  const variant = variantText(item, fields);

  return (
    <article className="card">
      <div className="card-media">
        <Link to={href} tabIndex={-1} aria-hidden="true">
          <ImagePlaceholder alt="" name={`product/${item.code}.jpg`} />
        </Link>
        <div className="card-badges">
          {item.available <= 0 ? <Badge tone="muted">Sold out</Badge> : null}
          {item.category === "BATTERY" ? <Badge>Road only</Badge> : null}
          {item.category === "FRAGILE" ? <Badge>Fragile</Badge> : null}
        </div>
        <button type="button" className="btn btn-sm quick-view" onClick={() => setQuick(true)}>
          Quick view
        </button>
      </div>
      <div className="card-body">
        <span className="card-maker">{item.brand ?? type?.name ?? "BitStock"}</span>
        <h3 className="card-title">
          <Link to={href}>
            {item.name}
            {variant ? <span className="visually-hidden">, {variant}</span> : null}
          </Link>
        </h3>
        {variant ? <p className="card-variant" aria-hidden="true">{variant}</p> : null}
        <p className="card-specs">{cardSpecs(item, fields).join(" · ")}</p>
        <StockStatus available={item.available} />
        <p className="card-price">
          <span className="price">{money(item.unit_price)}</span>
          <span className="price-unit">each</span>
        </p>
      </div>
      <QuickView item={item} open={quick} onClose={() => setQuick(false)} />
    </article>
  );
}

function QuickView({ item, open, onClose }: { item: CatalogueItem; open: boolean; onClose: () => void }) {
  const [qty, setQty] = useState(1);
  const fields = useCatalogue().taxonomy.get(item.type_slug)?.spec_fields ?? [];
  const specRows = fields
    .filter((f) => item.specs[f.key] !== undefined)
    .slice(0, 4)
    .map((f): [string, string] => [f.label, formatSpec(item.specs[f.key], f)]);
  const variant = variantText(item, fields);
  const title = variant ? `${item.name}, ${variant}` : item.name;
  return (
    <Modal open={open} onClose={onClose} label={`Quick view: ${title}`}>
      <div className="quick">
        <ImagePlaceholder alt={title} name={`product/${item.code}.jpg`} ratio="1 / 1" />
        <div className="quick-info">
          <div>
            <h2 className="quick-title">{item.name}</h2>
            {variant ? <p className="item-variant">{variant}</p> : null}
            <p className="sku-code">SKU: <span className="mono">{item.code}</span></p>
          </div>
          <p className="price" style={{ fontSize: 22 }}>{money(item.unit_price)} <span className="price-unit">each, excl. GST</span></p>
          <StockStatus available={item.available} />
          <SpecTable
            caption="Key specifications"
            rows={[
              ...(item.brand ? [["Brand", item.brand] as [string, string]] : []),
              ...specRows,
              ["Warranty", warrantyText(item.warranty_months)],
              ["Unit weight", grams(item.unit_weight_g)],
              ["Handling", HANDLING_LABEL[item.category]],
            ]}
          />
          <div className="buy-row">
            <QtyStepper value={qty} onChange={setQty} max={Math.max(1, item.available)} disabled={item.available <= 0} />
            <AddToCartButton code={item.code} qty={qty} available={item.available} />
          </div>
          <Link to={`/p/${encodeURIComponent(item.code)}`} className="text-link" onClick={onClose}>
            View full details
          </Link>
        </div>
      </div>
    </Modal>
  );
}
