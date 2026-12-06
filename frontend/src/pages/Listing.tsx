// Category and search results: filters (sidebar, bottom sheet on mobile), sort,
// result count and a grid / dense table toggle.
import { useMemo, useState } from "react";
import { Link, useParams, useSearchParams } from "react-router-dom";
import { shop } from "../api/endpoints";
import type { CatalogueItem, HandlingCategory } from "../api/types";
import { AddToCartButton } from "../components/AddToCart";
import { EmptyState, ErrorState, GridSkeleton, TableSkeleton } from "../components/Feedback";
import { FilterIcon, GridIcon, ListIcon, SortIcon } from "../components/Icons";
import { Sheet } from "../components/Overlay";
import { ProductCard } from "../components/ProductCard";
import { StockStatus } from "../components/Status";
import { ALL_PRODUCTS, CLEARANCE, HANDLING_LABEL, applyFacets, inType, readFacets, specOptions, stockState, type Facets } from "../lib/catalogue";
import { grams, money, num } from "../lib/format";
import { useApi } from "../lib/useApi";
import { useCatalogue } from "../state/catalogue";
import NotFound from "./NotFound";

type SortKey = "match" | "code" | "name" | "weight" | "stock" | "price";
type SortDir = "asc" | "desc";

const SORTS: { value: string; label: string }[] = [
  { value: "match", label: "Best match" },
  { value: "price-asc", label: "Price, low to high" },
  { value: "price-desc", label: "Price, high to low" },
  { value: "stock-desc", label: "Stock, most first" },
  { value: "code-asc", label: "Part number, A to Z" },
];

const HANDLING: HandlingCategory[] = ["STANDARD", "FRAGILE", "BATTERY"];

/** /c/<type slug> lists that type and every type below it; /c/all and /c/clearance are fixed pages. */
export function CategoryPage() {
  const { section: slug = "" } = useParams();
  const catalogue = useCatalogue();
  const type = catalogue.taxonomy.get(slug);
  const fixed = [ALL_PRODUCTS, CLEARANCE].find((p) => p.slug === slug);
  if (!type && !fixed && !catalogue.loading && !catalogue.error) return <NotFound />;

  const items = !catalogue.items || (!type && !fixed) ? undefined
    : fixed === CLEARANCE ? []
    : type ? inType(catalogue.items, catalogue.taxonomy, type.slug)
    : catalogue.items;
  const parents = type ? catalogue.taxonomy.path(type.slug).slice(0, -1) : [];
  return (
    <Results
      title={type?.name ?? fixed?.label ?? ""}
      crumbs={parents.map((t) => ({ label: t.name, to: `/c/${t.slug}` }))}
      typeSlug={type?.slug}
      clearance={fixed === CLEARANCE}
      items={items}
      loading={catalogue.loading}
      error={catalogue.error}
      onRetry={catalogue.reload}
    />
  );
}

export function SearchPage() {
  const [params] = useSearchParams();
  const q = params.get("q")?.trim() ?? "";
  const result = useApi((signal) => shop.catalogue(q, signal), [q]);
  return (
    <Results
      title={q ? `Results for “${q}”` : "All parts"}
      query={q}
      items={result.data}
      loading={result.loading}
      error={result.error}
      onRetry={result.reload}
    />
  );
}

