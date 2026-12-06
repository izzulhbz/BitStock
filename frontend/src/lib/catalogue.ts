// Display rules for catalogue data: stock state, handling labels, the category tree, specs and filters.
import type { CatalogueItem, HandlingCategory, OrderStatus, ProductType, SpecField, SpecValue } from "../api/types";
import { grams, num } from "./format";

/** The storefront calls a line "low" at or below this many units (the public API has no reorder point). */
export const LOW_STOCK_AT = 20;

export type StockState = "in" | "low" | "out";

export function stockState(available: number): StockState {
  if (available <= 0) return "out";
  return available <= LOW_STOCK_AT ? "low" : "in";
}

export function stockText(available: number): string {
  const state = stockState(available);
  if (state === "out") return "Out of stock";
  if (state === "low") return `Only ${num(available)} left`;
  return `${num(available)} in stock`;
}

export const HANDLING_LABEL: Record<HandlingCategory, string> = {
  STANDARD: "Standard",
  FRAGILE: "Fragile",
  BATTERY: "Lithium battery",
};

// ---------------------------------------------------------------- categories
// The category tree comes from GET /api/shop/product-types/. A type's page lists the
// parts of that type and every type below it, the same way the API's ?type= does.

export interface Taxonomy {
  types: ProductType[];
  get: (slug: string | null | undefined) => ProductType | undefined;
  /** Types directly under slug; null gives the top level. */
  children: (slug: string | null) => ProductType[];
  /** The type and its parents, top level first. */
  path: (slug: string) => ProductType[];
  /** The slug and every slug below it. */
  subtree: (slug: string) => Set<string>;
}

export function buildTaxonomy(types: ProductType[]): Taxonomy {
  const bySlug = new Map(types.map((t) => [t.slug, t]));
  const kids = new Map<string | null, ProductType[]>();
  for (const t of types) kids.set(t.parent_slug, [...(kids.get(t.parent_slug) ?? []), t]);
  const children = (slug: string | null) => kids.get(slug) ?? [];
  const path = (slug: string) => {
    const out: ProductType[] = [];
    for (let t = bySlug.get(slug); t; t = t.parent_slug ? bySlug.get(t.parent_slug) : undefined) out.unshift(t);
    return out;
  };
  const subtree = (slug: string) => {
    const out = new Set<string>([slug]);
    const walk = (s: string) => children(s).forEach((c) => { out.add(c.slug); walk(c.slug); });
    walk(slug);
    return out;
  };
  return { types, get: (slug) => (slug ? bySlug.get(slug) : undefined), children, path, subtree };
}

/** Listing pages that are not a product type. */
export const ALL_PRODUCTS = { slug: "all", label: "All products" };
export const CLEARANCE = { slug: "clearance", label: "Clearance" };

/** Editorial picks shown in a top-level type's menu: a featured type under it. */
export const MENU_FEATURE: Record<string, { slug: string; title: string; caption: string }> = {
  components: { slug: "graphics-cards", title: "Graphics cards", caption: "Serial-tracked, boxed" },
  peripherals: { slug: "monitors", title: "Monitors", caption: "Double-boxed delivery" },
  accessories: { slug: "cables", title: "USB-C cables", caption: "100W, braided" },
};

export function inType(items: CatalogueItem[], taxonomy: Taxonomy, slug: string): CatalogueItem[] {
  const slugs = taxonomy.subtree(slug);
  return items.filter((i) => slugs.has(i.type_slug));
}

// ---------------------------------------------------------------- specs

/** How a value is compared and written in the URL: yes / no for booleans, lower case text otherwise. */
export function specKey(value: SpecValue): string {
  if (typeof value === "boolean") return value ? "yes" : "no";
  return String(value).trim().toLowerCase();
}

export function formatSpec(value: SpecValue, field?: SpecField): string {
  if (typeof value === "boolean") return value ? "Yes" : "No";
  if (typeof value === "number") return field?.unit ? `${num(value)} ${field.unit}` : num(value);
  return value;
}

/** Up to three short specs for cards, e.g. "16 GB · GeForce RTX 4060 Ti". A true yes/no spec shows its label. */
/** What sets this SKU apart from the product's other SKUs, e.g. "16 GB" or "Black · 1 m"; "" when nothing does. */
export function variantText(item: CatalogueItem, fields: SpecField[]): string {
  const variant = item.variant ?? {};
  const keys = Object.keys(variant);
  if (!keys.length) return "";
  const byKey = new Map(fields.map((f) => [f.key, f]));
  // in the type's spec order, then anything the type does not list
  const ordered = [...fields.map((f) => f.key).filter((k) => k in variant), ...keys.filter((k) => !byKey.has(k))];
  return ordered
    .map((k) => {
      const field = byKey.get(k);
      const value = variant[k];
      return field && value === true ? field.label : formatSpec(value, field);
    })
    .join(" · ");
}

