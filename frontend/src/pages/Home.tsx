import { Link } from "react-router-dom";
import type { CatalogueItem } from "../api/types";
import { ErrorState, GridSkeleton } from "../components/Feedback";
import { ImagePlaceholder } from "../components/Media";
import { HeroCarousel, type HeroSlide } from "../components/HeroCarousel";
import { ProductCard } from "../components/ProductCard";
import { ALL_PRODUCTS, inType, stockState } from "../lib/catalogue";
import { money, num } from "../lib/format";
import { useCatalogue } from "../state/catalogue";

/** The hero's slides: one featured range each. The stock and "from" price come from the live catalogue. */
const FEATURED = [
  { type: "graphics-cards", eyebrow: "Graphics cards", title: "Built for 1440p", cta: "Shop graphics cards", image: "hero/gpu-bench.jpg",
    alt: "Graphics card on a workbench, close up",
    copy: "GeForce RTX 4060 Ti in 8GB and 16GB, and Radeon RX 7600, serial-tracked from our Singapore warehouse." },
  { type: "processors", eyebrow: "Processors", title: "Cores to spare", cta: "Shop processors", image: "hero/cpu-socket.jpg",
    alt: "Processor being seated in a motherboard socket",
    copy: "AMD Ryzen 7 7800X3D with 3D V-Cache, and the unlocked Intel Core i5-14600K. Boxed, with a three-year warranty." },
  { type: "monitors", eyebrow: "Monitors", title: "27 inches of QHD", cta: "Shop monitors", image: "hero/monitor-desk.jpg",
    alt: "27-inch monitor on a desk beside a keyboard",
    copy: "The Dell 27 QHD: an IPS panel at 100 Hz with thin bezels. Double-boxed for delivery." },
  { type: "keyboards", eyebrow: "Keyboards", title: "Wireless, hot-swap", cta: "Shop keyboards", image: "hero/keyboard-switches.jpg",
    alt: "Mechanical keyboard with a few keycaps removed, showing the switches",
    copy: "Keychron K2 in a 75% layout, with Gateron Red or Brown switches. Bluetooth or USB-C." },
];

export default function Home() {
  const { items, taxonomy, brands, error, loading, reload } = useCatalogue();

  const slides: HeroSlide[] = FEATURED
    // once the catalogue is in, skip a range that sells nothing
    .filter((f) => !items || inType(items, taxonomy, f.type).length > 0)
    .map((f) => {
      const range = items ? inType(items, taxonomy, f.type) : [];
      const stock = range.reduce((n, i) => n + i.available, 0);
      const from = range.length ? Math.min(...range.map((i) => Number(i.unit_price))) : null;
      return {
        id: f.type,
        label: f.eyebrow,
        media: <ImagePlaceholder className="hero-media" alt={f.alt} name={f.image} showLabel />,
        content: (
          <>
            <p className="eyebrow">{f.eyebrow}</p>
            <h2 className="hero-title">{f.title}</h2>
            <p className="hero-sub">
              {f.copy}
              {from !== null ? (
                <span className="mono"> From {money(from)}{stock > 0 ? ` · ${num(stock)} in stock · Ships today.` : " · Back soon."}</span>
              ) : null}
            </p>
            <Link to={`/c/${f.type}`} className="btn btn-cta">{f.cta}</Link>
          </>
        ),
      };
    });
  const ready = items ? [...items].filter((i) => stockState(i.available) === "in").sort((a, b) => b.available - a.available) : [];
  const low = items ? items.filter((i) => stockState(i.available) === "low") : [];
  const top = taxonomy.children(null);

  return (
    <>
      <h1 className="visually-hidden">BitStock: computer parts and peripherals</h1>
      <HeroCarousel slides={slides} label="Featured ranges" />

      <ProductRow title="Ready to ship" href={`/c/${ALL_PRODUCTS.slug}`} items={ready} loading={loading} error={error} onRetry={reload} />

      <section className="section wrap split" aria-labelledby="split-title">
        <ImagePlaceholder className="split-media" alt="Packed parcels on the despatch bench" name="editorial/despatch-bench.jpg" showLabel />
        <div className="split-copy">
          <p className="eyebrow">Delivery</p>
          <h2 id="split-title">Paid by 2pm, out today</h2>
          <p>Next-day, three-day and one-week delivery across Singapore. Rates go by parcel weight and show at checkout before you pay.</p>
          <p className="muted small">Wireless keyboards and mice with lithium batteries travel by road only. Monitors are double-boxed.</p>
          <Link to="/help#delivery" className="btn btn-outline">See delivery rates</Link>
        </div>
      </section>

      <section className="section wrap" aria-labelledby="cat-title">
        <div className="section-head">
          <h2 id="cat-title">Shop by category</h2>
        </div>
        <div className="cat-tiles">
          {top.map((t) => (
            <Link key={t.slug} to={`/c/${t.slug}`} className="cat-tile">
              <ImagePlaceholder alt="" name={`category/${t.slug}.jpg`} ratio="4 / 3" />
              <span className="cat-tile-label">{t.name}</span>
            </Link>
          ))}
        </div>
      </section>

      {low.length || loading ? (
        <ProductRow title="Running low" subtitle="Twenty or fewer left on the shelf." href={`/c/${ALL_PRODUCTS.slug}?stock=low`} items={low} loading={loading} error={error} onRetry={reload} />
      ) : null}

      {brands.length ? (
        <section className="section wrap" aria-labelledby="brands-title">
          <div className="section-head">
            <h2 id="brands-title">Shop by brand</h2>
          </div>
          <ul className="brand-list">
            {brands.map((b) => (
              <li key={b}><Link to={`/c/${ALL_PRODUCTS.slug}?brand=${encodeURIComponent(b)}`}>{b}</Link></li>
            ))}
          </ul>
        </section>
      ) : null}

      <section className="section wrap" aria-labelledby="ranges-title">
        <div className="section-head">
          <h2 id="ranges-title">Every range</h2>
        </div>
        <div className="range-index">
          {top.map((t) => (
            <div key={t.slug}>
              <h3><Link to={`/c/${t.slug}`}>{t.name}</Link></h3>
              <ul>
                {taxonomy.children(t.slug).map((c) => (
                  <li key={c.slug}><Link to={`/c/${c.slug}`}>{c.name}</Link></li>
                ))}
              </ul>
            </div>
          ))}
        </div>
      </section>
    </>
  );
}

function ProductRow({ title, subtitle, href, items, loading, error, onRetry }: {
  title: string;
  subtitle?: string;
  href: string;
  items: CatalogueItem[];
  loading: boolean;
  error?: Error;
  onRetry: () => void;
}) {
  const id = `row-${title.replace(/\W+/g, "-").toLowerCase()}`;
  return (
    <section className="section wrap" aria-labelledby={id}>
      <div className="section-head">
        <div>
          <h2 id={id}>{title}</h2>
          {subtitle ? <p className="muted small" style={{ marginTop: 8 }}>{subtitle}</p> : null}
        </div>
        <Link to={href}>Shop all</Link>
      </div>
      {error ? (
        <ErrorState error={error} onRetry={onRetry} title="Parts did not load" />
      ) : (
        <div className="row-scroll">
          {loading ? <GridSkeleton count={4} /> : items.slice(0, 8).map((item) => <ProductCard key={item.code} item={item} />)}
        </div>
      )}
    </section>
  );
}