function Results({ title, crumbs = [], typeSlug, clearance = false, query, items, loading, error, onRetry }: {
  title: string;
  crumbs?: { label: string; to: string }[];
  typeSlug?: string;
  clearance?: boolean;
  query?: string;
  items: CatalogueItem[] | undefined;
  loading: boolean;
  error: Error | undefined;
  onRetry: () => void;
}) {
  const [params, setParams] = useSearchParams();
  const [sheetOpen, setSheetOpen] = useState(false);

  const view = params.get("view") === "list" ? "list" : "grid";
  const sort = params.get("sort") ?? "match";
  const inStock = params.get("instock") === "1";
  const lowOnly = params.get("stock") === "low";
  const handling = (params.get("handling")?.split(",").filter(Boolean) ?? []) as HandlingCategory[];
  const min = params.get("min") ?? "";
  const max = params.get("max") ?? "";
  const facets = readFacets(params);

  const update = (changes: Record<string, string | null>) => {
    const next = new URLSearchParams(params);
    for (const [key, value] of Object.entries(changes)) {
      if (value === null || value === "") next.delete(key);
      else next.set(key, value);
    }
    setParams(next, { replace: true });
  };

  const filtered = useMemo(() => {
    if (!items) return undefined;
    const lo = min ? Number(min) : -Infinity;
    const hi = max ? Number(max) : Infinity;
    const list = applyFacets(items, facets).filter((i) => {
      if (inStock && i.available <= 0) return false;
      if (lowOnly && stockState(i.available) !== "low") return false;
      if (handling.length && !handling.includes(i.category)) return false;
      const price = Number(i.unit_price);
      return price >= lo && price <= hi;
    });
    const [key, dir] = sort.split("-") as [SortKey, SortDir | undefined];
    if (key === "match") return list;
    const sign = dir === "desc" ? -1 : 1;
    const value = (i: CatalogueItem): number | string =>
      key === "price" ? Number(i.unit_price) : key === "stock" ? i.available : key === "weight" ? i.unit_weight_g : key === "name" ? i.name : i.code;
    return [...list].sort((a, b) => {
      const va = value(a);
      const vb = value(b);
      return (typeof va === "number" ? va - (vb as number) : va.localeCompare(vb as string)) * sign;
    });
    // facets and handling are rebuilt from the URL on every render, so the URL text stands in for them.
  }, [items, inStock, lowOnly, handling.join(), min, max, sort, params.toString()]);

  const activeFilters = Number(inStock) + Number(lowOnly) + handling.length + Number(!!min) + Number(!!max)
    + facets.brands.length + Object.values(facets.specs).reduce((n, v) => n + v.length, 0);
  const clearFilters = () => {
    const next = new URLSearchParams(params);
    for (const key of [...next.keys()]) {
      if (["instock", "stock", "handling", "min", "max", "brand"].includes(key) || key.startsWith("spec.")) next.delete(key);
    }
    setParams(next, { replace: true });
  };

  const filters = (
    <Filters
      typeSlug={typeSlug}
      facets={facets}
      inStock={inStock}
      lowOnly={lowOnly}
      handling={handling}
      min={min}
      max={max}
      items={items}
      update={update}
    />
  );

  return (
    <div className="wrap listing">
      <nav className="crumbs" aria-label="Breadcrumb">
        <Link to="/">Home</Link>
        {crumbs.map((c) => (
          <span key={c.to} style={{ display: "contents" }}>
            <span aria-hidden="true">/</span>
            <Link to={c.to}>{c.label}</Link>
          </span>
        ))}
        <span aria-hidden="true">/</span>
        <span aria-current="page">{title}</span>
      </nav>
      <div className="listing-head">
        <h1>{title}</h1>
        <p className="muted mono small" aria-live="polite">
          {filtered ? `${num(filtered.length)} ${filtered.length === 1 ? "part" : "parts"}` : " "}
        </p>
      </div>

      <div className="listing-body">
        <aside className="filters-side" aria-label="Filters">{filters}</aside>

        <div className="listing-main">
          <div className="toolbar">
            <button type="button" className="btn btn-outline btn-sm filters-btn" onClick={() => setSheetOpen(true)}>
              <FilterIcon size={16} /> Filters{activeFilters ? ` (${activeFilters})` : ""}
            </button>
            <label className="sort">
              <span className="small muted">Sort by</span>
              <select className="select" value={SORTS.some((s) => s.value === sort) ? sort : "match"} onChange={(e) => update({ sort: e.target.value === "match" ? null : e.target.value })}>
                {SORTS.map((s) => <option key={s.value} value={s.value}>{s.label}</option>)}
              </select>
            </label>
            <div className="view-toggle" role="group" aria-label="Layout">
              <button type="button" className="icon-btn" aria-pressed={view === "grid"} aria-label="Grid view" onClick={() => update({ view: null })}>
                <GridIcon size={20} />
              </button>
              <button type="button" className="icon-btn" aria-pressed={view === "list"} aria-label="List view" onClick={() => update({ view: "list" })}>
                <ListIcon size={20} />
              </button>
            </div>
          </div>

          {error ? (
            <ErrorState error={error} onRetry={onRetry} title="Parts did not load" />
          ) : loading || !filtered ? (
            view === "grid" ? <div className="grid"><GridSkeleton count={6} /></div> : <TableSkeleton cols={7} />
          ) : clearance ? (
            <EmptyState title="No clearance lines right now" action={<Link to={`/c/${ALL_PRODUCTS.slug}`} className="btn btn-outline">Shop all products</Link>}>
              End-of-line and open-box parts are listed here when we have them.
            </EmptyState>
          ) : filtered.length === 0 ? (
            <EmptyState
              title="No parts match"
              action={activeFilters ? <button type="button" className="btn btn-outline" onClick={clearFilters}>Clear filters</button> : <Link to={`/c/${ALL_PRODUCTS.slug}`} className="btn btn-outline">Browse all products</Link>}
            >
              {activeFilters ? "No parts match these filters." : query ? `Nothing matches “${query}”. Check the part number, or search a shorter keyword.` : "Nothing is listed in this range yet."}
            </EmptyState>
          ) : view === "grid" ? (
            <div className="grid">
              {filtered.map((item) => <ProductCard key={item.code} item={item} />)}
            </div>
          ) : (
            <PartsTable items={filtered} sort={sort} onSort={(key) => {
              const [current, dir] = sort.split("-");
              const nextDir = current === key && dir === "asc" ? "desc" : "asc";
              update({ sort: `${key}-${nextDir}` });
            }} />
          )}
        </div>
      </div>

      <Sheet
        open={sheetOpen}
        onClose={() => setSheetOpen(false)}
        title="Filters"
        footer={
          <>
            <button type="button" className="btn btn-outline" onClick={clearFilters}>Clear</button>
            <button type="button" className="btn" onClick={() => setSheetOpen(false)}>
              Show {filtered ? num(filtered.length) : ""} parts
            </button>
          </>
        }
      >
        {filters}
      </Sheet>
    </div>
  );
}