/** Up to three specs for a product card, leaving out the variant (the card shows that on its own line). */
export function cardSpecs(item: CatalogueItem, fields: SpecField[]): string[] {
  const out: string[] = [];
  for (const field of fields) {
    const value = item.specs[field.key];
    if (value === undefined || value === false || field.key in (item.variant ?? {})) continue;
    out.push(value === true ? field.label : formatSpec(value, field));
    if (out.length === 3) break;
  }
  return out.length ? out : [grams(item.unit_weight_g)];
}

export function warrantyText(months: number): string {
  if (months <= 0) return "No manufacturer warranty";
  if (months % 12 === 0) return months === 12 ? "1 year" : `${months / 12} years`;
  return `${months} months`;
}

/** Shopper's picks from the URL: brand=A,B and spec.<key>=a,b (any value of a key, every key). */
export interface Facets {
  brands: string[];
  specs: Record<string, string[]>;
}

export function readFacets(params: URLSearchParams): Facets {
  const split = (v: string | null) => (v ?? "").split(",").map((x) => x.trim()).filter(Boolean);
  const specs: Record<string, string[]> = {};
  params.forEach((value, key) => {
    if (key.startsWith("spec.") && split(value).length) specs[key.slice(5)] = split(value).map((x) => x.toLowerCase());
  });
  return { brands: split(params.get("brand")), specs };
}

/** Items that pass every facet; skip names one facet ("brand" or a spec key) so its own counts stay useful. */
export function applyFacets(items: CatalogueItem[], facets: Facets, skip?: string): CatalogueItem[] {
  const brands = facets.brands.map((b) => b.toLowerCase());
  return items.filter((item) => {
    if (skip !== "brand" && brands.length && !brands.includes((item.brand ?? "").toLowerCase())) return false;
    return Object.entries(facets.specs).every(([key, wanted]) => {
      if (key === skip) return true;
      const value = item.specs[key];
      return value !== undefined && wanted.includes(specKey(value));
    });
  });
}

/** Distinct values of one spec among items, with counts, in a sensible order. */
export function specOptions(items: CatalogueItem[], field: SpecField): { key: string; label: string; count: number }[] {
  const seen = new Map<string, { value: SpecValue; count: number }>();
  for (const item of items) {
    const value = item.specs[field.key];
    if (value === undefined) continue;
    const key = specKey(value);
    const entry = seen.get(key);
    if (entry) entry.count += 1;
    else seen.set(key, { value, count: 1 });
  }
  return [...seen.entries()]
    .sort(([, a], [, b]) =>
      typeof a.value === "number" && typeof b.value === "number" ? a.value - b.value
      : typeof a.value === "boolean" ? (a.value ? -1 : 1)
      : String(a.value).localeCompare(String(b.value)))
    .map(([key, { value, count }]) => ({ key, label: formatSpec(value, field), count }));
}

// ---------------------------------------------------------------- order status
export type StatusTone = "pending" | "processing" | "shipped" | "delivered" | "cancelled";

export function orderStatus(status: OrderStatus): { label: string; tone: StatusTone } {
  switch (status) {
    case "PENDING_PAYMENT":
      return { label: "Pending", tone: "pending" };
    case "PAID":
    case "PICKING":
    case "PACKED":
      return { label: "Processing", tone: "processing" };
    case "PARTLY_DESPATCHED":
      return { label: "Partly shipped", tone: "shipped" };
    case "DESPATCHED":
      return { label: "Shipped", tone: "shipped" };
    case "DELIVERED":
      return { label: "Delivered", tone: "delivered" };
    case "CANCELLED":
      return { label: "Cancelled", tone: "cancelled" };
  }
}

export const LINE_STATUS_LABEL: Record<string, string> = {
  RESERVED: "Reserved",
  BACK_ORDERED: "Back-ordered",
  PICKED: "Picked",
  PACKED: "Packed",
  DESPATCHED: "Shipped",
  DELIVERED: "Delivered",
  CANCELLED: "Cancelled",
  UNOBTAINABLE: "Unobtainable",
};

export const DELIVERY_LABEL: Record<string, string> = {
  NEXT_DAY: "Next day",
  THREE_DAY: "Three day",
  ONE_WEEK: "One week",
};