function Filters({ typeSlug, facets, inStock, lowOnly, handling, min, max, items, update }: {
  typeSlug?: string;
  facets: Facets;
  inStock: boolean;
  lowOnly: boolean;
  handling: HandlingCategory[];
  min: string;
  max: string;
  items: CatalogueItem[] | undefined;
  update: (changes: Record<string, string | null>) => void;
}) {
  const { taxonomy, items: everything } = useCatalogue();
  const count = (c: HandlingCategory) => items?.filter((i) => i.category === c).length ?? 0;

  // Range: the top-level type this page sits under, and the types below it.
  const root = typeSlug ? taxonomy.path(typeSlug)[0] : undefined;
  const range = root ? taxonomy.children(root.slug) : [];
  const inRange = (slug: string) => (everything ? inType(everything, taxonomy, slug).length : 0);

  // Brand and spec options, each counted with the other picks applied.
  const list = items ?? [];
  const brandCounts = new Map<string, number>();
  for (const i of applyFacets(list, facets, "brand")) if (i.brand) brandCounts.set(i.brand, (brandCounts.get(i.brand) ?? 0) + 1);
  const listed = [...new Set(list.map((i) => i.brand).filter((b): b is string => !!b))];
  const unlisted = facets.brands.filter((b) => !listed.some((x) => x.toLowerCase() === b.toLowerCase()));
  const brands = [...listed, ...unlisted].sort((a, b) => a.localeCompare(b));
  const pickedBrand = (b: string) => facets.brands.some((x) => x.toLowerCase() === b.toLowerCase());
  // The type's filterable specs, plus any spec picked in the URL on a page without that type (so it can be cleared).
  const specFields = (taxonomy.get(typeSlug)?.spec_fields ?? []).filter((f) => f.filterable);
  for (const key of Object.keys(facets.specs)) {
    const field = taxonomy.types.flatMap((t) => t.spec_fields).find((f) => f.key === key);
    if (field && !specFields.some((f) => f.key === key)) specFields.push(field);
  }

  const toggle = (param: string, current: string[], value: string, on: boolean) => {
    const next = on ? [...current, value] : current.filter((v) => v.toLowerCase() !== value.toLowerCase());
    update({ [param]: next.join(",") || null });
  };

  return (
    <div className="filters">
      {root && range.length ? (
        <fieldset>
          <legend>Range</legend>
          <ul className="filter-links">
            <li><Link to={`/c/${root.slug}`} aria-current={typeSlug === root.slug ? "true" : undefined}>All {root.name.toLowerCase()}</Link></li>
            {range.map((t) => (
              <li key={t.slug}>
                <Link to={`/c/${t.slug}`} aria-current={typeSlug === t.slug ? "true" : undefined}>
                  {t.name} <span className="muted mono small">({inRange(t.slug)})</span>
                </Link>
              </li>
            ))}
          </ul>
        </fieldset>
      ) : null}
      {brands.length > 1 || facets.brands.length ? (
        <fieldset>
          <legend>Brand</legend>
          {brands.map((b) => (
            <label className="check" key={b}>
              <input type="checkbox" checked={pickedBrand(b)} onChange={(e) => toggle("brand", facets.brands, b, e.target.checked)} />
              <span>{b} <span className="muted mono small">({brandCounts.get(b) ?? 0})</span></span>
            </label>
          ))}
        </fieldset>
      ) : null}
      {specFields.map((field) => {
        const picked = facets.specs[field.key] ?? [];
        const counts = new Map(specOptions(applyFacets(list, facets, field.key), field).map((o) => [o.key, o.count]));
        const options = specOptions(list, field);
        if (options.length < 2 && !picked.length) return null;
        return (
          <fieldset key={field.key}>
            <legend>{field.label}</legend>
            {options.map((o) => (
              <label className="check" key={o.key}>
                <input type="checkbox" checked={picked.includes(o.key)} onChange={(e) => toggle(`spec.${field.key}`, picked, o.key, e.target.checked)} />
                <span>{o.label} <span className="muted mono small">({counts.get(o.key) ?? 0})</span></span>
              </label>
            ))}
          </fieldset>
        );
      })}
      <fieldset>
        <legend>Availability</legend>
        <label className="check">
          <input type="checkbox" checked={inStock} onChange={(e) => update({ instock: e.target.checked ? "1" : null })} />
          In stock only
        </label>
        <label className="check">
          <input type="checkbox" checked={lowOnly} onChange={(e) => update({ stock: e.target.checked ? "low" : null })} />
          Low stock
        </label>
      </fieldset>
      <fieldset>
        <legend>Handling</legend>
        {HANDLING.map((c) => (
          <label className="check" key={c}>
            <input
              type="checkbox"
              checked={handling.includes(c)}
              onChange={(e) => {
                const next = e.target.checked ? [...handling, c] : handling.filter((h) => h !== c);
                update({ handling: next.join(",") || null });
              }}
            />
            <span>{HANDLING_LABEL[c]} <span className="muted mono small">({count(c)})</span></span>
          </label>
        ))}
      </fieldset>
      <fieldset>
        <legend>Unit price (S$)</legend>
        <div className="price-range">
          <label>
            <span className="visually-hidden">Minimum price</span>
            <input className="input mono" inputMode="decimal" placeholder="Min" value={min} onChange={(e) => update({ min: e.target.value.replace(/[^\d.]/g, "") })} />
          </label>
          <span aria-hidden="true">to</span>
          <label>
            <span className="visually-hidden">Maximum price</span>
            <input className="input mono" inputMode="decimal" placeholder="Max" value={max} onChange={(e) => update({ max: e.target.value.replace(/[^\d.]/g, "") })} />
          </label>
        </div>
      </fieldset>
    </div>
  );
}

function PartsTable({ items, sort, onSort }: { items: CatalogueItem[]; sort: string; onSort: (key: SortKey) => void }) {
  const [key, dir] = sort.split("-");
  const head = (k: SortKey, label: string, numeric = false) => {
    const active = key === k;
    return (
      <th scope="col" className={numeric ? "num" : undefined} aria-sort={active ? (dir === "desc" ? "descending" : "ascending") : "none"}>
        <button type="button" className="sort-btn" onClick={() => onSort(k)}>
          {label}
          <SortIcon dir={active ? (dir as "asc" | "desc") : null} />
        </button>
      </th>
    );
  };
  return (
    <div className="table-wrap">
      <table className="table parts-table">
        <caption className="visually-hidden">Parts, sortable by column</caption>
        <thead>
          <tr>
            {head("code", "Part number")}
            {head("name", "Description")}
            <th scope="col">Handling</th>
            {head("weight", "Weight", true)}
            {head("stock", "Stock")}
            {head("price", "Unit price", true)}
            <th scope="col"><span className="visually-hidden">Add to cart</span></th>
          </tr>
        </thead>
        <tbody>
          {items.map((item) => (
            <tr key={item.code}>
              <td className="mono" style={{ fontWeight: 600 }}><Link to={`/p/${encodeURIComponent(item.code)}`}>{item.code}</Link></td>
              <td>{item.name}</td>
              <td className="small">{HANDLING_LABEL[item.category]}</td>
              <td className="num">{grams(item.unit_weight_g)}</td>
              <td><StockStatus available={item.available} /></td>
              <td className="num" style={{ fontWeight: 600 }}>{money(item.unit_price)}</td>
              <td><AddToCartButton code={item.code} available={item.available} size="sm" /></td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
